/* dg_nosys.c -- local system() so the port cannot spawn a shell on the unit.
 *
 * doomgeneric's i_system.c (non-Windows, non-Mac, non-DJGPP builds) tries to
 * raise a desktop error box through `system("/usr/bin/zenity ...")` from
 * I_Error(). The CIC has no zenity and no business spawning processes from a
 * game, so this definition takes precedence over the libc import, makes
 * ZenityAvailable() false, and keeps `system` out of the import table
 * (build.sh fails the build if it reappears).
 *
 * Returns -1, which the caller reads as "no error box available".
 */
#include <stddef.h>

int system(const char *command);
int system(const char *command)
{
    (void)command;
    return -1;
}
