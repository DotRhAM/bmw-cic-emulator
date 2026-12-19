/* aadl.c -- emulator diagnostic: dlopen(path, RTLD_NOW) and report dlerror() + whether cicaa_start resolves.
 * Calls nothing in the library. */
#include <dlfcn.h>
#include <stdio.h>
int main(int argc, char **argv)
{
    const char *p = argc > 1 ? argv[1] : "/mnt/hbdebug/aap/libcicaa.so";
    void *h = dlopen(p, RTLD_NOW);
    if (!h) { printf("AADL dlopen %s FAILED: %s\n", p, dlerror()); return 1; }
    printf("AADL dlopen %s OK, cicaa_start=%p\n", p, dlsym(h, "cicaa_start"));
    return 0;
}
