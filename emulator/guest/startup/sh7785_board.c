/*
 * sh7785_board.c -- SH7785 board support for our QEMU startup, reproducing the
 * BMW CIC's own startup-sh7785 (PL_qnx_startup-sh7785_08253A) syspage layout.
 *
 * Source of truth: static analysis of the car's startup (private/dumps/flash-20261215/
 * fs0p2.img @0x100, VA 0x88010100), documented in docs/research/emulator/m1-notes/sh7785-callouts.md.
 * Every function names the car address it mirrors.  Nothing here has been run
 * yet (QEMU SH7785 INTC2/SCIF model is being written separately): all
 * behaviour claims are "inferred from the car's code" until a boot test.
 */
#include <stdint.h>
#include <stddef.h>
#include "sh7785_board.h"

/* ---- libstartup.a (6.3.2) entry points; signatures verified in sh-callouts.md /
 *      the disassembly of the SDK objects (init_cpuinfo.o, init_qtime.o, ...) */
extern void  init_scif(unsigned channel, const char *options, const char *defaults);
extern void  put_scif(int c);
extern void  add_interrupt_array(const void *intrs, unsigned size_bytes);
extern void  add_callout_array(const struct callout_slot *slots, unsigned size_bytes);
extern unsigned add_typed_string(int type, const char *s);
extern unsigned add_string(const char *s);
extern void *set_syspage_section(void *slot, unsigned size);
extern int   add_cache(int next, unsigned flags, unsigned line_size,
                       unsigned num_lines, const struct callout_rtn *rtn);
extern struct callout_rtn cache_ish, cache_dsh;     /* callout_cache_sh.o */
extern unsigned system_icache_idx, system_dcache_idx;
extern unsigned long cpu_freq, timer_freq;          /* COMMON in _main.o */
extern unsigned (*timer_start)(void);
extern unsigned (*timer_diff)(unsigned start);
extern char lsp[];  /* struct local_syspage; 6.3.2 slots: cpuinfo @+0x28, hwinfo @+0x80
                       (proven: SDK init_cpuinfo.o / init_hwinfo.o relocations) */

struct qtime_entry_c {                 /* sys/syspage.h (6.3.2) qtime_entry, 0x48 bytes */
    uint32_t cycles_lo, cycles_hi;     /* +0  cycles_per_sec (u64) */
    uint64_t nsec_tod_adjust;          /* +8  */
    uint64_t nsec;                     /* +16 */
    uint32_t nsec_inc;                 /* +24 */
    uint32_t boot_time;                /* +28 */
    uint32_t adjust[2];                /* +32 */
    uint32_t timer_rate;               /* +40 */
    int32_t  timer_scale;              /* +44 */
    uint32_t timer_load;               /* +48 */
    int32_t  intr;                     /* +52 */
    uint32_t epoch, flags, spare[2];   /* +56..+71 */
};
extern struct qtime_entry_c *alloc_qtime(void);

struct cpuinfo_entry_c {               /* sys/syspage.h (6.3.2), 32 bytes */
    uint32_t cpu, speed, flags, spare[4];
    uint16_t name;
    uint8_t  ins_cache, data_cache;
};

/* ---- startup_intrinfo (52 bytes) -------------------------------------- */
struct startup_intrgen { uint16_t genflags, size; struct callout_rtn *rtn; };
struct startup_intrinfo {
    uint32_t vector_base, num_vectors, cascade_vector, cpu_intr_base;
    uint16_t cpu_intr_stride, flags;
    struct startup_intrgen id, eoi;
    struct callout_rtn *mask, *unmask, *config;
    void *patch_data;
};

#define W32(a, v)   (*(volatile uint32_t *)(a) = (uint32_t)(v))
#define R32(a)      (*(volatile uint32_t *)(a))
#define W16(a, v)   (*(volatile uint16_t *)(a) = (uint16_t)(v))
#define R16(a)      (*(volatile uint16_t *)(a))
#define W8(a, v)    (*(volatile uint8_t  *)(a) = (uint8_t)(v))
#define R8(a)       (*(volatile uint8_t  *)(a))

