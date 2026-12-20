/* p_ch4_main.c -- input reader on /dev/ipc/ioc/ch4, implemented from
 * CH4-WIRE-FORMAT.md (sec.0/6.1, corrected by the "Parser corrected
 * (2026-12-16)" note at the end of that document).
 *
 * FRAMING -- body offsets, base = 2 when the [seq][cnt] prologue is present:
 *
 *   [seq][cnt]  L b1 b2 | srcFBlock srcInst | FktID(BE16) | FBlock |
 *               b8 plen b10 b11 | payload(plen) | FA DE
 *
 *   L == plen + 11, total == base + 12 + plen + 2, base is 2 when the
 *   [seq][cnt] prologue is present (cnt byte 1 == 1 or 2) and 0 otherwise.
 *
 * ONLY the discriminating invariants are required:
 *   - plen > 244 is rejected outright (doc sec.8.6b: L = plen+11 cannot exceed
 *     8 bits, and our captures contain plen 1152-1296 blobs whose framing is
 *     UNKNOWN -- they are not input).
 *   - body[0] == plen + 11 (doc sec.6.1 #2).
 *   - FktID high nibble must be 0 (doc sec.1/sec.6.1: true of every captured line).
 *   - FA DE at body + 12 + plen (doc sec.6.1 #4).
 *
 * DELIBERATELY NOT REQUIRED, because they are family-specific, not constants
 * (FINDINGS.md sec.0.5, PROVEN on hardware 2026-12-16):
 *   - body[1..2]: "00 00" in the author's 0x220 sample, "01 02" in our E5:01
 *     0x0C10/0x0C20 frames (and "01 01"/"01 04" elsewhere in the same capture).
 *   - body[10..11]: "00 FF" in the author's sample, "06 00" in ours. The two
 *     pairs move together: every 00 00 frame carried 00 FF and every 01 xx
 *     frame carried 06 00 (177/177 frames of the 12 s capture).
 *   - body[8]: 0x00 in all 177 frames of that capture and in all 9 quoted
 *     samples, so it is *checked loosely*: a non-zero value is counted and
 *     reported (PCH4 hdr8_note) but never rejects a frame. Requiring it
 *     would be the same mistake as the two pairs, just with less evidence.
 *
 * Requiring any of the three is what made the 15 s rotation capture yield
 * 45 parsed messages / 44 skipped gaps with no input family at all.
 *
 * RESYNC: one byte forward with the full predicate, never a whole message and
 * never by searching for FF (a common payload byte). A message may straddle a
 * read() (U9), so the tail is always carried; two messages in one read (the
 * D1 sample, 41 bytes = 19 + 22) fall out of the consume loop.
 *
 * --replay <file>: the same parser, fed from a dump made by --hexall instead of
 * the device ("PCH4 hex aa bb .." lines, regrouped at each "PCH4 hexread"
 * marker so chunk boundaries match read() boundaries). No device access, no
 * open() of /dev/ipc/ioc/ch4 -- framing can be re-verified offline against a
 * capture.
 *
 * DECODED (doc sec.6.3 as corrected in sec.8.6c). A family is
 * (FktID, source, plen), never FktID alone (doc sec.8.6c), so the tag is printed:
 *   0xC10 plen 7  01 1D cnt posHi posLo 1E 00   -> 16-bit BE rotation position
 *   0xC20 plen 7  01 1D cnt  s  MASK 1D 01      -> pad, MASK at payload[4]:
 *                                                01 up 02 right 04 down 08 left
 *                                                00 centred/released
 *   0xC20 plen 7  01 1D cnt  s  00 1E 01        -> knob press (1E where 1D sits)
 *   0xC20 plen 7  01 1D cnt  ?? 00 00 <key>     -> hard key at payload[6]
 *   0xC02 plen 8  8 x {00 released, 01 touch, 02 pressed}  (01/02 never observed
 *                 on the unit -- UNKNOWN semantics, printed as raw numbers too)
 * The (fktid, source) histogram is NOT filtered: every parsed message is counted.
 *
 * THIS PROGRAM TOUCHES NOTHING ELSE: it opens one character device, O_RDONLY,
 * and never calls a single gf_* / lmgr* function. It cannot hide the HMI, cannot
 * take the display, and writes no file. In --replay mode it does not even open
 * the device.
 *
 * Lifecycle (FINDINGS.md sec.0.2): SIGHUP ignored, SIGINT/SIGTERM end the loop,
 * bounded by --seconds, one close(fd) on the only exit path.
 *
 * The framing model is now validated OFFLINE against the 12 s capture in
 * tests/ch4/ (177 frames, 0 resyncs, 16 rotation frames) after having failed
 * on the live stream with the over-fitted predicates.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <sys/select.h>
#include <sys/time.h>

#define CH4_PATH  "/dev/ipc/ioc/ch4"
#define HDR_BYTES 12
#define MSG_TAIL  2
#define MAX_PLEN  244u
#define PAY_MAX   256
#define BUF_INIT  4096
#define BUF_CAP   65536
#define CHUNK     4096
#define MAX_S     3600
#define HIST_N    64
#define LINE_MAXB 1024

typedef struct {
    int have_prologue;
    unsigned seq, cnt;          /* only when have_prologue */
    unsigned src_fblock, src_inst;
    unsigned fktid, fblock, plen, hdr8;
    unsigned base;              /* 0 or 2 */
    unsigned total;             /* base + 12 + plen + 2 */
    unsigned char pay[PAY_MAX];
} Ch4Msg;

