/* unit-trip -- EMULATOR ONLY guard tripwire, started in the background by /etc/cic.sh (CIC_UNIT=1) (docs/research/emulator/unit-notes/unit.md, "Tripwires").
 * READ-ONLY: statvfs() of /mnt/EFS_RO, ls -lR of /mnt/EFS_RO, reads of /dev/shmem/eeprom.log.  Opens no device, writes only stdout.
 *
 *   UNIT-TRIP EFSRO-BASE <ms>   + EFS_RO listing  + UNIT-TRIP LISTING-END   at start (EFS_RO is read-only then)
 *   UNIT-TRIP EFSRO-RW <ms>                                                 mount -uw seen (polled every 5 ms)
 *   UNIT-TRIP EFSRO-RO <ms>     + EFS_RO listing  + UNIT-TRIP LISTING-END   mount -ur seen
 *   UNIT-TRIP EEPROM-WRITE <line>                                            every "EEP write" line fake-eeprom logs
 * The whole EFS_RO tree is listed (~270 entries), so a write outside Plugins/ inside a window is attributed too.
 * The listing taken while EFS_RO is read-only is the "before" of the next window: nothing can change it while it is read-only.
 * The shell version polled once a second and missed the installer's ~240 ms G2 window (rehearsal R11).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/statvfs.h>

#define EFS "/mnt/EFS_RO"
#define PLUG "/mnt/EFS_RO/Hmi/data/ro/Plugins"
#define EEPLOG "/dev/shmem/eeprom.log"

static long ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000L; }

static int ro(void) { struct statvfs s; if (statvfs(EFS, &s) != 0) return -1; return (s.f_flag & ST_RDONLY) ? 1 : 0; }

/* each listing line goes out as ONE write(), prefixed "UT| ": the console is shared, and ls's own stdio chunks were seen split by
 * other processes' output (negtest N2: "19M4-LM-RC=0" inside an opt/bin line).  The host keeps only the text after "UT| ". */
static void listing(void) {
    char l[600]; FILE *p;
    fflush(stdout);
    if ((p = popen("/mnt/EFS_RO/bin/ls -lR " EFS " 2>&1", "r")) != NULL) {
        while (fgets(l + 4, sizeof l - 5, p)) {
            size_t n; memcpy(l, "UT| ", 4); n = strlen(l);
            if (l[n - 1] != '\n') { l[n++] = '\n'; l[n] = 0; }
            write(1, l, n);
        }
        pclose(p);
    }
    printf("UNIT-TRIP LISTING-END\n"); fflush(stdout);
}

static long eep_off = 0;
static void eeprom(void) {
    FILE *f = fopen(EEPLOG, "r"); char l[512];
    if (!f) return;
    if (fseek(f, eep_off, SEEK_SET) != 0) { fclose(f); return; }
    while (fgets(l, sizeof l, f)) {
        size_t n = strlen(l);
        if (n && l[n - 1] != '\n') break;          /* partial line: read it again next time */
        eep_off += n;
        if (strstr(l, "EEP write")) { printf("UNIT-TRIP EEPROM-WRITE %s", l); fflush(stdout); }
    }
    fclose(f);
}

int main(void) {
    int state = ro(), k = 0;
    printf("UNIT-TRIP EFSRO-BASE %ld ro=%d\n", ms(), state); listing();
    for (;;) {
        int now = ro();
        if (now >= 0 && now != state) {
            state = now;
            if (state == 0) { printf("UNIT-TRIP EFSRO-RW %ld\n", ms()); fflush(stdout); }
            else { printf("UNIT-TRIP EFSRO-RO %ld\n", ms()); listing(); }
        }
        if (++k >= 200) { k = 0; eeprom(); }      /* once a second */
        usleep(5000);
    }
}
