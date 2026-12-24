/* cicapps.h -- the platform's ONE shared-memory object (RAM only, POSIX shm "/cicapps" = /dev/shmem/cicapps).
 * Shared by the shim inside HmiMain (shim.cpp), the supervisor (cicsup.c), every app, and the read-only probe (cicprobe apps).
 * Fixed size, versioned.  No locks: every word has exactly one writer (named on each field), so nothing here can make the HMI
 * thread wait.  The shim interprets no app-specific value: it shows what the supervisor declared (title) and what the app
 * published (status text, settings), and hands the user's actions back as counters, focus words and key events.
 *
 *   platform  : magic/version/size; the shim's boot hook; the supervisor's pid + heartbeat + generation of the app list.
 *   app slot  : one per installed app (CICAPPS_MAX).  Declared by the supervisor from the app's manifest
 *               (/mnt/hbuser/cicapps/apps/<name>/app.conf); lifecycle by the supervisor; screen/key handoff by the shim;
 *               heartbeat, status text, BACK/leave wishes and the settings block (appset.h) by the app.
 * An app finds its slot in the environment the supervisor gives it: CICAPP_SLOT (index), CICAPP_NAME, CICAPP_DIR. */
#ifndef CICAPPS_H
#define CICAPPS_H
#include "appset.h"
#define CICAPPS_SHM     "/cicapps"
#define CICAPPS_MAGIC   0x53504143u     /* "CAPS" */
#define CICAPPS_VERSION 4               /* 4: the wheel's voice button and calls (hmi_want, voice_n, calls_n, conn_*) */
#define CICAPPS_MAX     16              /* app slots.  An app keeps its slot (cicsup, etc/slots); row k of the shim's app list = slot k */
#define CICAPPS_NEV     64              /* key ring per app */
#define CICAPPS_NAME    16              /* app name = its directory name: [a-z0-9_-], 1..15 characters */
#define CICAPPS_TITLE   24              /* shown in the HMI: list row and "Open <title>" (the entry itself is the fixed "Apps") */
#define CICAPPS_STATUS  32              /* the app's own status text ("Status: <text>" on its page) */
#define CICAPPS_NONE    0xffffffffu

/* iDrive codes as HmiMain's terminalUI page delivers them (field 11 low 16 bits): 2 BACK, 8 push, 9 N, 10 S, 11 W, 12 E,
 * 13 rotate cw, 14 rotate ccw (rotary events are release-only, detents in steps) */
typedef struct { unsigned code, steps, down, seq; } CicEv;

/* app_state (supervisor) */
enum { APP_IDLE = 0,            /* never started this boot, or being started */
       APP_RUNNING = 1,         /* process alive */
       APP_EXITED = 2,          /* ended with exit(0): it restored the screen itself */
       APP_DIED = 3,            /* died, was killed or hung: the supervisor ran its restore hooks and gave the screen back */
       APP_UNAVAILABLE = 4 };   /* cannot start: program missing, spawn failed or the app's DISABLE file exists */
/* app_want bits (app) */
enum { WANT_BACK = 1,           /* the app takes BACK: a short BACK goes to the app, BACK held >= 1 s still leaves */
       WANT_LEAVE = 2 };        /* leave the app's page: at the next key or within about a second */

enum { HMI_VOICE_BUTTON = 1,    /* the wheel's voice button: presses go to the app, BMW's voice control does not see them */
       HMI_CALLS = 2,           /* a telephone call does not open BMW's call pages over the app; the car still handles the call */
       HMI_VOICE_MIC = 4,       /* a press of the voice button asks for the microphone at once (else within a second of conn_want);
                                   conn_want must follow within 3 s to keep it */
       HMI_SOUND = 8 };         /* the app will need sound connections: the shim gets ready for them, and grants CONN_VOICE also while
                                   the app runs behind BMW's pages.  The microphone: only on screen */