enum { CH_BAD = 0, CH_OK = 1, CH_MORE = 2 };

static volatile sig_atomic_t g_stop = 0;
static void on_stop(int s) { (void)s; g_stop = 1; }

static long long now_ms(void);   /* forward decl: elapsed_ms() is defined first */

static long long g_t0_ms = 0;
static int g_ts = 0;
static long long elapsed_ms(void) { return g_ts ? now_ms() - g_t0_ms : 0; }

static long long now_ms(void)
{
    struct timeval tv;
    gettimeofday(&tv, NULL);
    return (long long)tv.tv_sec * 1000 + (long long)tv.tv_usec / 1000;
}

/* ---- framing --------------------------------------------------------- */

/* Validate a message candidate starting at b[0] with a body base of 0 or 2.
 * Returns CH_OK (message complete, *m filled), CH_BAD (not a message here) or
 * CH_MORE (header plausible, bytes still missing). */
static int ch_try(const unsigned char *b, size_t len, size_t base, Ch4Msg *m)
{
    unsigned plen, total;

    if (base == 2) {
        if (len < 3) return CH_MORE;
        if (b[1] != 1u && b[1] != 2u) return CH_BAD;   /* not a prologue form */
    }
    if (len < base + HDR_BYTES + MSG_TAIL) return CH_MORE;

    plen = b[base + 9];                               /* body offset 9 */
    if (plen > MAX_PLEN) return CH_BAD;                /* doc sec.8.6b gate */
    total = (unsigned)base + HDR_BYTES + plen + MSG_TAIL;

    /* body[0] is redundant with plen: L == plen + 11, always (doc sec.6.1 #2). */
    if (b[base + 0] != (unsigned char)((plen + 11u) & 0xFFu)) return CH_BAD;
    /* body[1..2] and body[10..11] are NOT checked: family-specific, PROVEN
     * variable (00 00 / 00 FF vs 01 02 / 06 00). body[8] is likewise not
     * required -- it is reported when non-zero, see report_msg(). */
    if ((b[base + 5] & 0xF0u) != 0) return CH_BAD;    /* FktID <= 0xFFF */
    if (len < total) return CH_MORE;
    if (b[base + HDR_BYTES + plen] != 0xFA ||
        b[base + HDR_BYTES + plen + 1] != 0xDE) return CH_BAD;

    memset(m, 0, sizeof *m);
    m->base = (unsigned)base;
    m->total = total;
    m->plen = plen;
    m->have_prologue = (base == 2);
    if (m->have_prologue) { m->seq = b[0]; m->cnt = b[1]; }
    m->src_fblock = b[base + 3];
    m->src_inst   = b[base + 4];
    m->fktid      = ((unsigned)b[base + 5] << 8) | (unsigned)b[base + 6];
    m->fblock     = b[base + 7];
    m->hdr8       = b[base + 8];
    memcpy(m->pay, b + base + HDR_BYTES, plen);
    return CH_OK;
}

