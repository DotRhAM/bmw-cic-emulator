/* vctl.c -- EMULATOR test tool: plays CicHighEceUsaRoot's part (the HMI's own video connections) against /dev/videoctrl, with
 * the car's devctls (car/apps/aa/notes/route-module.md section 1).  `vctl VP field value [field value ...]` then DEVCTL_UPDATE, as Root's
 * setFeatureAtVP calls followed by doUpdate.  fields: std src sat con bri hue cap mode vp=x,y,w,h dim=w,h.
 * `vctl show x,y,w,h`: the video displayable placed there and shown under the HMI's, as Root and HmiMain do for the rear-view camera.
 * `vctl ovl`: print the SM501 host overlay's QO_CTRL / QO_STAT and its placement QO_DST / QO_DSIZE (emulator state for tests;
 * read only).  Not on the car. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#include <devctl.h>
#include <sys/mman.h>
extern int lmgrComponentConnect(void);
extern int lmgrShowDisplayables(int *, int, int);
extern int lmgrResizeDisplayable(int cid, int w, int h);
extern int lmgrSetDestinationViewport(int cid, int x, int y, int w, int h, int display);
int main(int argc, char **argv)
{
    static const struct { const char *n; unsigned dcmd; } T[] = { { "std", 0x80080500 }, { "src", 0x80080501 }, { "sat", 0x80080502 },
        { "con", 0x80080503 }, { "bri", 0x80080504 }, { "hue", 0x80080505 }, { "cap", 0x8008050b }, { "mode", 0x8008050c } };
    int fd, vp, i, j, rc = 0; int32_t d[5];
    if (argc == 2 && !strcmp(argv[1], "ovl")) {
        volatile uint32_t *q = mmap_device_memory(0, 0x1000, PROT_READ | PROT_NOCACHE, 0, 0x13ef0000ul);
        if (q == MAP_FAILED || q[0] != 0x514c4159u) { printf("OVL none\n"); return 1; }
        printf("OVL ctrl=0x%x stat=0x%x dst=%u,%u size=%u,%u\n", (unsigned)q[0x40 / 4], (unsigned)q[0x58 / 4], (unsigned)(q[0x4c / 4] & 0xffff),
               (unsigned)(q[0x4c / 4] >> 16), (unsigned)(q[0x50 / 4] & 0xffff), (unsigned)(q[0x50 / 4] >> 16)); return 0;
    }
    if (argc == 3 && !strcmp(argv[1], "show") && sscanf(argv[2], "%d,%d,%d,%d", &d[0], &d[1], &d[2], &d[3]) == 4) {
        int c[2] = { 256, 28 };
        if (lmgrComponentConnect()) { printf("VCTLSHOW no layermanager\n"); return 1; }
        i = lmgrResizeDisplayable(28, d[2], d[3]); j = lmgrSetDestinationViewport(28, d[0], d[1], d[2], d[3], 0);
        rc = lmgrShowDisplayables(c, 2, 0); printf("VCTLSHOW rc=%d %d %d\n", i, j, rc); return i || j || rc;
    }
    if (argc < 4 || (fd = open("/dev/videoctrl", O_RDWR)) < 0) { fprintf(stderr, "usage: vctl VP field value ...\n"); return 2; }
    vp = atoi(argv[1]);
    for (i = 2; i + 1 < argc; i += 2) {
        int e; d[0] = vp;
        if (!strcmp(argv[i], "vp")) { sscanf(argv[i + 1], "%d,%d,%d,%d", &d[1], &d[2], &d[3], &d[4]); e = devctl(fd, 0x80140509, d, 20, 0); }
        else if (!strcmp(argv[i], "dim")) { sscanf(argv[i + 1], "%d,%d", &d[1], &d[2]); e = devctl(fd, 0x800c050a, d, 12, 0); }
        else { for (j = 0; j < 8 && strcmp(T[j].n, argv[i]); j++) ; if (j == 8) { fprintf(stderr, "field?\n"); return 2; }
               d[1] = atoi(argv[i + 1]); e = devctl(fd, T[j].dcmd, d, 8, 0); }
        if (e) { printf("VCTLSET %s rc=%d\n", argv[i], e); rc = 1; }
    }
    d[0] = 0; i = devctl(fd, 0x80040507, d, 4, 0);
    printf("VCTLSET done update rc=%d\n", i); close(fd); return rc | (i != 0);
}
