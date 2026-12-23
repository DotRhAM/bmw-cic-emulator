/* draw.h -- letters and shapes into a 32-bit picture; plain C, also built on the Mac (tests/test_car.py) */
#ifndef CAR_DRAW_H
#define CAR_DRAW_H
#include <stdint.h>
enum { SMALL, MID, BIG, HUGE_ };
typedef struct { uint32_t *px; unsigned pitch; int w, h; } Canvas;       /* pitch in pixels; 0xRRGGBBAA */
#define C_BG    0x141414FFu
#define C_BAR   0x1D1A15FFu
#define C_PANEL 0x202020FFu
#define C_LINE  0x3A3A3AFFu
#define C_CREAM 0xD8B98CFFu
#define C_WHITE 0xF2F2F2FFu
#define C_GREY  0x8D8D8DFFu
#define C_FOCUS 0xE8450FFFu
#define C_GREEN 0x6FB36FFFu
#define C_ORANGE 0xF0A020FFu
#define C_RED   0xE02A1AFFu
void box(Canvas *c, int x, int y, int w, int h, uint32_t col);
void panel(Canvas *c, int x, int y, int w, int h, uint32_t fill, uint32_t edge, int thick);        /* rounded */
int  text_w(int font, const char *s);
int  text_h(int font);
int  text(Canvas *c, int font, int x, int y, const char *s, uint32_t col, int max);                /* y: top; max: width, 0 = no limit.  -> end x */
void text_r(Canvas *c, int font, int right, int y, const char *s, uint32_t col);
void text_c(Canvas *c, int font, int mid, int y, const char *s, uint32_t col);
void disc(Canvas *c, int cx, int cy, int r, uint32_t col);
void gauge(Canvas *c, int cx, int cy, int r, int thick, double v, double warn);                    /* 0..1; warn >= 1: none */
void arc(Canvas *c, int cx, int cy, int r, int thick, double from, double to, uint32_t col);       /* degrees, 0 = right, clockwise */
void spoke(Canvas *c, double x0, double y0, double x1, double y1, double w0, double w1, uint32_t col);  /* a line, w0 wide at its start, w1 at its end */
void graph(Canvas *c, int x, int y, int w, int h, const float *v, int n, int full, double lo, double hi, uint32_t col);
#endif
