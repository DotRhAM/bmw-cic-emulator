#include "pixels.h"
#include <string.h>

int cf_gfx_surface_valid(const CfGfxSurface *s)
{
    unsigned bpp;
    if (!s || !s->pixels || s->width < 1 || s->height < 1 ||
        s->width > CF_GFX_MAX_WIDTH || s->height > CF_GFX_MAX_HEIGHT)
        return 0;
    if (s->format == CF_GFX_BGRA8888) bpp = 4;
    else if (s->format == CF_GFX_RGB565_LE) bpp = 2;
    else return 0;
    if (s->stride < (unsigned)s->width * bpp || s->stride > 1048576u)
        return 0;
    return s->capacity >= (size_t)s->stride * (unsigned)s->height;
}

int cf_gfx_blit(const CfGfxSurface *s, int x, int y, int w, int h,
                const unsigned char *src, size_t bytes)
{
    int row, col;
    unsigned bpp;
    if (!cf_gfx_surface_valid(s) || !src || x < 0 || y < 0 || w < 1 || h < 1 ||
        x >= s->width || y >= s->height || w > s->width - x || h > s->height - y ||
        bytes < (size_t)w * (unsigned)h * 4u) return -1;
    bpp = s->format == CF_GFX_BGRA8888 ? 4u : 2u;
    for (row = 0; row < h; ++row) {
        unsigned char *dst = s->pixels + (size_t)(y + row) * s->stride + (unsigned)x * bpp;
        const unsigned char *p = src + (size_t)row * (unsigned)w * 4u;
        if (bpp == 4u) memcpy(dst, p, (size_t)w * 4u);
        else for (col = 0; col < w; ++col, p += 4, dst += 2) {
            unsigned rgb = ((unsigned)(p[2] >> 3) << 11) |
                           ((unsigned)(p[1] >> 2) << 5) | (p[0] >> 3);
            dst[0] = (unsigned char)rgb;
            dst[1] = (unsigned char)(rgb >> 8);
        }
    }
    return 0;
}

int cf_gfx_blit_rect(const CfGfxSurface *s, int x, int y, int w, int h,
                     const unsigned char *src, unsigned stride)
{
    int row, col;
    unsigned bpp;
    if (!cf_gfx_surface_valid(s) || !src || x < 0 || y < 0 || w < 1 || h < 1 ||
        x >= s->width || y >= s->height || w > s->width - x || h > s->height - y ||
        stride < (unsigned)w * 4u) return -1;
    bpp = s->format == CF_GFX_BGRA8888 ? 4u : 2u;
    for (row = 0; row < h; ++row) {
        unsigned char *dst = s->pixels + (size_t)(y + row) * s->stride + (unsigned)x * bpp;
        const unsigned char *p = src + (size_t)row * stride;
        if (bpp == 4u) memcpy(dst, p, (size_t)w * 4u);
        else for (col = 0; col < w; ++col, p += 4, dst += 2) {
            unsigned rgb = ((unsigned)(p[2] >> 3) << 11) |
                           ((unsigned)(p[1] >> 2) << 5) | (p[0] >> 3);
            dst[0] = (unsigned char)rgb;
            dst[1] = (unsigned char)(rgb >> 8);
        }
    }
    return 0;
}