/* ======================================================================
 * debug console  (car: debug_device table @0x88019fac; DBG_IF from the IPL)
 * ====================================================================== */

/* Patcher for display_char/poll_key/break_detect.  The car's patcher
 * (0x88010194) does: *(uint32_t *)(a0 + a2 + 8) = <SCIF base>; i.e. it fills the
 * literal at code+8 of the copied callout.  SDK convention (callouts.o
 * callout_output_one -> patcher(r4,r5,r6,r7,[sp]=patch_data,[sp+4]=rtn)): the
 * copied code starts at a0 + a2 (the SDK's own patch_debug_scif does `add r4,r6`
 * then scans from there) and patch_data points to dbg_device[ch], whose first
 * word is the SCIF base filled in by init_scif. */
void patch_debug_sh7785(unsigned a0, unsigned a1, unsigned a2, unsigned a3,
                        const unsigned *patch_data)
{
    (void)a1; (void)a3;
    *(volatile uint32_t *)(a0 + a2 + 8) = patch_data[0];
}

const struct debug_device sh7785_debug_devices[1] = {
    {
        "scif",
        /* "<addr>^<shift>.<baud>.<clock>.<div>" -- the form the SDK's init_scif
         * parses (proven in main.c); same values as the car's DBG_IF string. */
        { "0xffeb0000^0.57600.49500000.16", 0 },
        init_scif,
        put_scif,
        { &sh7785_display_char, &sh7785_poll_key, &sh7785_break_detect }
    },
};
const unsigned sh7785_debug_devices_size = sizeof sh7785_debug_devices;

/* ======================================================================
 * interrupts  (car: intrinfo[] @0x88019d68, init_intrinfo @0x880119a0)
 * ====================================================================== */
static const struct startup_intrinfo sh7785_intrs[3] = {
    {   /* [0] INTC2 on-chip: INTEVT 0x400..0xfe0, vector=(INTEVT-0x400)>>5 */
        0x2000, 0x60, 0x7fffffffu, 0x600, 0, 0,
        { 0,      0, &sh7785_id_intc2 },
        { 0x1000, 0, &sh7785_eoi_intc2 },
        &sh7785_mask_intc2, &sh7785_unmask_intc2, 0, 0
    },
    {   /* [1] IRL0..IRLE: INTEVT 0x200..0x3c0, vector=(INTEVT-0x200)>>5 */
        0x0000, 0xf, 0x7fffffffu, 0x600, 0, 0,
        { 0,      0, &sh7785_id_irl },
        { 0x1000, 0, &sh7785_eoi_irl },
        &sh7785_mask_irl, &sh7785_unmask_irl, 0, 0
    },
    {   /* [2] NMI: INTEVT 0x1c0 */
        0x1000, 1, 0x7fffffffu, 0x600, 0, 0,
        { 0,      0, &sh7785_id_nmi },
        { 0,      0, &sh7785_eoi_nmi },
        &sh7785_mask_nmi, &sh7785_unmask_nmi, 0, 0
    },
};

/* Register reset sequence of the car's init_intrinfo (0x880119a0..0x88011a68),
 * in the car's order.  Widths: all 32-bit (mov.l). */
