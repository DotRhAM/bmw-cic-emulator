/* hudshm.h -- RAM only (/dev/shmem/cichud): the picture the hud app chose -> hudlink, which draws it.
 * hudlink alone knows areas, order and pace: it always draws the newest picture, nothing queues up.
 * One writer per word.  The app beats several times a second; when that stops, hudlink takes the picture away and waits. */
#ifndef HUDSHM_H
#define HUDSHM_H
#include "hudfeed.h"
#define HUD_SHM     "/cichud"
#define HUD_MAGIC   0x44554843u         /* "CHUD" */
#define HUD_VERSION 2
#define PACE_SLOW 120                    /* ms between two commands: the pace every test on the car had until 2026-12-23 */
#define PACE_FIRST 24                    /* until the user chooses: seen on the car on 2026-12-24, smooth, nothing refused */
#define PACE_MIN 5
#define COLOUR_BMW 4                     /* the number BMW's own arrows have on a head-up display: white, amber with the lights changed */
#define COLOUR_ORANGE 2                  /* seen on the car's display, 2026-12-24 (docs/hud.md) */
#define COLOUR_RED 3
#define COLOUR_WHITE 7                   /* white also when the others are amber; there is no green */
enum { LINK_NONE = 0, LINK_WAIT, LINK_IDLE, LINK_DRAWING, LINK_BMW, LINK_REFUSED, LINK_FAILED };
typedef struct {
    unsigned magic, version, size;
    volatile unsigned seq, beat, quit;  /* app: seq odd while scene is written; quit: leave the channel, WHICH RESTARTS THE CIC */
    HudScene scene;
    volatile unsigned pace; volatile unsigned char number[HUD_COLOURS];   /* app: ms between two commands; the display's colour for each meaning */
    volatile unsigned link_pid, link_state, took;                         /* hudlink; took: ms the last whole picture needed */
} HudShm;
#define HUD_VALID(h) ((h)->magic == HUD_MAGIC && (h)->version == HUD_VERSION && (h)->size == sizeof(HudShm))
#endif
