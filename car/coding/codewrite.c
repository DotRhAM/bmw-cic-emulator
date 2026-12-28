/* codewrite.c -- changes single bytes of the coding, and nothing else.  The same file runs on the emulated units and on the car
 * (`cic car coding` uploads it to RAM and removes it afterwards; docs/research/CODING-WRITE-PATH.md 2.2, 5).
 *
 *   codewrite BLOCK:OFFSET:OLD:NEW ...        numbers in hex; BLOCK: one of the six Cod_Master files
 *
 * First every byte named is compared with OLD: one that differs ends the run and nothing was written.  Then one write() of one byte
 * each, the server's cache is cleared, and the whole file is read again: it must be what it was with exactly the NEW bytes.
 * The rules come from the code of the car's vdev-eeprom: write() returns when the EEPROM has the byte; the file position does not
 * move after a write; an offset past the end would stop the server (checked here before anything is written); the cache takes a byte
 * before the EEPROM does, so a read proves something only after the cache was cleared.
 * Exit code 0 and "CODEWRITE ok N" = all N bytes are in the EEPROM; 2 = nothing was written; 1 = something may have been written. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <devctl.h>

#define DIR "/dev/eeprom/Coding/Cod_Master/"
#define CLEAR_CACHE 0xc0050504
#define MAXSIZE 256            /* the largest of the files has 120 bytes */
#define MAXCHANGES 128

static const char *const NAMES[] = { "HMI", "ExBox", "Audio_System", "Telefon_Telematik_Online", "System_Adjustment", "APIX" };
#define NBLOCKS ((int)(sizeof NAMES / sizeof NAMES[0]))
static struct { int fd, len; unsigned char want[MAXSIZE]; } B[NBLOCKS];
static struct { int block; unsigned off, old, new; } C[MAXCHANGES];

/* the file as the EEPROM has it; its length, -1 on an error */
static int load(int fd, unsigned char *buf)
{
    char data[5]; int n, rc;
    memset(data, 0, sizeof data);
    if ((rc = devctl(fd, (int)CLEAR_CACHE, data, sizeof data, NULL)) != EOK) { errno = rc; return -1; }
    if (lseek(fd, 0, SEEK_SET) == -1) return -1;
    n = read(fd, buf, MAXSIZE);
    return n;
}

static int hex(const char *s, unsigned max, unsigned *out)
{
    char *e; unsigned long v = strtoul(s, &e, 16);
    if (e == s || (*e && *e != ':') || v > max) return 0;
    *out = (unsigned)v; return 1;
}

int main(int argc, char **argv)
{
    int i, b, n = argc - 1; unsigned char now[MAXSIZE]; char path[96];
    if (n < 1 || n > MAXCHANGES) { printf("CODEWRITE refused: usage: codewrite BLOCK:OFFSET:OLD:NEW ... (hex, at most %d)\n", MAXCHANGES); return 2; }
    for (b = 0; b < NBLOCKS; b++) B[b].fd = -1;
    for (i = 0; i < n; i++) {
        const char *a = argv[i + 1], *p = strchr(a, ':'), *q = p ? strchr(p + 1, ':') : NULL, *r = q ? strchr(q + 1, ':') : NULL;
        for (b = 0; r && b < NBLOCKS; b++) if (strlen(NAMES[b]) == (size_t)(p - a) && !strncmp(a, NAMES[b], p - a)) break;
        if (!r || b == NBLOCKS || strchr(r + 1, ':') || !hex(p + 1, MAXSIZE - 1, &C[i].off) || !hex(q + 1, 255, &C[i].old) || !hex(r + 1, 255, &C[i].new)) {
            printf("CODEWRITE refused: %s\n", a); return 2;
        }
        C[i].block = b;
        if (B[b].fd == -1) {
            snprintf(path, sizeof path, DIR "%s", NAMES[b]);
            if ((B[b].fd = open(path, O_RDWR)) == -1 || (B[b].len = load(B[b].fd, B[b].want)) < 1) {
                printf("CODEWRITE refused: cannot read %s: %s\n", path, strerror(errno)); return 2;
            }
        }
        if ((int)C[i].off >= B[b].len) { printf("CODEWRITE refused: %s has %d bytes\n", NAMES[b], B[b].len); return 2; }
        if (B[b].want[C[i].off] != C[i].old) { printf("CODEWRITE refused: %s is not what was read before\n", a); return 2; }   /* also: a byte named twice */
        B[b].want[C[i].off] = (unsigned char)C[i].new;
    }
    for (i = 0; i < n; i++) {
        unsigned char v = (unsigned char)C[i].new;
        errno = EOK;
        if (lseek(B[C[i].block].fd, C[i].off, SEEK_SET) == -1 || write(B[C[i].block].fd, &v, 1) != 1) {
            printf("CODEWRITE FAILED at %s after %d of %d: %s\n", argv[i + 1], i, n, strerror(errno)); return 1;
        }
    }
    for (b = 0; b < NBLOCKS; b++) {
        if (B[b].fd == -1) continue;
        if (load(B[b].fd, now) != B[b].len || memcmp(now, B[b].want, B[b].len)) { printf("CODEWRITE FAILED: %s reads back differently\n", NAMES[b]); return 1; }
        close(B[b].fd);
    }
    printf("CODEWRITE ok %d\n", n);
    return 0;
}
