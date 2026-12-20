/* dg_scale.c -- nearest-neighbour 320x200 upscale + colour swizzle into a
 * strided destination region (the presentation canvas).
 *
 * This is the per-frame hot path on the SH4, so it is written as a pure
 * function with no allocation, no per-pixel calls and no floating point.
 *
 * Input  : doomgeneric's DG_ScreenBuffer, one uint32 per pixel, 0x00RRGGBB.
 * Output : CIC VFB pixels, one uint32 per pixel, word 0xRRGGBBAA (alpha low;
 *          proven on the unit, see DG_CONV).
 *
 * Two arrangements of the same mapping:
 *   scale_kx()  -- dw == sw*2 (aspect-correct 640x480) or sw*4 (fill
 *                  1280x480). For each source pixel the swizzled word is
 *                  computed ONCE and stored k times into each of the two or
 *                  three destination rows it owns (480/200 = 12/5).
 *   scale_gen() -- any other upscale. Precomputed x/y maps, one gather per
 *                  destination pixel.
 *
 * No state escapes the process; nothing here touches the device.
 */
#include "dg_scale.h"
#include <stddef.h>

static int s_sw, s_sh, s_dw, s_dh;
static int s_ready;
static int s_kx;              /* integer horizontal factor (2/4) or 0 = generic */

static uint16_t s_xmap[DG_SCALE_MAX_DST_W];
static uint16_t s_ymap[DG_SCALE_MAX_DST_H];
/* destination row span of each source row: start[sy] .. start[sy+1] */
static uint16_t s_ystart[DG_SCALE_MAX_SRC_H + 1];

/* Pixel encoding the CIC compositor reads from a VFB (proven on the unit,
 * p_bench v5, captures/bench/20261217T065041Z-pfmt.log): the 32-bit word is
 * 0xRRGGBBAA -- alpha in the LOW byte. The old software blit produced it by
 * rotating 0xAARRGGBB left by 8; the DMA path copies bytes unchanged, so we
 * produce it here. Doom's word is 0x00RRGGBB. */
#define DG_CONV(px) (((px) << 8) | 0xFFu)

int dg_scale_init(int sw, int sh, int dw, int dh)
{
    int i, s, sy;
    s_ready = 0;
    s_kx = 0;
    if (sw < 1 || sh < 1 || dw < 1 || dh < 1) return -1;
    if (sw > DG_SCALE_MAX_SRC_W || sh > DG_SCALE_MAX_SRC_H) return -1;
    if (dw > DG_SCALE_MAX_DST_W || dh > DG_SCALE_MAX_DST_H) return -1;
    s_sw = sw; s_sh = sh; s_dw = dw; s_dh = dh;

    /* One convention for BOTH axes and both code paths: source index s owns
     * the destination range [floor(s*dst/src), floor((s+1)*dst/src)). The
     * inverse tables are filled FROM the runs, not from a destination-first
     * formula (floor(d*size/size) is not the inverse of that floor), so the
     * generic path maps exactly as the kx fast path does.
     *
     * 1280/320 = 4 exactly, 480/200 = 12/5 => 120 source rows own 2 rows and
     * 80 own 3, totalling 480. */
    for (i = 0; i < dw; i++) s_xmap[i] = 0xFFFFu;
    for (s = 0; s < sw; s++) {
        unsigned a = ((unsigned)s * (unsigned)dw) / (unsigned)sw;
        unsigned b = ((unsigned)(s + 1) * (unsigned)dw) / (unsigned)sw;
        for (i = (int)a; i < (int)b && i < dw; i++) s_xmap[i] = (uint16_t)s;
    }
    for (i = 0; i < dw; i++) if (s_xmap[i] == 0xFFFFu) return -1; /* downscale */

    for (i = 0; i < dh; i++) s_ymap[i] = 0xFFFFu;
    for (sy = 0; sy <= sh; sy++)
        s_ystart[sy] = (uint16_t)(((unsigned)sy * (unsigned)dh) / (unsigned)sh);
    for (sy = 0; sy < sh; sy++) {
        int a = s_ystart[sy], b = s_ystart[sy + 1];
        if (b <= a) return -1;                  /* downscale is not supported */
        if (b - a > 8) return -1;               /* fast path holds at most 8 row pointers */
        for (i = a; i < b; i++) s_ymap[i] = (uint16_t)sy;
    }
    for (i = 0; i < dh; i++) if (s_ymap[i] == 0xFFFFu) return -1;

    s_kx = (dw == sw * 4) ? 4 : (dw == sw * 2) ? 2 : 0;
    s_ready = 1;
    return 0;
}