/* Prologue form first when it is possible, then the bare form. The two cannot
 * collide: the prologue form needs b[1] in {1,2}, and a bare-form body that
 * happens to start with 01/02 fails the L/trailer equations almost always --
 * measured false-accept cost of trying both is ~5e-9 per byte (measured: 200 KB
 * of random bytes yields 0 frames, see the doc's 2026-12-16 note). */
static int frame_step(const unsigned char *b, size_t len, Ch4Msg *m)
{
    int r2 = CH_BAD, r0;
    if (len >= 2 && (b[1] == 1u || b[1] == 2u)) r2 = ch_try(b, len, 2u, m);
    if (r2 == CH_OK) return CH_OK;
    r0 = ch_try(b, len, 0u, m);
    if (r0 == CH_OK) return CH_OK;
    if (r2 == CH_MORE || r0 == CH_MORE) return CH_MORE;
    return CH_BAD;
}

/* ---- printing -------------------------------------------------------- */

static const char *dir_name(unsigned m)
{
    switch (m) {
    case 0x01u: return "UP";
    case 0x02u: return "RIGHT";
    case 0x04u: return "DOWN";
    case 0x08u: return "LEFT";
    case 0x00u: return "CENTRE/RELEASED";
    default:    return "UNKNOWN";
    }
}
static const char *key_name(unsigned k)
{
    switch (k) {
    case 0x01u: return "MENU";
    case 0x02u: return "BACK";
    case 0x04u: return "OPTION";
    case 0x08u: return "RADIO";
    case 0x10u: return "MEDIA";
    case 0x20u: return "NAV";
    case 0x40u: return "TEL";
    default:    return "UNKNOWN";
    }
}
static const char *btn_name(unsigned s)
{
    switch (s) {
    case 0x00u: return "released";
    case 0x01u: return "touch";
    case 0x02u: return "pressed";
    default:    return "raw";
    }
}

/* doc sec.6.3 last row: CF:01 0xC20 plen 5 = `KK 00 00 00 DD`. */
static const char *cf_key_name(unsigned k)
{
    switch (k) {
    case 8u:  return "push";
    case 9u:  return "up";
    case 10u: return "down";
    case 11u: return "left";
    case 12u: return "right";
    default:  return "UNKNOWN";
    }
}

/* A family is (FktID, source, plen) -- never FktID alone (doc sec.8.6c:
 * 0xC10 also occurs at plen 0/8/62 from other sources and is not knob input
 * there). Tagging the family is what keeps "input" from meaning "0xC10". */
static const char *family_name(unsigned fktid, unsigned src_fblock, unsigned plen)
{
    if (src_fblock == 0xE5u) {
        if (fktid == 0xC10u && plen == 7u) return "INPUT:ROTATE";
        if (fktid == 0xC20u && plen == 7u) return "INPUT:PAD";
        if (fktid == 0xC02u && plen == 8u) return "INPUT:SOFTKEY";
        return "INPUT:OTHER";
    }
    if (fktid == 0xC20u && plen == 5u) return "PADREPORT:CF";
    if (fktid == 0x220u || fktid == 0x221u || fktid == 0x621u) return "STATUS:0x2xx";
    return "OTHER";
}

static void hexdump(const Ch4Msg *m, const unsigned char *wire)
{
    unsigned i;
    printf("PCH4 raw msg prologue=%u seq=0x%02x cnt=%u src=%02X:%02X fktid=0x%03X fblk=0x%02X plen=%u total=%u\n",
           m->have_prologue, m->have_prologue ? m->seq : 0u, m->have_prologue ? m->cnt : 0u,
           m->src_fblock, m->src_inst, m->fktid, m->fblock, m->plen, m->total);
    for (i = 0; i < m->total; i += 32) {
        unsigned n = m->total - i, k;
        char line[3 * 32 + 1];
        if (n > 32) n = 32;
        for (k = 0; k < n; k++) {
            static const char d[] = "0123456789abcdef";
            line[k * 3]     = ' ';
            line[k * 3 + 1] = d[(wire[i + k] >> 4) & 0xF];
            line[k * 3 + 2] = d[wire[i + k] & 0xF];
        }
        line[n * 3] = 0;
        printf("PCH4 raw off=%-4u%s\n", i, line);
    }
}

