/* appset.h -- GENERIC settings block of a native app: the app declares its settings, the HmiMain shim renders them on the app's
 * HMI page and hands the user's choice back.  RAM only (part of the app's shm object, e.g. NaaShm.set), fixed size, versioned.
 * Meant for the planned ONE platform shim + supervisor (REORG-PLAN.md): any app gets a settings page this way, the shim knows
 * no key.  Protocol: car/apps/naa/notes/native-aa-design.md section 3a "Settings on the HMI page".
 *
 *   app (naad)  : fills s[0..n-1].key/label/type/nval/vtext, then n, then version = APPSET_VERSION (last: the shim reads nothing
 *                 before it); keeps cur / live / now_mask current; handles a choice (want_seq != ack_seq): stores it in its own
 *                 config file, applies it, then ack_seq = want_seq.  The app alone touches files.
 *   shim        : renders s[i] as "label: vtext[value]" (+ a note when live != cur or the app is not running); on a press writes
 *                 want, then want_seq++.  It never waits for the app: the page shows the choice at once and the app's state at
 *                 the next page event.  Bounded reads only (every string is copied with its size limit).
 * One writer per word (no locks): declaration, cur, live, now_mask, ack_seq, gen, err = app; want, want_seq = shim. */
#ifndef APPSET_H
#define APPSET_H
#define APPSET_VERSION 1
#define APPSET_MAX     8          /* settings per app = setting buttons on the shim's page (NaaShim.xml slots) */
#define APPSET_NVAL    8          /* values per setting */
#define APPSET_KEY     16
#define APPSET_LABEL   24
#define APPSET_VTXT    16
enum { APPSET_CHOICE = 1, APPSET_BOOL = 2 };     /* BOOL: value 0 = off, 1 = on (rendered like a 2-value choice today) */
typedef struct {
    /* declared by the app */
    char key[APPSET_KEY];                       /* key in the app's config file (for logs; the shim does not interpret it) */
    char label[APPSET_LABEL];                   /* page text before the value */
    unsigned type, nval;                        /* APPSET_*, number of values (1..APPSET_NVAL) */
    char vtext[APPSET_NVAL][APPSET_VTXT];       /* display text of each value */
    /* app: state */
    volatile unsigned cur;                      /* value index stored in the config file */
    volatile unsigned live;                     /* value index in effect now; != cur: cur takes effect at the next session */
    volatile unsigned now_mask;                 /* bit v set: choosing value v now takes effect at once (else: next session) */
    volatile unsigned ack_seq;                  /* last want_seq the app has handled */
    /* shim: the user's choice */
    volatile unsigned want;                     /* value index chosen on the page */
    volatile unsigned want_seq;                 /* ++ after want is written */
} AppSet;
typedef struct {
    volatile unsigned version;                  /* APPSET_VERSION once declared; 0 = nothing declared (app never ran this boot) */
    volatile unsigned n;                        /* settings declared (<= APPSET_MAX) */
    volatile unsigned gen;                      /* ++ whenever the app changes a state word */
    volatile unsigned err;                      /* 0, or the errno of the last failed save (the value then stays as it was) */
    AppSet s[APPSET_MAX];
} AppSettings;
#endif
