/* pages.h -- what the app shows, drawn from a plain description (also on the Mac: tests/test_car.py) */
#ifndef CAR_PAGES_H
#define CAR_PAGES_H
#include "draw.h"
#include "live.h"
#include "units.h"
enum { T_LIVE, T_FAULTS, T_VALUES, T_RECORD, TABS };
enum { S_TILE, S_DIAL, S_GRAPH, S_LIGHTS };       /* how a value is shown on the live page; S_LIGHTS: a dial, with shift lights above the page (engine speed only) */
#define GRAPHS 4                                 /* on one page */
#define FROWS 32
typedef struct { int s, kb, on; char date[24]; } RecFile;
typedef struct {
    int tab, sel, detail;                        /* detail: value of the page of one value, -1: none */
    unsigned long long on, hud;                  /* ticked; shown on the head-up display */
    unsigned char style[NV];
    int band;                                    /* the engine speed on the head-up display as the band (revband.h), not a bar */
    int rpm_max, edit;                           /* Max rpm, the user's: red and all shift lights from here on, the scale ends at the next full thousand; edit: the knob changes it */
    Live live; int hist_n; float hist[HIST];     /* of the page of one value */
    int gv[GRAPHS], gn; float gh[GRAPHS][HIST];  /* of the graphs on the live page: their values */
    char fault[FROWS][64]; int nfault, fback;    /* the fault reader's rows; fback: a page below its first */
    RecFile rec[RECS];
} Pages;
int  page_items(const Pages *p);                 /* how many things can be selected */
int  tile_value(const Pages *p, int item);       /* the value of tile ITEM, -1 none */
int  row_value(int item);                        /* the value of line ITEM on the checklist */
void page_draw(Canvas *c, const Pages *p);
void tile_draw(Canvas *c, const Pages *p, int item);         /* only this tile, dial or graph of the live page again */
void lights_draw(Canvas *c, const Pages *p);
int  live_page(const Pages *p, int item);        /* the live page ITEM is on */
int  live_graphs(const Pages *p, int *v);        /* the values shown as a graph on the page of the selected one */
int  styles(int v);                              /* how many styles value V has */
void value_text(char *to, int v, double x);
double value_top(int v, int rpm_max);            /* the end of the scale; from here on red (0: never) */
double value_warn(int v, int rpm_max);
#define RPM_LOW 4000
#define RPM_HIGH 9000
#define RPM_STEP 100
#define ROW_RPM 2                                /* the row on the page of the engine speed */
const char *live_word(const Pages *p, char *b, int size);
#endif