/* ---- parser state ---------------------------------------------------- */

/* Bounded (fktid, source) histogram; entries beyond HIST_N are dropped rather
 * than corrupting the first slot. */
typedef struct { unsigned fktid, src16, count; } HistEntry;

typedef struct {
    int raw;
    int allsrc;                 /* --allsrc: report frames from any source, not just E5 */
    unsigned long msgs, reported, skipped, resyncs, discarded;
    unsigned long input_msgs, hdr8_nonzero;
    unsigned long plen_hist[MAX_PLEN + 1];
    unsigned long cnt_hist[256];
    HistEntry hist[HIST_N];
    unsigned nhist;
    int last_seq;
    int prev_pos;
} Ctx;

typedef struct { unsigned char *p; size_t len, cap; } Buf;

static void hist_add(HistEntry *h, unsigned *n, unsigned fktid, unsigned src16)
{
    unsigned k;
    for (k = 0; k < *n; k++)
        if (h[k].fktid == fktid && h[k].src16 == src16) { h[k].count++; return; }
    if (*n < HIST_N) {
        h[*n].fktid = fktid;
        h[*n].src16 = src16;
        h[*n].count = 1;
        (*n)++;
    }
}

static void report_msg(Ctx *c, const Ch4Msg *m, const unsigned char *wire)
{
    const char *fam = family_name(m->fktid, m->src_fblock, m->plen);

    c->msgs++;
    if (m->have_prologue) {
        c->cnt_hist[m->cnt & 0xFFu]++;
        if (c->last_seq >= 0) {
            int d = ((int)m->seq - c->last_seq) & 0xFF;
            printf("PCH4 seq_delta=%+d seq=0x%02x cnt=%u\n",
                   d > 127 ? d - 256 : d, m->seq, m->cnt);
        }
        c->last_seq = (int)m->seq;
    }
    c->plen_hist[m->plen]++;
    if (m->plen > 8)
        printf("PCH4 plencheck L=0x%02x plen=%u total=%u prologue=%u src=%02X:%02X fktid=0x%03X\n",
               (unsigned char)((m->plen + 11u) & 0xFFu), m->plen,
               m->total, m->have_prologue, m->src_fblock, m->src_inst,
               m->fktid);
    hist_add(c->hist, &c->nhist, m->fktid,
             (m->src_fblock << 8) | m->src_inst);
    /* body[8] is loose: 0x00 in every sample we have, so a non-zero value is
     * interesting, not fatal. */
    if (m->hdr8 != 0u) {
        c->hdr8_nonzero++;
        printf("PCH4 hdr8_note hdr8=0x%02x src=%02X:%02X fktid=0x%03X plen=%u (body[8] != 0: accepted, not required)\n",
               m->hdr8, m->src_fblock, m->src_inst, m->fktid, m->plen);
    }

    if (c->raw) {
        hexdump(m, wire);
        c->reported++;
        return;
    }
    if (m->src_fblock != 0xE5u) {
        c->skipped++;
        /* --allsrc: the default gate exists because the input layer only cares
           about E5, and it silently hid 1085 of 1193 frames in one 75 s capture.
           A hard-key identity test must not be blind to another source, so this
           reports the frame verbatim but does NOT run the E5 family decoders
           (those payload layouts are only proven for E5). */
        if (c->allsrc) {
            unsigned b, lim = m->plen < 8u ? m->plen : 8u;
            printf("PCH4 other t=%lldms n=%lu src=%02X:%02X fktid=0x%03X fblk=%02X plen=%u pay=",
                   elapsed_ms(), c->msgs, m->src_fblock, m->src_inst, m->fktid, m->fblock, m->plen);
            for (b = 0; b < lim; b++) printf("%02x ", m->pay[b]);
            printf("\n");
            c->reported++;
        }
        return;
    }

    c->reported++;
    if (fam[0] == 'I') c->input_msgs++;
    printf("PCH4 msg t=%lldms n=%lu family=%s prologue=%u seq=0x%02x cnt=%u src=%02X:%02X fktid=0x%03X fblk=0x%02X plen=%u total=%u hdr8=0x%02x\n",
           elapsed_ms(), c->msgs, fam, m->have_prologue,
           m->have_prologue ? m->seq : 0u,
           m->have_prologue ? m->cnt : 0u,
           m->src_fblock, m->src_inst, m->fktid, m->fblock,
           m->plen, m->total, m->hdr8);

    if (m->fktid == 0xC10u && m->plen == 7u) {
        int pos = ((int)m->pay[3] << 8) | (int)m->pay[4];
        int delta = (c->prev_pos >= 0) ? pos - c->prev_pos : 0;
        printf("PCH4 ROTATE family=%s fktid=0x%03X src=%02X:%02X plen=%u pos=%d delta=%+d dir=%s frame_cnt=%u pay3=0x%02x pay5=0x%02x\n",
               fam, m->fktid, m->src_fblock, m->src_inst, m->plen, pos, delta,
               delta > 0 ? "right" : (delta < 0 ? "left" : "none"),
               m->pay[2], m->pay[3], m->pay[5]);
        c->prev_pos = pos;
    } else if (m->fktid == 0xC20u && m->plen == 7u && m->pay[5] == 0x1Eu) {
        /* 1E where 1D sits: the knob, not the pad. */
        printf("PCH4 KNOB_PRESS family=%s fktid=0x%03X src=%02X:%02X plen=%u state=%u frame_cnt=%u pay3=0x%02x pay4=0x%02x\n",
               fam, m->fktid, m->src_fblock, m->src_inst, m->plen,
               m->pay[3], m->pay[2], m->pay[3], m->pay[4]);
    } else if (m->fktid == 0xC20u && m->plen == 7u && m->pay[5] == 0x1Du) {
        printf("PCH4 PAD family=%s fktid=0x%03X src=%02X:%02X plen=%u mask=0x%02x dir=%s state=%u frame_cnt=%u\n",
               fam, m->fktid, m->src_fblock, m->src_inst, m->plen,
               m->pay[4], dir_name(m->pay[4]), m->pay[3], m->pay[2]);
    } else if (m->fktid == 0xC20u && m->plen == 7u &&
               m->pay[4] == 0x00u && m->pay[5] == 0x00u &&
               m->pay[6] != 0x00u) {
        printf("PCH4 HARDKEY family=%s fktid=0x%03X src=%02X:%02X plen=%u key=0x%02x name=%s frame_cnt=%u pay3=0x%02x\n",
               fam, m->fktid, m->src_fblock, m->src_inst, m->plen,
               m->pay[6], key_name(m->pay[6]), m->pay[2], m->pay[3]);
    } else if (m->fktid == 0xC20u && m->plen == 5u) {
        printf("PCH4 PAD_REPORT family=%s kk=%u name=%s edge=%s(0x%02x)  [doc 6.3 last row, src is not E5 in our captures]\n",
               fam, m->pay[0], cf_key_name(m->pay[0]),
               m->pay[4] == 0x01u ? "deflected" : "centred", m->pay[4]);
    } else if (m->fktid == 0xC02u && m->plen == 8u) {
        unsigned b;
        printf("PCH4 SOFT family=%s", fam);
        for (b = 0; b < 8u; b++)
            printf(" b%u=%s(0x%02x)", b + 1u,
                   btn_name(m->pay[b]), m->pay[b]);
        printf("\n");
    } else {
        unsigned b;
        printf("PCH4 OTHER family=%s payload=", fam);
        for (b = 0; b < m->plen && b < 16u; b++) printf("%02x ", m->pay[b]);
        printf("\n");
    }
}

