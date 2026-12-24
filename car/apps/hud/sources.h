/* sources.h -- the apps that feed the head-up display: found by themselves (hudfeed.h), ordered and switched by the user, one shown at a time */
#ifndef HUD_SOURCES_H
#define HUD_SOURCES_H
#include "hudshm.h"
#define SRC_MAX 16
#define SRC_TEST "test"                          /* built in, off at first: a picture to check the display without any app */
typedef struct {
    char name[16], title[24];
    int on;
    volatile HudFeed *f;                         /* 0: not seen since the start, or the test picture */
    unsigned beat, beat_t; int live;             /* live: it called hudfeed_put within HUD_STALE_MS */
    HudScene scene;                              /* its newest picture; visible 0 when it has nothing or is not live */
} Source;
typedef struct { Source s[SRC_MAX]; int n; int pace, number[HUD_COLOURS]; } Sources;      /* pace, number: hudshm.h, the user's */
void src_load(Sources *l, const char *conf);                               /* the user's order, then room for new ones */
int  src_save(const Sources *l, const char *conf);                         /* 0 or errno */
int  src_scan(Sources *l, const char *shmdir, const char *appsdir);        /* new feeds in, removed apps out; 1: the list changed */
void src_read(Sources *l, unsigned now_ms);
void tune_colours(HudScene *s, const char *what, int number);              /* the chart: 0..15 in four rows, and WHAT's number */
void tune_speed(HudScene *s, unsigned now_ms, int pace);                   /* a bar that never stands still */
int  src_choose(const Sources *l);                                         /* the first that is on and has something to show, -1 none */
void src_move(Sources *l, int from, int to);
#endif
