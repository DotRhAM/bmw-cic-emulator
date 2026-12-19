/* ch4rd.c -- tiny debug reader for fake-ch4: ch4rd <b|n|s> <reads> [dev]. Prints each read's size and first bytes. */
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#include <sys/select.h>
#include <devctl.h>
int main(int argc, char **argv)
{
    int mode = argc > 1 ? argv[1][0] : 'b', want = argc > 2 ? atoi(argv[2]) : 3, got = 0, spins = 0;
    const char *dev = argc > 3 ? argv[3] : "/dev/ipc/ioc/ch4";
    unsigned char b[4096];
    int fd = -1;
    if (mode == 'd') {   /* devctl exerciser: the codes our readers use + one unlisted */
        unsigned char v = 0; unsigned n4 = 0; int fd2 = open(dev, O_RDONLY), r;
        r = devctl(fd2, 0x80010507, &v, 1, NULL); printf("CH4RD devctl set-blocking(0) -> %d\n", r);
        v = 1; r = devctl(fd2, 0x80010507, &v, 1, NULL); printf("CH4RD devctl set-blocking(1) -> %d\n", r);
        r = devctl(fd2, 0x40010501, &v, 1, NULL); printf("CH4RD devctl get-prio -> %d val=%d\n", r, v);
        v = 7; r = devctl(fd2, 0x80010502, &v, 1, NULL); printf("CH4RD devctl set-prio(7) -> %d\n", r);
        r = devctl(fd2, 0x40010501, &v, 1, NULL); printf("CH4RD devctl get-prio -> %d val=%d\n", r, v);
        r = devctl(fd2, 0x40040505, &n4, 4, NULL); printf("CH4RD devctl 0x505 -> %d val=%u\n", r, n4);
        r = devctl(fd2, 0x40040506, &n4, 4, NULL); printf("CH4RD devctl 0x506 -> %d val=0x%x\n", r, n4);
        r = devctl(fd2, 0x40010503, &v, 1, NULL); printf("CH4RD devctl unlisted 0x40010503 -> %d\n", r);
        return 0;
    }
    fd = open(dev, O_RDONLY | (mode != 'b' ? O_NONBLOCK : 0));
    if (fd < 0) { printf("CH4RD open failed %d\n", errno); return 1; }
    while (got < want && spins < 2000) {
        int n;
        if (mode == 's') {
            fd_set rf; struct timeval tv = { 5, 0 };
            FD_ZERO(&rf); FD_SET(fd, &rf);
            n = select(fd + 1, &rf, NULL, NULL, &tv);
            printf("CH4RD select -> %d errno=%d\n", n, n < 0 ? errno : 0);
            if (n <= 0) { spins += 100; continue; }
        }
        n = (int)read(fd, b, sizeof b);
        if (n < 0) { if (errno == EAGAIN) { spins++; usleep(10000); continue; } printf("CH4RD read errno=%d\n", errno); return 1; }
        printf("CH4RD read %d bytes: %02x %02x %02x %02x\n", n, b[0], b[1], b[2], b[3]);
        got++;
    }
    printf("CH4RD done reads=%d spins=%d\n", got, spins);
    return 0;
}