/* Consume every complete message at the front of the buffer, one byte of
 * resync at a time when the front is not a message. */
static void consume(Ctx *c, Buf *b)
{
    while (b->len > 0) {
        Ch4Msg m;
        int st = frame_step(b->p, b->len, &m);
        if (st == CH_OK) {
            report_msg(c, &m, b->p);
            fflush(stdout);
            b->len -= m.total;
            memmove(b->p, b->p + m.total, b->len);
            continue;
        }
        if (st == CH_MORE) break;      /* need more bytes */
        /* CH_BAD: one byte forward, never a whole message */
        c->resyncs++;
        b->len--;
        memmove(b->p, b->p + 1, b->len);
    }
}

/* Make room for n more bytes: grow towards BUF_CAP, then drop the oldest half
 * (64 KiB unparsed means garbage, not a message -- a valid one is <= 258 B). */
static int buf_room(Ctx *c, Buf *b, size_t n)
{
    while (b->len + n > b->cap) {
        if (b->cap < BUF_CAP) {
            size_t nc = b->cap * 2;
            unsigned char *np;
            if (nc > BUF_CAP) nc = BUF_CAP;
            np = (unsigned char *)realloc(b->p, nc);
            if (np == NULL) return -1;
            b->p = np;
            b->cap = nc;
            continue;
        }
        {
            size_t drop = b->cap / 2;
            if (drop > b->len) drop = b->len;
            if (drop == 0) return -1;
            memmove(b->p, b->p + drop, b->len - drop);
            b->len -= drop;
            c->discarded += (unsigned long)drop;
            c->resyncs++;
        }
    }
    return 0;
}

