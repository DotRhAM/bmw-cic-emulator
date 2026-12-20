/* hello.c -- M2 smoke test: our own SH4 binary, built with the SDK toolchain, runs under QEMU. */
#include <stdio.h>
#include <unistd.h>
#include <string.h>
int main(int argc, char **argv)
{
    int i;
    printf("HELLO-M2: our own SH4 binary runs. pid=%ld argc=%d", (long)getpid(), argc);
    for (i = 1; i < argc; i++) printf(" argv[%d]=%s", i, argv[i]);
    printf("\n");
    fflush(stdout);
    return 0;
}
