/* car/apps/naa/include/aap_paths.h -- native AA path override: native AA lives in its platform app directory
 * /mnt/hbuser/cicapps/apps/naa (HDD; user decision 2026-12-19: not the repo's /mnt/hbdebug/aap, which CLAUDE.md §3 does not classify).  Put this directory BEFORE the upstream
 * src/common on the include path: it pulls in the unmodified upstream header and re-points AAP_DIR.  Every other AAP_*
 * path is defined as AAP_DIR "..." and expands at its point of use, so they all follow. */
#ifndef NAA_AAP_PATHS_OVERRIDE
#define NAA_AAP_PATHS_OVERRIDE
#include_next "aap_paths.h"
#undef AAP_DIR
#define AAP_DIR "/mnt/hbuser/cicapps/apps/naa"
#endif