static int feed(Ctx *c, Buf *b, const unsigned char *data, size_t n)
{
    if (buf_room(c, b, n) != 0) return -1;
    memcpy(b->p + b->len, data, n);
    b->len += n;
    consume(c, b);
    return 0;
}

/* ---- offline replay -------------------------------------------------- */

static void summary_tail(const Ctx *c)
{
    unsigned i;
    for (i = 0; i < c->nhist; i++)
        printf("PCH4 hist fktid=0x%03X src=%02X:%02X count=%u\n",
               c->hist[i].fktid, c->hist[i].src16 >> 8, c->hist[i].src16 & 0xFFu,
               c->hist[i].count);
    for (i = 0; i <= (unsigned)MAX_PLEN; i++)
        if (c->plen_hist[i]) printf("PCH4 hist_plen plen=%u count=%lu\n", i, c->plen_hist[i]);
    for (i = 0; i < 256u; i++)
        if (c->cnt_hist[i]) printf("PCH4 hist_cnt cnt=%u count=%lu\n", i, c->cnt_hist[i]);
}

static int hexval(int ch)
{
    if (ch >= '0' && ch <= '9') return ch - '0';
    if (ch >= 'a' && ch <= 'f') return ch - 'a' + 10;
    if (ch >= 'A' && ch <= 'F') return ch - 'A' + 10;
    return -1;
}

/* One dump line -> bytes. Accepts the --hexall form ("PCH4 hex aa bb ..") and a
 * bare "aa bb .." line. Returns 0 with *n bytes on success, -1 if the line is
 * not hex at all (caller counts it as skipped). */
static int parse_hex_line(const char *s, unsigned char *out, size_t max, size_t *n)
{
    const char *p = s;
    size_t k = 0;

    while (*p == ' ' || *p == '\t') p++;
    if (!strncmp(p, "PCH4 hex ", 9)) p += 9;
    for (;;) {
        while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
        if (*p == 0) break;
        {
            int hi = hexval(p[0]), lo = (hi < 0) ? -1 : hexval(p[1]);
            if (hi < 0 || lo < 0) return -1;
            if (p[2] != 0 && p[2] != ' ' && p[2] != '\t' &&
                p[2] != '\r' && p[2] != '\n') return -1;
            if (k >= max) return -1;
            out[k++] = (unsigned char)((hi << 4) | lo);
            p += 2;
        }
    }
    if (k == 0) return -1;
    *n = k;
    return 0;
}

/* Replay a --hexall dump: hex lines are regrouped at every "PCH4 hexread"
 * marker and fed as one chunk, so chunk boundaries reproduce read() boundaries
 * and the straddle/carry path is exercised exactly as on the device. */