static void sh7785_intc_reset(void)
{
    unsigned a;

    W32(0xFFD40000, 0);  W32(0xFFD40004, 0);  W32(0xFFD40008, 0);  W32(0xFFD4000C, 0);   /* INT2PRI0-3 */
    W32(0xFFD40010, 0);  W32(0xFFD40014, 0);  W32(0xFFD40018, 0);  W32(0xFFD4001C, 0);   /* INT2PRI4-7 */
    W32(0xFFD40010, 0x001A1A00);                                                         /* INT2PRI4  */

    /* clear CHCR.IE (bit 2) of the 12 DMAC channels (read-modify-write).
     * NOTE: the second block is 0xFCC0002C.. in the car's init (but the
     * mask/unmask/id callouts use 0xFCC0802C..); copied faithfully. */
    static const uint8_t chcr_off[6] = { 0x2c, 0x3c, 0x4c, 0x5c, 0x7c, 0x8c };
    for (a = 0; a < 6; a++) W32(0xFC808000u + chcr_off[a], R32(0xFC808000u + chcr_off[a]) & ~4u);
    for (a = 0; a < 6; a++) W32(0xFCC00000u + chcr_off[a], R32(0xFCC00000u + chcr_off[a]) & ~4u);

    W32(0xFFD4003C, 0xFFFFFFFFu);
    W32(0xFFD00000, R32(0xFFD00000) | 0x00400000);   /* ICR0 */
    W32(0xFFD0001C, 0xAAAA0000u);
    W32(0xFFD00010, 0x61111111u);
    W32(0xFFD00044, 0xFF000000u);
    W32(0xFFD00048, 0xFF000000u);
    W32(0xFFD40080, 0xFFFFFFFFu);                     /* INT2MSKR: mask all */
    W32(0xFD000018, 0xFFFFFFFFu);                     /* Harman FPGA interrupt mask: all masked */
    W32(0xFFD00068, 0x80000000u);
    W32(0xFFD40084, 0xFFFE0000u);                     /* INT2MSKCLR: unmask bits 31..17 (IRL0..IRLE) */
}

void init_intrinfo_sh7785(void)
{
    sh7785_intc_reset();
    add_interrupt_array(sh7785_intrs, sizeof sh7785_intrs);    /* 156 bytes */
}

/* ======================================================================
 * timer / qtime  (car: init_qtime @0x88011b20, callouts @0x88011320..)
 * ====================================================================== */
unsigned sh7785_pclk_hz = 49500000u;

static unsigned timer_start_sh7785(void)               /* car 0x88011ae0 */
{
    return R32(0xFFD80018);                            /* TCNT1 */
}
static unsigned timer_diff_sh7785(unsigned start)      /* car 0x88011b00 */
{
    return start - R32(0xFFD80018);
}

static const struct callout_slot sh7785_timer_callouts[3] = {   /* car table @0x88019e04 */
    { 0x08, &sh7785_timer_load   },
    { 0x10, &sh7785_timer_value  },
    { 0x0c, &sh7785_timer_reload },
};

void init_qtime_sh7785(void)
{
    struct qtime_entry_c *q = alloc_qtime();
    unsigned tfreq;

    if (cpu_freq == 0)
        cpu_freq = 594000000UL;          /* car default 0x2367b880 when the IPL gives none */
    tfreq = sh7785_pclk_hz / 4;          /* TMU0/1 TPSC=0 => Pclk/4 = 12,375,000 */
    timer_freq = tfreq;

    W8 (0xFFD80004, R8(0xFFD80004) & ~2);   /* TSTR: stop TMU1 */
    W16(0xFFD8001C, 0);                     /* TCR1 */
    W32(0xFFD80014, 0xFFFFFFFFu);           /* TCOR1 */
    W8 (0xFFD80004, 2);                     /* TSTR: TMU1 only (free-running cycle counter) */
    timer_start = timer_start_sh7785;
    timer_diff  = timer_diff_sh7785;
    W16(0xFFD80010, 0x20);                  /* TCR0: UNIE, TPSC=0 (Pclk/4) */

    q->intr        = 0x200c;                /* 0x2000 + vector 12 (INTEVT 0x580 = TMU0 TUNI0) */
    q->timer_rate  = (uint32_t)(1000000000000000ULL / tfreq);   /* 80808080 for 12.375 MHz */
    q->timer_scale = -15;
    /* car (and libstartup's init_qtime) store the frequency in the HIGH word
     * of cycles_per_sec: pidin shows CPS:00bcd3d800000000 (proven on the car). */
    q->cycles_lo   = 0;
    q->cycles_hi   = tfreq;
    /* boot_time stays 0: the car never calls rtc_time() (pidin: boot:00000000). */

    W8 (0xFFD80004, R8(0xFFD80004) & ~1);   /* TSTR: TMU0 stopped until timer_load */
    W16(0xFFD80010, 0x20);

    add_callout_array(sh7785_timer_callouts, sizeof sh7785_timer_callouts);
}

