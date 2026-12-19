/* qidle.c -- EMULATOR ONLY (LEDGER B33): let QEMU halt the vCPU while the guest is idle.
 * The car's procnto idle loop never executes `sleep` (it calls an empty function at 0x8805a780 each iteration), so under
 * QEMU an idle guest keeps one host core at 100 %.  This daemon installs an idle hook (InterruptHookIdle) whose handler
 * executes the SH-4 `sleep` instruction: the vCPU halts until the next interrupt (QEMU target/sh4 helper_sleep), then the
 * kernel's idle loop continues as before.  The car's kernel stays unmodified.  Start it once, in the background, early in
 * the guest script: `/usr/bin/qidle &`.  Needs I/O privilege (root).  A second instance exits at once (the name "qidle" is
 * already attached), so scripts started under another one (cic-doom.sh under cic.sh) can carry the same line: a stacked
 * hook would sleep again after the wake-up interrupt and delay the next ready thread. */
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include <sys/dispatch.h>

static void idle_sleep(_Uint64t *t, struct qtime_entry *q)
{
    __asm__ __volatile__("sleep");
}

int main(void)
{
    int id;
    if (!name_attach(NULL, "qidle", 0)) { printf("QIDLE already running\n"); return 0; }
    if (ThreadCtl(_NTO_TCTL_IO, 0) == -1) { perror("qidle: ThreadCtl"); return 1; }
    id = InterruptHookIdle(idle_sleep, 0);
    if (id == -1) { perror("qidle: InterruptHookIdle"); return 1; }
    printf("QIDLE hook id=%d\n", id);
    fflush(stdout);
    for (;;) pause();
    return 0;
}
