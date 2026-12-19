/* appshm.h -- shared state between the handoff shim (HmiMain plugin, src/shim.cpp), the supervisor (src/cicsup.c), the app
 * restorer (src/appd.c) and a native app.  One POSIX shm object, RAM only.  Single producer (shim, HMI thread) / single consumer
 * (app) event ring; every other word is written by exactly one side.  No locks: nothing in here can block HmiMain.
 * Version 2 (installer): the shim never spawns from the HDD; "Open" is a counter the supervisor reacts to. */
#ifndef APPSHM_H
#define APPSHM_H
#define APPSHM_NAME  "/appshim"
#define APPSHM_MAGIC 0x41505348u      /* "APSH" */
#define APPSHM_NEV   64
/* iDrive codes as HmiMain's terminalUI page delivers them (field 11 low 16 bits): 2 BACK, 8 push, 9 N, 10 S, 11 W, 12 E, 13 cw, 14 ccw */
typedef struct { unsigned code, steps, down, seq; } AppEv;
typedef struct {
    unsigned magic, version;
    /* written by the shim */
    volatile unsigned focus;        /* 1 while the app's page owns the HMI focus (= the app owns screen + iDrive) */
    volatile unsigned focus_seq;    /* ++ on every change */
    volatile unsigned widx;         /* ring write index (free running) */
    volatile unsigned n_keys, n_opens, n_leaves, n_boot;  /* n_boot: 1 once the shim's boot hook ran (it spawned the supervisor launcher) */
    volatile unsigned boot_pid;     /* pid of the launcher (/bin/ksh) the boot hook spawned, 0 if the spawn failed */
    /* written by the app */
    volatile unsigned ridx;         /* ring read index */
    volatile unsigned app_pid;
    volatile unsigned app_beat;     /* ++ every loop */
    volatile unsigned app_want;     /* bit0: app handles BACK itself; bit1: app asks to leave (honoured at the next key) */
    /* written by the supervisor / appd */
    volatile unsigned app_state;    /* 0 idle/starting, 1 running, 2 exited clean, 3 died (display restored), 4 not available */
    volatile unsigned sup_pid;      /* supervisor (cicsup) pid */
    volatile unsigned sup_beat;     /* ++ every supervisor loop (about 1 s) */
    volatile unsigned opens_seen;   /* supervisor: last n_opens it acted on */
    AppEv ev[APPSHM_NEV];
} AppShm;
#endif
