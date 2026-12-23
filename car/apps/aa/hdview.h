/* hdview.h -- the HD picture: c64avc on the video DSP writes RGBA5551 pictures straight into graphics memory, naad copies each finished one
 * into its own 16-bit window (car/apps/doom/qnx_backend.c: behind the rear-view camera check of every app).  No video capture, no route.
 * All calls from one thread. */
#ifndef NAA_HDVIEW_H
#define NAA_HDVIEW_H
int hd_surfaces(void);          /* the three picture buffers, made once; their addresses for cicaalive_hd in AAP_L1_SHM.  0 = ok */
typedef struct { int x, w, hmi; } hd_place;     /* the window: left edge, width (the picture's left W columns, 1:1), 1 = the HMI stays visible beside it */
int hd_pump(int on, const hd_place *p);         /* on: AA has the focus.  Opens / closes the window, shows a new picture.  1 = one was shown, 0 = none, -1 = no window */
extern unsigned hd_shown, hd_late;     /* pictures shown; pictures that came while the one before was being shown */
#endif
