/* smfb.c -- M3a step 0: drive QEMU's SM501 directly (no io-display, no libgf): map regs+VRAM, program the panel
 * for 1280x480x32, fill the same pattern as m3gf.c.  Proves the QEMU model + screendump + pixel checker. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <stdint.h>
#define RBASE 0x13e00000u
#define VBASE 0x10000000u
#define W 1280
#define H 480
static const unsigned bars[8] = { 0xFFFFFFFFu, 0xFFFFFF00u, 0xFF00FFFFu, 0xFF00FF00u, 0xFFFF00FFu, 0xFFFF0000u, 0xFF0000FFu, 0xFF000000u };
static const unsigned blocks[4] = { 0xFF102030u, 0xFF405060u, 0xFF8090A0u, 0xFFF0E0D0u };
static unsigned pixel_at(int x, int y)
{
    if (x < 2 || y < 2 || x >= W - 2 || y >= H - 2) return 0xFFFFFFFFu;
    if (y >= 16 && y < H - 96) return bars[x * 8 / W];
    if (y >= H - 96 && y < H - 48) { unsigned g = x * 255 / (W - 1); return 0xFF000000u | (g << 16) | (g << 8) | g; }
    if (y >= H - 48 && y < H - 16) return blocks[x * 4 / W];
    return 0xFF202020u;
}
int main(int argc, char **argv)
{
    volatile uint32_t *r = mmap(0, 0x200000, PROT_READ | PROT_WRITE | PROT_NOCACHE, MAP_SHARED | MAP_PHYS, NOFD, RBASE);
    uint32_t *v = mmap(0, 0x800000, PROT_READ | PROT_WRITE | PROT_NOCACHE, MAP_SHARED | MAP_PHYS, NOFD, VBASE);
    int x, y;
    if (r == MAP_FAILED || v == MAP_FAILED) { perror("mmap"); return 1; }
    printf("SMFB regs=%p vram=%p devid=0x%08x\n", (void *)r, (void *)v, r[0x60 / 4]);
    for (y = 0; y < H; y++) for (x = 0; x < W; x++) v[y * W + x] = pixel_at(x, y);
    {
        volatile uint32_t *dc = r + 0x80000 / 4;
        dc[0x00C / 4] = (argc > 1 && !strcmp(argv[1], "bad")) ? 0x0bfff000u : 0;   /* panel FB address (VRAM offset 0); "bad" = beyond VRAM: QEMU patch 0010 regression test */
        dc[0x010 / 4] = (W * 4 << 16) | (W * 4);    /* window width / fb width in bytes */
        dc[0x014 / 4] = 0; dc[0x018 / 4] = 0;       /* (width/height regs, unused by the model) */
        dc[0x024 / 4] = ((W + 40 - 1) << 16) | (W - 1);   /* H total / display end */
        dc[0x02C / 4] = ((H + 20 - 1) << 16) | (H - 1);   /* V total / display end */
        dc[0x000 / 4] = (1 << 27) | (1 << 26) | (1 << 25) | (1 << 24) | (1 << 2) | 2;   /* FPEN BIAS DATA VDD, EN, 32bpp */
    }
    printf("SMFB DRAWN %dx%d\n", W, H);
    fflush(stdout);
    sleep(3600);
    return 0;
}
