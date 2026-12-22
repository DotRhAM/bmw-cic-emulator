/* fake-root.c -- EMULATOR: the one thing CicHighEceUsaRoot does for video that others rely on.  Root does not run here.
 *
 * At boot Root registers the video displayable, cid 28, 1280x480, flag 1 = video (the car's sloginfo; makeVideoDisplayable 0x81b2230 in
 * CicHighEceUsaRoot), and keeps its layermanager connection.  Whoever shows video moves and shows that displayable.
 * vctl (next to this file) plays Root's part on /dev/videoctrl in the tests.  usage: fake-root */
#include <stdio.h>
#include <unistd.h>
extern int lmgrComponentConnect(void);
extern int lmgrRegisterDisplayable(int cid, int w, int h, int flags);
int main(void)
{
    int c = lmgrComponentConnect(), r = c ? -1 : lmgrRegisterDisplayable(28, 1280, 480, 1);
    printf("ROOT video displayable 28: connect %d register %d\n", c, r); fflush(stdout);
    if (c || r) return 1;
    for (;;) pause();
}
