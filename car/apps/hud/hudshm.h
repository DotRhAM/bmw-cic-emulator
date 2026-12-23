/* hudshm.h -- RAM only (/dev/shmem/cichud): the picture the hud app chose -> hudlink, which draws it.
 * hudlink alone knows areas, order and pace: it always draws the newest picture, nothing queues up.
 * One writer per word.  The app beats several times a second; when that stops, hudlink takes the picture away and waits. */
#ifndef HUDSHM_H
#define HUDSHM_H
#include "hudfeed.h"
#define HUD_SHM     "/cichud"
#define HUD_MAGIC   0x44554843u         /* "CHUD" */
#define HUD_VERSION 1
enum { LINK_NONE = 0, LINK_WAIT, LINK_IDLE, LINK_DRAWING, LINK_BMW, LINK_REFUSED, LINK_FAILED };
typedef struct {
    unsigned magic, version, size;
    volatile unsigned seq, beat, quit;  /* app: seq odd while scene is written; quit: leave the channel, WHICH RESTARTS THE CIC */
    HudScene scene;
    volatile unsigned link_pid, link_state;                               /* hudlink */
} HudShm;
#define HUD_VALID(h) ((h)->magic == HUD_MAGIC && (h)->version == HUD_VERSION && (h)->size == sizeof(HudShm))
#endif
