#ifndef CF_GFX_PIXELS_H
#define CF_GFX_PIXELS_H
#include <stddef.h>
#define CF_GFX_BGRA8888 1u
#define CF_GFX_RGB565_LE 2u
#define CF_GFX_MAX_WIDTH 2048
#define CF_GFX_MAX_HEIGHT 1024
typedef struct {
    unsigned char *pixels;
    size_t capacity;
    int width, height;
    unsigned stride, format;
} CfGfxSurface;
int cf_gfx_surface_valid(const CfGfxSurface *s);
/* Source: tightly packed opaque BGRA8888. Invalid rectangles are rejected. */
int cf_gfx_blit(const CfGfxSurface *s, int x, int y, int w, int h,
                const unsigned char *src, size_t bytes);
/* Rectangle from a source with its own stride (>= w*4). */
int cf_gfx_blit_rect(const CfGfxSurface *s, int x, int y, int w, int h,
                     const unsigned char *src, unsigned stride);
#endif
