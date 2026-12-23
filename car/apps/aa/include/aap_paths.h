/* car/apps/aa/include/aap_paths.h -- native AA path override: native AA lives in its platform app directory
 * /mnt/hbuser/cicapps/apps/aa (HDD; user decision 2026-12-19: not the repo's /mnt/hbdebug/aap, which CLAUDE.md §3 does not classify).  Put this directory BEFORE the upstream
 * src/common on the include path: it pulls in the unmodified upstream header and re-points AAP_DIR.  Every other AAP_*
 * path is defined as AAP_DIR "..." and expands at its point of use, so they all follow. */
#ifndef NAA_AAP_PATHS_OVERRIDE
#define NAA_AAP_PATHS_OVERRIDE
#include_next "aap_paths.h"
#undef AAP_DIR
#define AAP_DIR "/mnt/hbuser/cicapps/apps/aa"
/* nav-guidance.patch: the phone is asked for its navigation while the hud app is installed and On */
#undef AAP_HUD_ON
#undef AAP_HUD_OFF
#define AAP_HUD_ON  "/mnt/hbuser/cicapps/apps/hud/app.conf"
#define AAP_HUD_OFF "/mnt/hbuser/cicapps/apps/hud/DISABLE"
/* the screen modes of naa.conf, which later upstream versions no longer have: crop of the phone's picture, place on the 1280x480 display */
#ifndef AAP_GEOM_CENTRED
#define AAP_GEOM_CENTRED    {0, 0, 720, 360, 160, 0,  960, 480}
#define AAP_GEOM_LEFT       {0, 0, 720, 360,   0, 0,  960, 480}
#define AAP_GEOM_RIGHT      {0, 0, 720, 360, 320, 0,  960, 480}
#define AAP_GEOM_STRETCHED  {0, 0, 720, 360,   0, 0, 1280, 480}
#define AAP_GEOM_FULL       {0, 0, 720, 270,   0, 0, 1280, 480}
#define AAP_FULL_MARGINS    80, 210, 116
#endif
#endif