/* ======================================================================
 * reboot + DBG_IF typed string  (car: main @0x88012020 prologue / 0x880121f2)
 * ====================================================================== */
static const struct callout_slot sh7785_reboot_slot[1] = {      /* car @0x88019fcc */
    { 0x00, &sh7785_reboot },
};

/* Text of the IPL's record that the car stores as typed string 0x202 (514).
 * Length is constrained to 44..47 chars by the section layout (the next typed
 * string sits at +52); this 47-char form is the one consistent with pidin's
 * display (pidin indents continuation lines): inferred. */
static const char sh7785_ipl_info[] =
    "DBG_IF=scif.ffeb0000.57600.49500000.16\nDIP=100\n";

void sh7785_early_init(void)
{
    add_callout_array(sh7785_reboot_slot, sizeof sh7785_reboot_slot);
}

/* Call after main() has added the hostname typed string (-N) -- the car's
 * order in typed_strings is: hostname(2), IPL info (0x202), machine(5). */
void sh7785_add_ipl_typed_string(void)
{
    add_typed_string(0x202, sh7785_ipl_info);
}

/* ======================================================================
 * cpuinfo  (car: init_cpuinfo @0x88011840; identical to the SDK's init_cpuinfo.o
 * except: name "SH7785 (SH4A)", and a CCR write at the end that enables the caches)
 * ====================================================================== */
extern void *shdr;     /* struct startup_header *; flags1 is the byte at +6 */

/* car 0x88011800: CCR may only be changed from an uncached (P2) fetch, so the
 * car jumps through the 0xA0000000 alias.  Argument = new CCR value. */
static void __attribute__((noinline)) sh7785_write_ccr(unsigned v)
{
    W32(0xFF00001C, v);
}

void init_cpuinfo_sh7785(void)
{
    struct cpuinfo_entry_c *ci = set_syspage_section(lsp + 0x28, sizeof *ci);

    ci->cpu       = R32(0xFF000030) & ~0xFFu;          /* PVR, low byte masked (0x10300700) */
    ci->ins_cache = (uint8_t)system_icache_idx;
    ci->data_cache = (uint8_t)system_dcache_idx;
    ci->name      = (uint16_t)add_string("SH7785 (SH4A)");
    ci->flags     = 0x80000000u;                       /* CPU_FLAG_FPU */
    if (((uint8_t *)shdr)[6] & 1)                      /* startup_header.flags1 VIRTUAL */
        ci->flags |= 0x40000000u;                      /* CPU_FLAG_MMU */

    ci->data_cache = (uint8_t)add_cache((int)system_dcache_idx, 0x22, 32, 0x400, &cache_dsh);
    ci->ins_cache  = (uint8_t)add_cache((int)system_icache_idx, 0x01, 32, 0x400, &cache_ish);
    ci->speed = cpu_freq ? (unsigned)(((uint64_t)cpu_freq * 0x431bde83u) >> 50) : 0;

    /* car 0x880118d6..0x88011912: if CCR.OCE==0 write CCR=0x90d (ICI|ICE|OCI|CB|OCE,
     * i.e. enable + invalidate), else CCR=0x105 (ICE|CB|OCE), via the P2 alias. */
    {
        unsigned ccr = (R32(0xFF00001C) & 1) ? 0x105u : 0x90du;
        ((void (*)(unsigned))((uintptr_t)sh7785_write_ccr | 0xA0000000u))(ccr);
    }
}

/* ======================================================================
 * hwinfo  (car: 0x88011980 == SDK init_hwinfo.o minus its kprintf)
 * ====================================================================== */
void init_hwinfo_sh7785(void)
{
    /* The default hw group + "unknown" bus are created by libstartup itself
     * (syspage_memory.o calls hwi_default; main.c must NOT call hwi_default() again:
     * our boot shows 4 items/0x48 bytes where the car has 2 items/0x28). */
    set_syspage_section(lsp + 0x80, 40);
}
