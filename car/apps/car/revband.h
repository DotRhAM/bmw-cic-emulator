/* revband.h -- the engine speed for the head-up display as a bent band that fills, like the M cars draw it.  Tested on the Mac: tests/test_car.py */
#ifndef REVBAND_H
#define REVBAND_H
#include "hudfeed.h"
/* the drawing only, at most 16 shapes: the edge, the zones before and after MAX, marks every 2000, the gear (0 N, 1 to 9, 10 R, else none), the band up
 * to RPM.  From MAX on all red */
void revband(HudScene *s, double rpm, double max, double top, int gear);
#endif
