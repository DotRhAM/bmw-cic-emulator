/*
 * main_skeleton.c -- QNX 6.3.2 SH startup main() for QEMU "r2d" (SH7751R).
 *
 * Derived by static analysis of third_party/downloads/qnx632-sdk/.../shle/usr/lib/libstartup.a
 * (see emu/m1-notes/sh-callouts.md).  Self-contained on purpose: every struct
 * and prototype below was verified against the 6.3.2 objects (register use /
 * field offsets) rather than taken from the 6.5 header.  Items that could not
 * be verified are marked TODO.
 *
 * Status: UNTESTED on a running kernel.  Syntax-checked only (if at all).
 */
#include <stdint.h>
#include <stddef.h>

typedef uint32_t paddr32;          /* 6.3.2 SH: paddr is 32-bit (add_ram/as_add use r4,r5) */

/* ---- struct callout_rtn: {rw_size, patcher, rtn_size, code[]}  (proven: header
 *      words at +0/+4/+8, code at +12, e.g. callout_debug_scif.o 0x18..0x24) */
struct callout_rtn {
    unsigned *rw_size;
    void    (*patcher)();
    unsigned  rtn_size;
    uint8_t   rtn_code[1];
};

/* ---- struct debug_device: 32 bytes (proven: select_one stride 32, init @+12,
 *      put @+16, callouts @+20; set_debug reads defaults[ch] @+4+4*ch)        */
struct debug_device {
    const char                 *name;
    const char                 *defaults[2];
    void                      (*init)(unsigned channel, const char *options,
                                      const char *defaults);   /* proven order */
    void                      (*put)(int);
    const struct callout_rtn   *callouts[3];  /* display_char, poll_key, break_detect */
};

/* ---- struct startup_intrinfo: 52 bytes (proven: add_interrupt_array stride
 *      0x34; add_interrupt reads id.rtn @+24, eoi.rtn @+32, patch_data @+48) */
struct startup_intrgen {
    uint16_t            genflags;
    uint16_t            size;       /* filled in by add_interrupt from rtn->rtn_size */
    struct callout_rtn *rtn;
};
struct startup_intrinfo {
    uint32_t                vector_base;
    uint32_t                num_vectors;
    uint32_t                cascade_vector;
    uint32_t                cpu_intr_base;
    uint16_t                cpu_intr_stride;
    uint16_t                flags;
    struct startup_intrgen  id;
    struct startup_intrgen  eoi;
    struct callout_rtn     *mask;
    struct callout_rtn     *unmask;
    struct callout_rtn     *config;
    void                   *patch_data;
};

/* ---- the callouts that live in libstartup.a (all are symbols at the start of a
 *      callout_rtn header) */
extern struct callout_rtn interrupt_id_onchip, interrupt_eoi_onchip,
                          interrupt_mask_onchip, interrupt_unmask_onchip;
extern struct callout_rtn interrupt_id_ext, interrupt_eoi_ext,
                          interrupt_mask_ext, interrupt_unmask_ext;
extern struct callout_rtn display_char_scif, poll_key_scif, break_detect_scif;
extern struct callout_rtn reboot_sh;                         /* spins forever */
/* timer_load_sh / timer_value_sh / timer_reload_sh are registered by init_qtime itself */

/* ---- library entry points (arg counts verified from register use) */
extern void init_scif(unsigned channel, const char *options, const char *defaults);
extern void put_scif(int c);
extern void select_debug(const struct debug_device *dev, unsigned size_bytes);
extern void add_ram(paddr32 start, paddr32 size);            /* r4,r5 */
extern unsigned as_add(paddr32 start, paddr32 end, unsigned attr,
                       const char *name, unsigned owner);    /* 5 args */
extern void init_mmu(void);
extern void init_qtime(void);
extern void init_cacheattr(void);                            /* 6.3.2: empty stub */
extern void init_cpuinfo(void);
extern void init_system_private(void);                       /* does its own getopt "AF:M:r:j:" */
extern void print_syspage(void);
extern void add_interrupt_array(const struct startup_intrinfo *, unsigned size_bytes);
extern unsigned add_typed_string(int type, const char *s);
extern void hwi_default(void);                               /* TODO untested */
extern void handle_common_option(int opt);                   /* D I K N P R f i v */
extern int  getopt(int, char *const *, const char *);
extern int  optind;
extern char *optarg;

extern int           debug_flag;
extern unsigned long cpu_freq, cycles_freq, timer_freq;       /* COMMON in _main.o */

#define _CS_MACHINE 5                                         /* confname.h */

