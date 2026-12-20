#ifndef DG_SCALE_H
#define DG_SCALE_H
#include <stddef.h>
#include <stdint.h>

/* Upper bounds mirror cf_gfx (CF_GFX_MAX_WIDTH/HEIGHT) so a bad argument is
 * rejected here rather than at the layermanager call. */
#define DG_SCALE_MAX_SRC_W 640
#define DG_SCALE_MAX_SRC_H 400
#define DG_SCALE_MAX_DST_W 2048
#define DG_SCALE_MAX_DST_H 1024

/* Build the nearest-neighbour mapping. Returns 0 on success, -1 if a size is
 * out of range or the mapping is not representable. */
int dg_scale_init(int sw, int sh, int dw, int dh);

/* 1 when init succeeded. */
int dg_scale_ready(void);
/* Integer horizontal factor of the fast path: 4 (fill 1280x480), 2 (aspect
 * 640x480), or 0 when the generic per-pixel path is used. */
int dg_scale_kx(void);
int dg_scale_dw(void);
int dg_scale_dh(void);

/* src: sw*sh words, 0x00RRGGBB (doomgeneric's rgba8888 buffer).
 * dst: top-left of a dw x dh region, rows dst_stride_words apart (>= dw);
 *      CIC VFB word 0xRRGGBBAA (alpha low byte). Only the region is written.
 * Fast path when dw == 2*sw or 4*sw: each source pixel is converted once and
 * written into every destination row/column it covers, 32-bit stores only. */
void dg_scale_frame(const uint32_t *src, uint32_t *dst, size_t dst_stride_words);

#endif
