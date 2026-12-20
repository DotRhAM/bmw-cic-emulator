/*
 * sh7785_board.h -- structures shared with libstartup.a (QNX 6.3.2 SH) and the
 * SH7785 board support in sh7785_board.c / callouts_sh7785.S.
 * Layouts are the ones proven in docs/research/emulator/m1-notes/sh-callouts.md.
 */
#ifndef SH7785_BOARD_H
#define SH7785_BOARD_H
#include <stdint.h>

struct callout_rtn {
    unsigned *rw_size;
    void    (*patcher)();
    unsigned  rtn_size;
    uint8_t   rtn_code[1];
};

struct callout_slot {               /* add_callout_array() element, 8 bytes */
    unsigned                  offset;
    const struct callout_rtn *callout;
};

struct debug_device {               /* 32 bytes */
    const char               *name;
    const char               *defaults[2];
    void                    (*init)(unsigned channel, const char *options,
                                    const char *defaults);
    void                    (*put)(int);
    const struct callout_rtn *callouts[3];   /* display_char, poll_key, break_detect */
};

/* callouts copied from the car (callouts_sh7785.S); each symbol is a callout_rtn */
extern struct callout_rtn sh7785_id_intc2, sh7785_eoi_intc2, sh7785_unmask_intc2, sh7785_mask_intc2;
extern struct callout_rtn sh7785_id_irl,   sh7785_eoi_irl,   sh7785_unmask_irl,   sh7785_mask_irl;
extern struct callout_rtn sh7785_id_nmi,   sh7785_eoi_nmi,   sh7785_unmask_nmi,   sh7785_mask_nmi;
extern struct callout_rtn sh7785_reboot;
extern struct callout_rtn sh7785_timer_load, sh7785_timer_reload, sh7785_timer_value;
extern struct callout_rtn sh7785_display_char, sh7785_poll_key, sh7785_break_detect;

/* Debug console: SCIF1 @ 0xFFEB0000, 57600 baud, Pclk 49.5 MHz, div 16 (the
 * car's IPL passes DBG_IF=scif.ffeb0000.57600.49500000.16).  Pass to
 * select_debug(sh7785_debug_devices, sh7785_debug_devices_size). */
extern const struct debug_device sh7785_debug_devices[1];
extern const unsigned            sh7785_debug_devices_size;   /* bytes */

/* Peripheral clock the car's IPL reports (Hz).  Default 49500000; the timer
 * runs at Pclk/4 (TMU0 TPSC=0).  Override before init_qtime_sh7785(). */
extern unsigned sh7785_pclk_hz;

/* Call order mirrors the car's main() (docs/research/emulator/m1-notes/sh7785-callouts.md section 5):
 *   sh7785_early_init();      before option parsing: reboot callout
 *   ... getopt loop (-N adds the hostname typed string) ...
 *   sh7785_add_ipl_typed_string();   typed string 0x202 "DBG_IF=...\nDIP=100\n"
 *   select_debug(sh7785_debug_devices, sh7785_debug_devices_size);
 *   ... init_raminfo ...
 *   init_intrinfo_sh7785();   INTC/INTC2 reset values + the 3 intrinfo entries
 *   init_qtime_sh7785();      TMU setup, qtime, timer callouts
 *   init_cpuinfo_sh7785();
 *   init_hwinfo_sh7785();
 *   add_typed_string(5, "HB SH7785");   (machine type, after the above)
 */
void sh7785_early_init(void);
void sh7785_add_ipl_typed_string(void);   /* after getopt (-N hostname), before the machine type */
void init_intrinfo_sh7785(void);
void init_qtime_sh7785(void);
void init_cpuinfo_sh7785(void);
void init_hwinfo_sh7785(void);

/* callout patcher used by the three SCIF debug callouts (SDK calling convention) */
void patch_debug_sh7785(unsigned a0, unsigned a1, unsigned a2, unsigned a3,
                        const unsigned *patch_data);
#endif