/* ------------------------------------------------------------------ */
static const struct debug_device debug_devices[] = {
    {
        "scif",
        /* "<addr>^<shift>.<baud>.<clock>.<div>": all four fields must be present,
         * parse_line leaves clock/div uninitialised otherwise (proven). */
        { "0xffe80000^0.115200.60000000.16", 0 },
        init_scif,
        put_scif,
        { &display_char_scif, &poll_key_scif, &break_detect_scif }
    },
};

/* On-chip: vector = (INTEVT-0x400)>>5, class base 0x2000 (SH_INTR_CLASS_ONCHIP),
 * 61 vectors (SH_INTR_CLASS_ONCHIP_TOTAL).  External IRL: class base 0,
 * 15 vectors, vector = (INTEVT-0x200)>>5.  NMI entry omitted (TODO). */
static const struct startup_intrinfo intrs[] = {
    {   /* IRL0..IRLE; INTEVT 0x200..0x3c0 */
        0x0000, 15, 0x7fffffffu /* _NTO_INTR_SPARE (sys/neutrino.h) */,
        0, 0, 0,
        { 0, 0, &interrupt_id_ext },
        { 0, 0, &interrupt_eoi_ext },
        &interrupt_mask_ext, &interrupt_unmask_ext, 0, 0
    },
    {   /* TMU/RTC/SCI/WDT/REF/UDI/GPIO/DMAC/SCIF/PCI/TMU3-4; INTEVT 0x400..0xb80 */
        0x2000, 61, 0x7fffffffu /* _NTO_INTR_SPARE */,
        0, 0, 0,
        { 0, 0, &interrupt_id_onchip },    /* genflags 0: inferred, code only uses r9 */
        { 0, 0, &interrupt_eoi_onchip },
        &interrupt_mask_onchip, &interrupt_unmask_onchip, 0, 0
    },
};

/* ---- board-supplied hooks the library expects but does not define ---- */

/* ram.o: add_ram() calls as_default() (== as_add(0,~0,0,"memory",0xffff), proven)
 * then init_asinfo(that offset) the first time it is used. */
void init_asinfo(unsigned mem)
{
    (void)mem;
    /* TODO: optionally add "io"/"sysram" children.  "memory" root already exists
     *       and add_ram() adds "ram" under it via as_add_containing(...,"memory"). */
}

static void init_raminfo(void)
{
    add_ram(0x0C000000u, 64u * 1024u * 1024u);   /* QEMU r2d: 64 MB at 0x0c000000 */
}

static void init_intrinfo(void)
{
    add_interrupt_array(intrs, sizeof intrs);    /* size in BYTES, stride 52 */
}

static void init_hwinfo_board(void)
{
    /* Library init_hwinfo() only reserves a 40-byte hwinfo section and kprintf's
     * "Replace init_hwinfo() with a board specific version".  hwi_default() is
     * the library helper; TODO confirm it works without extra setup. */
    hwi_default();
}

/* ------------------------------------------------------------------ */
int main(int argc, char **argv, char **envv)
{
    int opt;
    (void)envv;

    /* Common options handled by handle_common_option (verified letters):
     *   -D <dbgstr>  -K <dbgstr2>  -N <hostname>  -v  -f cpu[,cycles[,timer]]
     *   -P <maxcpus> -R <reserved size>  -I/-i (ifs2)
     * TODO: exact COMMON_OPTIONS_STRING from 6.3.2 unknown; this is the union
     * of the cases found in the switch table. */
    while ((opt = getopt(argc, argv, "D:K:N:vf:P:R:I:i:")) != -1)
        handle_common_option(opt);

    /* Tell the clock code what the QEMU model implements: FRQCR reads 0, so
     * init_qtime computes TMU clock = cpu_freq/8; QEMU TMU runs at 60MHz/4 = 15MHz
     * => cpu_freq = 120 MHz.  If left 0, init_qtime defaults to 200 MHz (=> 25 MHz
     * timer, wrong for QEMU). */
    if (cpu_freq == 0)
        cpu_freq = 120000000UL;

    select_debug(debug_devices, sizeof debug_devices);   /* size in BYTES */

    init_raminfo();
    init_mmu();            /* no-op unless PVR>>24 == 0x10 (SH-4A) */
    init_intrinfo();
    init_qtime();          /* MUST precede init_cpuinfo (sets timer_start/diff, cpu_freq) */
    init_cacheattr();      /* empty in 6.3.2 */
    init_cpuinfo();
    init_hwinfo_board();

    add_typed_string(_CS_MACHINE, "qemu-r2d");

    init_system_private(); /* loads bootstrap ELFs from the IFS; needs add_ram() done */

    if (debug_flag)
        print_syspage();

    return 0;              /* _main() then runs write_syspage_memory() + startnext() */
}