static int replay_file(Ctx *c, Buf *b, const char *path)
{
    FILE *f;
    char line[4096];
    unsigned char group[CHUNK], bytes[LINE_MAXB];
    size_t glen = 0;
    unsigned long lines = 0, skipped_lines = 0, groups = 0;
    long long bytes_total = 0;
    int rc = 0;

    f = fopen(path, "r");
    if (f == NULL) {
        printf("PCH4 fail stage=replay_open path=%s errno=%d (%s)\n",
               path, errno, strerror(errno));
        return 1;
    }
    printf("PCH4 replay open path=%s\n", path);

    while (fgets(line, sizeof line, f) != NULL) {
        size_t n = 0;
        if (!strncmp(line, "PCH4 hexread", 12)) {
            if (glen > 0) {
                if (feed(c, b, group, glen) != 0) { rc = 1; break; }
                glen = 0;
            }
            groups++;
            continue;
        }
        if (parse_hex_line(line, bytes, sizeof bytes, &n) != 0) { skipped_lines++; continue; }
        lines++;
        if (glen + n > sizeof group) {
            if (feed(c, b, group, glen) != 0) { rc = 1; break; }
            glen = 0;
        }
        memcpy(group + glen, bytes, n);
        glen += n;
        bytes_total += (long long)n;
    }
    if (rc == 0 && glen > 0) {
        if (feed(c, b, group, glen) != 0) rc = 1;
    }
    fclose(f);

    printf("PCH4 summary result=%s aborted=0 mode=replay file=%s hex_lines=%lu skipped_lines=%lu chunks=%lu bytes=%lld messages=%lu reported=%lu skipped_nonE5=%lu input=%lu resyncs=%lu discarded=%lu hdr8_nonzero=%lu carry_left=%lu\n",
           rc ? "fail" : "ok", path, lines, skipped_lines, groups, bytes_total,
           c->msgs, c->reported, c->skipped, c->input_msgs, c->resyncs,
           c->discarded, c->hdr8_nonzero, (unsigned long)b->len);
    return rc;
}

/* ---- main ------------------------------------------------------------ */

static void usage(void)
{
    fprintf(stderr, "usage: p_ch4 [--seconds N [--dev PATH]] [--raw] [--hexall] [--replay <hexfile>]\n");
}