int dg_scale_ready(void) { return s_ready; }
int dg_scale_kx(void) { return s_kx; }
int dg_scale_dw(void) { return s_dw; }
int dg_scale_dh(void) { return s_dh; }

/* Integer-factor fast path: each source pixel is swizzled ONCE and stored k
 * times into each of the n destination rows it owns (n = 2 or 3 for 480/200).
 * Stores only -- the destination is never read, which matters because it is a
 * GF surface the blitter reads, not a cache-friendly heap buffer.
 *
 * The stores are spelled out (no inner k / row loop): gcc 3.3.5 on SH4 did
 * not unroll the earlier `for (k = 0; k < K; k++)` form, which cost ~3 ms per
 * frame on the unit. n == 2 and n == 3 are the only spans 480/200 produces;
 * the last branch keeps any other ratio correct. */
#define ST2(d, v) do { (d)[0] = (v); (d)[1] = (v); } while (0)
#define ST4(d, v) do { (d)[0] = (v); (d)[1] = (v); (d)[2] = (v); (d)[3] = (v); } while (0)

static void rows_k2(const uint32_t *s, uint32_t **r, int n, int w)
{
    int x, j;
    if (n == 2) {
        uint32_t *a = r[0], *b = r[1];
        for (x = 0; x < w; x++, a += 2, b += 2) {
            uint32_t v = DG_CONV(s[x]);
            ST2(a, v); ST2(b, v);
        }
    } else if (n == 3) {
        uint32_t *a = r[0], *b = r[1], *c = r[2];
        for (x = 0; x < w; x++, a += 2, b += 2, c += 2) {
            uint32_t v = DG_CONV(s[x]);
            ST2(a, v); ST2(b, v); ST2(c, v);
        }
    } else {
        for (x = 0; x < w; x++) {
            uint32_t v = DG_CONV(s[x]);
            for (j = 0; j < n; j++) ST2(r[j] + 2u * (unsigned)x, v);
        }
    }
}

static void rows_k4(const uint32_t *s, uint32_t **r, int n, int w)
{
    int x, j;
    if (n == 2) {
        uint32_t *a = r[0], *b = r[1];
        for (x = 0; x < w; x++, a += 4, b += 4) {
            uint32_t v = DG_CONV(s[x]);
            ST4(a, v); ST4(b, v);
        }
    } else if (n == 3) {
        uint32_t *a = r[0], *b = r[1], *c = r[2];
        for (x = 0; x < w; x++, a += 4, b += 4, c += 4) {
            uint32_t v = DG_CONV(s[x]);
            ST4(a, v); ST4(b, v); ST4(c, v);
        }
    } else {
        for (x = 0; x < w; x++) {
            uint32_t v = DG_CONV(s[x]);
            for (j = 0; j < n; j++) ST4(r[j] + 4u * (unsigned)x, v);
        }
    }
}

static void scale_kx(const uint32_t *src, uint32_t *dst, size_t stride)
{
    int sy, j;
    uint32_t *r[8];
    for (sy = 0; sy < s_sh; sy++) {
        const uint32_t *s = src + (size_t)sy * (size_t)s_sw;
        int y0 = s_ystart[sy];
        int n = (int)s_ystart[sy + 1] - y0;
        if (n > 8) n = 8;                      /* init caps vertical ratio well below */
        for (j = 0; j < n; j++) r[j] = dst + (size_t)(y0 + j) * stride;
        if (s_kx == 4) rows_k4(s, r, n, s_sw);
        else rows_k2(s, r, n, s_sw);
    }
}

static void scale_gen(const uint32_t *src, uint32_t *dst, size_t stride)
{
    int y, x;
    for (y = 0; y < s_dh; y++) {
        const uint32_t *s = src + (size_t)s_ymap[y] * (size_t)s_sw;
        uint32_t *d = dst + (size_t)y * stride;
        for (x = 0; x < s_dw; x++) d[x] = DG_CONV(s[s_xmap[x]]);
    }
}

void dg_scale_frame(const uint32_t *src, uint32_t *dst, size_t dst_stride_words)
{
    if (!s_ready || !src || !dst || dst_stride_words < (size_t)s_dw) return;
    if (s_kx) scale_kx(src, dst, dst_stride_words);
    else scale_gen(src, dst, dst_stride_words);
}
