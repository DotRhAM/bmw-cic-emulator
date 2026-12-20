/*
 * main.c -- QNX 6.3.2 startup for the patched QEMU "r2d" board with the
 * SH7785 personality (-cpu sh7785, emulator/qemu/patches/0007): INTC2, TMU INTEVT 0x580,
 * SCIF1 @0xFFEB0000, Pclk 49.5 MHz.
 *
 * Board support (callouts byte-copied from the car's startup-sh7785, C init
 * re-implemented): sh7785_board.c / callouts_sh7785.S, see
 * docs/research/emulator/m1-notes/sh7785-callouts.md.  Call order mirrors the car's main().
 * Library struct/prototype facts: docs/research/emulator/m1-notes/sh-callouts.md, kernel-boot.md.
 */
#include <stdint.h>
#include <stddef.h>
#include "sh7785_board.h"

typedef uint32_t paddr32;          /* 6.3.2 SH: paddr is 32-bit (add_ram/as_add use r4,r5) */

extern void select_debug(const struct debug_device *dev, unsigned size_bytes);
extern void add_ram(paddr32 start, paddr32 size);
extern void init_system_private(void);   /* loads bootstrap ELFs from the IFS */
extern void print_syspage(void);
extern unsigned add_typed_string(int type, const char *s);
extern void handle_common_option(int opt);
extern int  getopt(int, char *const *, const char *);
extern int  debug_flag;

#define _CS_MACHINE 5                    /* confname.h */

/* ram.o calls this the first time add_ram() runs; the "memory" root already
 * exists (as_default) and add_ram() adds "ram" under it. */
void init_asinfo(unsigned mem)
{
    (void)mem;
}

/* Overrides libstartup's rtc_time.o (pulled in by alloc_qtime), which polls the
 * SH4 on-chip RTC; QEMU models none, so that poll never ends.  Fixed
 * time-of-day 2026-12-17 00:00:00 UTC.  TODO: pass host time in. */
unsigned long rtc_time(void)
{
    return 1797465600UL;
}

static void init_raminfo(void)
{
    /* Two banks, emulator/qemu/patches/0003 + 0018: 128 MiB at 0x08000000 (areas 2+3)
     * and 128 MiB at 0x14000000 (areas 5+6).  The car has 44 MiB at
     * 0x08000000 plus 128+256 MiB at 0x40000000/0x50000000 (32-bit PMB mode,
     * not emulated). */
    add_ram(0x08000000u, 128u * 1024u * 1024u);
    add_ram(0x14000000u, 128u * 1024u * 1024u);
}

int main(int argc, char **argv, char **envv)
{
    int opt;
    (void)envv;

    sh7785_early_init();                 /* reboot callout, as the car does first */

    /* Common options (letters verified in handle_common_option's switch):
     * -D -K -N <hostname> -v -f cpu[,cycles[,timer]] -P -R -I -i */
    while ((opt = getopt(argc, argv, "D:K:N:vf:P:R:I:i:")) != -1)
        handle_common_option(opt);

    sh7785_add_ipl_typed_string();       /* 0x202 "DBG_IF=scif.ffeb0000...", like the IPL */
    select_debug(sh7785_debug_devices, sh7785_debug_devices_size);

    init_raminfo();
    /* init_mmu() deliberately NOT called: with the SH7785 PVR it programs the
     * PMB, which QEMU does not model.  29-bit P1/P2 give the identity map. */
    init_intrinfo_sh7785();              /* INTC2 + IRL + NMI, cpu_intr_base 0x600, eoi genflags 0x1000 */
    init_qtime_sh7785();                 /* TMU0 @ Pclk/4, intr 0x200C */
    init_cpuinfo_sh7785();               /* "SH7785 (SH4A)", 594 MHz, caches */
    init_hwinfo_sh7785();

    add_typed_string(_CS_MACHINE, "HB SH7785");

    init_system_private();

    if (debug_flag)
        print_syspage();

    return 0;                            /* _main(): write_syspage_memory() + startnext() */
}
