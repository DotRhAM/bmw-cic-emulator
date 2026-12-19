/* thrstat: per-thread ip/sp + stack scan of another process (emulator debugging aid).
 * usage: thrstat <pid> [lo hi [depth_bytes]]   prints words in [lo,hi) found on each thread's stack.
 * Read-only: opens /proc/<pid>/as O_RDONLY, devctl TIDSTATUS, lseek+read. EPHEMERAL. */
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <sys/types.h>
#include <sys/procfs.h>
#include <devctl.h>
int main(int argc, char **argv) {
    unsigned lo = 0x08040000, hi = 0x09190000, depth = 0x1000;
    if (argc < 2) return 2;
    if (argc > 3) { lo = strtoul(argv[2], 0, 0); hi = strtoul(argv[3], 0, 0); }
    if (argc > 4) depth = strtoul(argv[4], 0, 0);
    char path[64]; snprintf(path, sizeof path, "/proc/%s/as", argv[1]);
    int fd = open(path, O_RDONLY);
    if (fd < 0) { perror(path); return 1; }
    for (unsigned tid = 1; tid < 200;) {
        procfs_status st; memset(&st, 0, sizeof st); st.tid = tid;
        if (devctl(fd, DCMD_PROC_TIDSTATUS, &st, sizeof st, 0) != 0) break;
        printf("THR tid=%d state=%d ip=%08x sp=%08x stk=%08x/%u flags=%x\n", (int)st.tid, (int)st.state, (unsigned)st.ip, (unsigned)st.sp,
               (unsigned)st.stkbase, (unsigned)st.stksize, (unsigned)st.flags);
        unsigned sp = (unsigned)st.sp, n = 0;
        unsigned char buf[0x1000];
        if (sp) {
            if (lseek(fd, sp, SEEK_SET) == (off_t)sp) {
                int r = read(fd, buf, depth > sizeof buf ? sizeof buf : depth);
                if (r < 0) printf("  stack read failed\n");
                for (int i = 0; i + 4 <= r; i += 4) {
                    unsigned w = *(unsigned *)(buf + i);
                    if (w >= lo && w < hi && !(w & 1)) { if (n++ < 40) printf("  [sp+%03x] %08x\n", i, w); }
                }
            } else printf("  lseek failed\n");
        }
        tid = st.tid + 1;
    }
    printf("THRSTAT-END\n");
    return 0;
}