int main(int argc, char **argv)
{
    Buf b;
    Ctx c;
    int fd = -1, hexall = 0, seconds = 30, i, exitcode = 0, select_broken = 0;
    const char *replay_path = NULL;
    const char *dev_path = CH4_PATH;   /* --dev: any /dev/ipc/ioc/chN. Read-only either way. */
    long long deadline, total_bytes = 0;

    memset(&b, 0, sizeof b);
    memset(&c, 0, sizeof c);
    b.cap = BUF_INIT;
    c.last_seq = -1;
    c.prev_pos = -1;

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--seconds") && i + 1 < argc) {
            seconds = atoi(argv[++i]);
            if (seconds < 1 || seconds > MAX_S) { usage(); return 2; }
        } else if (!strcmp(argv[i], "--raw")) c.raw = 1;
        else if (!strcmp(argv[i], "--hexall")) hexall = 1;
        else if (!strcmp(argv[i], "--allsrc")) c.allsrc = 1;
        else if (!strcmp(argv[i], "--ts")) g_ts = 1;
        else if (!strcmp(argv[i], "--dev") && i + 1 < argc) dev_path = argv[++i];
        else if (!strcmp(argv[i], "--replay") && i + 1 < argc) replay_path = argv[++i];
        else if (!strcmp(argv[i], "--help") || !strcmp(argv[i], "-h")) { usage(); return 0; }
        else { usage(); return 2; }
    }

    signal(SIGHUP, SIG_IGN);
    signal(SIGINT, on_stop);
    signal(SIGTERM, on_stop);

    g_t0_ms = now_ms();     /* --ts bases elapsed time here, not at process start */

    b.p = (unsigned char *)malloc(b.cap);
    if (b.p == NULL) {
        printf("PCH4 fail stage=malloc\n");
        return 1;
    }

    /* Offline path: no device is opened at all. */
    if (replay_path != NULL) {
        printf("PCH4 program=start pid=%ld path=replay:%s seconds=%d mode=%s note=CH4-REPLAY-OFFLINE\n",
               (long)getpid(), replay_path, seconds, c.raw ? "raw" : "decode");
        fflush(stdout);
        exitcode = replay_file(&c, &b, replay_path);
        summary_tail(&c);
        free(b.p);
        return exitcode;
    }

    printf("PCH4 program=start pid=%ld path=%s seconds=%d mode=%s note=CH4-READER-UNTESTED\n",
           (long)getpid(), dev_path, seconds, c.raw ? "raw" : "decode");
    fflush(stdout);

    fd = open(dev_path, O_RDONLY | O_NONBLOCK);
    if (fd < 0) {
        int e1 = errno;
        fd = open(dev_path, O_RDONLY);
        printf("PCH4 open_nonblock failed errno=%d (%s); retry_plain rc=%d\n",
               e1, strerror(e1), fd);
        if (fd < 0) {
            printf("PCH4 fail stage=open errno=%d (%s)\n", errno, strerror(errno));
            printf("PCH4 summary result=fail reason=open_ch4\n");
            free(b.p);
            return 1;
        }
    } else {
        printf("PCH4 open rc=0 flags=O_RDONLY|O_NONBLOCK\n");
    }

    deadline = now_ms() + (long long)seconds * 1000;

    while (!g_stop) {
        long long left = deadline - now_ms();
        struct timeval tv;
        fd_set rf;
        int nready;

        if (left <= 0) break;

        if (!select_broken) {
            tv.tv_sec = (long)(left / 1000);
            tv.tv_usec = (long)((left % 1000) * 1000);
            FD_ZERO(&rf);
            FD_SET(fd, &rf);
            nready = select(fd + 1, &rf, NULL, NULL, &tv);
            if (nready < 0) {
                if (errno == EINTR) continue;
                printf("PCH4 select failed errno=%d (%s); fallback=polling\n",
                       errno, strerror(errno));
                select_broken = 1;
                continue;
            }
            if (nready == 0) continue;
            if (!FD_ISSET(fd, &rf)) continue;
        } else {
            usleep(20000);
        }

        for (;;) {
            unsigned char chunk[CHUNK];
            ssize_t got;

            got = read(fd, chunk, sizeof chunk);
            if (got > 0) {
                total_bytes += (long long)got;

                /* --hexall: dump EVERY byte read, before any framing judgement.
                   The point is to see the frames our parser rejects. */
                if (hexall) {
                    int k;
                    printf("PCH4 hexread n=%d running_total=%lld\n", (int)got, total_bytes);
                    for (k = 0; k < got; k += 16) {
                        int j, last = (got - k) < 16 ? (got - k) : 16;
                        printf("PCH4 hex ");
                        for (j = 0; j < last; j++) printf("%02x ", chunk[k + j]);
                        printf("\n");
                    }
                }

                if (feed(&c, &b, chunk, (size_t)got) != 0) {
                    printf("PCH4 fail stage=buffer\n");
                    exitcode = 1;
                    goto out;
                }
                continue;
            } /* got > 0 */
            if (got == 0) break;               /* no more data now */
            if (errno == EINTR) continue;
            if (errno == EAGAIN || errno == EWOULDBLOCK) break;
            printf("PCH4 read failed errno=%d (%s)\n", errno, strerror(errno));
            exitcode = 1;
            goto out;
        }
        if (exitcode) break;
    }

out:
    printf("PCH4 summary result=%s aborted=%d seconds=%d bytes=%lld messages=%lu reported=%lu skipped_nonE5=%lu input=%lu resyncs=%lu discarded=%lu hdr8_nonzero=%lu carry_left=%lu\n",
           exitcode ? "fail" : "ok", (int)g_stop, seconds, total_bytes,
           c.msgs, c.reported, c.skipped, c.input_msgs, c.resyncs, c.discarded,
           c.hdr8_nonzero, (unsigned long)b.len);
    summary_tail(&c);

    free(b.p);
    close(fd);
    return exitcode;
}
