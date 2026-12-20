/* naashm.h -- shared state of the native Android Auto path (car/apps/naa/notes/native-aa-design.md):
 *   NaaShim.so (inside HmiMain, plugin dir Plugins/NAA)  <->  naad (native AA daemon, own process)  <->  naasup (supervisor).
 * One POSIX shm object, RAM only.  Single producer (shim, HMI thread) / single consumer (naad) key ring; every other word has
 * exactly one writer.  No locks: nothing in here can block HmiMain.  Same layout idea as emu/app/appshm.h (proven handoff). */
#ifndef NAASHM_H
#define NAASHM_H
#define NAASHM_NAME  "/naashim"
#define NAASHM_MAGIC 0x4e414153u      /* "NAAS" */
#define NAASHM_NEV   64
#define NAASHM_VERSION 2              /* 2: + settings block (appset.h) */
#include "appset.h"
/* iDrive codes as HmiMain's terminalUI page delivers them (field 11 low 16 bits): 2 BACK, 8 push, 9 N, 10 S, 11 W, 12 E,
 * 13 rotate cw, 14 rotate ccw (rotary events are release-only, steps in field 11 high 16 bits) */
typedef struct { unsigned code, steps, down, seq; } NaaEv;
enum { NAA_SESS_IDLE = 0, NAA_SESS_STARTING = 1, NAA_SESS_RUNNING = 2, NAA_SESS_VIDEO = 3, NAA_SESS_ENDED = 4, NAA_SESS_NOLIB = 5 };
typedef struct {
    unsigned magic, version;
    /* written by the shim */
    volatile unsigned focus;        /* 1 while the AA page owns the HMI focus (= AA owns screen + iDrive) */
    volatile unsigned focus_seq;    /* ++ on every change */
    volatile unsigned widx;         /* key ring write index (free running) */
    volatile unsigned n_keys, n_opens, n_leaves, n_spawns;
    volatile unsigned sup_pid;      /* supervisor pid the shim spawned */
    /* written by naad */
    volatile unsigned ridx;         /* key ring read index */
    volatile unsigned app_pid;
    volatile unsigned app_beat;     /* ++ every loop: the supervisor's hang detector */
    volatile unsigned app_want;     /* bit0: naad takes BACK (short BACK -> phone; held >= 1 s still leaves); bit1: leave at the next key */
    volatile unsigned sess;         /* NAA_SESS_* */
    volatile unsigned frames;       /* video frames handed to the decoder path */
    volatile unsigned lm_owned;     /* 1 while naad has replaced the visible layermanager set (Full screen: video cid only) */
    /* written by the supervisor */
    volatile unsigned app_state;    /* 0 never started, 1 running, 2 exited clean, 3 died (display restored by the supervisor) */
    NaaEv ev[NAASHM_NEV];
    AppSettings set;                /* settings page: declared + kept current by naad, choices from the shim (appset.h) */
} NaaShm;
#endif