enum { CONN_MIC = 0x2E,         /* sound connections of the car an app can ask for: the microphone (io-audio FACBMIC; only while it is on screen), */
       CONN_VOICE = 0x58 };     /* the voice of the navigation (FABNavi); units for Asia have none */

typedef struct {
    /* supervisor: the declaration from app.conf.  present is cleared before and set after the other fields are written */
    volatile unsigned present;
    volatile unsigned decl_gen;             /* ++ on every (re)declaration */
    volatile unsigned hidden;               /* 1 = page=no: an app without a page, not in the shim's list */
    char name[CICAPPS_NAME];
    char title[CICAPPS_TITLE];
    /* supervisor: lifecycle */
    volatile unsigned app_state;            /* APP_* */
    volatile unsigned app_pid;
    volatile unsigned opens_seen;           /* last n_opens it acted on */
    volatile unsigned open_until;           /* the app may open itself: new value = one permission for the shim, valid until this
                                               time (CLOCK_MONOTONIC ms) */
    /* shim */
    volatile unsigned n_opens;              /* ++ on "Open": the supervisor starts the app if it is not running */
    volatile unsigned focus;                /* 1 while the app's terminalUI page owns the HMI focus (= the app owns screen + iDrive) */
    volatile unsigned focus_seq;            /* ++ on every focus change */
    volatile unsigned widx;                 /* key ring write index (free running) */
    volatile unsigned n_keys, n_leaves;
    volatile unsigned open_seen;            /* last open_until it acted on */
    volatile unsigned conn_have;            /* the sound connection the car granted this app (CONN_*), 0 = none */
    volatile unsigned calls_n;              /* ++ per call page of BMW's that was held back (HMI_CALLS) */
    volatile unsigned voice_n;              /* ++ per press of the wheel's voice button that went to this app (HMI_VOICE_BUTTON) */
    /* app */
    volatile unsigned ridx;                 /* key ring read index */
    volatile unsigned app_beat;             /* ++ at least every second: the supervisor's hang detector */
    volatile unsigned app_want;             /* WANT_* */
    volatile unsigned hmi_want;             /* HMI_*: what of the car's own controls the app takes while it is on screen */
    volatile unsigned conn_want;            /* CONN_*: the sound connection the app needs, 0 = none.  Given back when the app no longer wants
                                               it or dies; the microphone, and without HMI_SOUND the voice too, when it leaves the screen */
    volatile unsigned screen_owned;         /* 1 while the app replaced the visible layermanager set: the supervisor shows the
                                               HMI's displayable again if the app dies */
    volatile unsigned open_req;             /* ++ asks to come on screen without a button press; honoured only with
                                               can_open_itself=yes in app.conf, dropped while the rear-view camera is up */
    volatile unsigned status_seq;           /* ++ after status changed */
    char status[CICAPPS_STATUS];
    CicEv ev[CICAPPS_NEV];
    AppSettings set;                        /* settings page: declared + kept current by the app, choices from the shim */
} CicApp;

typedef struct {
    unsigned magic, version, size, max_apps;   /* whoever maps it first (shim or supervisor) initialises these */
    /* shim */
    volatile unsigned n_boot;               /* 1 once the shim's boot hook ran (it spawned the supervisor launcher) */
    volatile unsigned boot_pid;             /* pid of that launcher (/bin/ksh), 0 if the spawn failed */
    volatile unsigned active;               /* slot whose terminalUI page was opened last (CICAPPS_NONE: none yet) */
    /* supervisor */
    volatile unsigned sup_pid, sup_beat;    /* pid; ++ about 5 times a second */
    volatile unsigned apps_gen;             /* ++ after a scan changed any declaration (0 = no scan yet) */
    CicApp app[CICAPPS_MAX];
} CicAppsShm;

/* 1 if the mapping holds this layout (else the mapper re-initialises it: zeroes + header) */
#define CICAPPS_VALID(s) ((s)->magic == CICAPPS_MAGIC && (s)->version == CICAPPS_VERSION && (s)->size == sizeof(CicAppsShm) && \
                          (s)->max_apps == CICAPPS_MAX)
#endif
