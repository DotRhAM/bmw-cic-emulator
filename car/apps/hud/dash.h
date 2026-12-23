/* dash.h -- the app's screen: what is fed to the head-up display, as the status app draws its own (car/apps/doom lmgr.c, qnx_backend.c) */
#ifndef HUD_DASH_H
#define HUD_DASH_H
#include "cicapps.h"
#include "hudshm.h"
int dash_open(CicApp *a);                         /* 0: ours */
void dash_close(CicApp *a);
void dash_keep(void);                             /* twice a second: the HMI takes the screen on hard keys */
typedef struct { char text[32]; int dim; } DashRow;
/* title: whether it is on the head-up display; row sel framed, filled while it is being moved */
void dash_draw(CicApp *a, const HudScene *s, const char *title, const DashRow *r, int n, int sel, int held, const char *foot, int warn);
void dash_ascii(char *to, int size, const unsigned short *from);
#endif
