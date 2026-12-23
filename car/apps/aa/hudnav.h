/* hudnav.h -- the phone's directions (/cicaa_nav, written by libcicaa) as a source of the head-up display (car/platform/hudfeed.h) */
#ifndef HUDNAV_H
#define HUDNAV_H
#include "hudfeed.h"
#include "aa_nav_shm.h"
/* now_ms: CLOCK_MONOTONIC, low 32 bits.  1: there is something to show, 0: *s is an empty, hidden picture.  Tested on the Mac: tests/test_hud.py */
int scene_nav(HudScene *s, const struct aa_nav_shm *g, unsigned now_ms);
/* called all the time: publishes about five times a second.  Does nothing before libcicaa has made /cicaa_nav, which it does only while the hud
 * app is installed and On */
void hudnav_tick(void);
#endif
