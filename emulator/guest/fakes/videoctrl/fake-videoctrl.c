/* fake-videoctrl.c -- EMULATOR stand-in for the car's /usr/bin/dev-videoctrl (car/apps/naa/notes/route-module.md section 2).
 *
 * The car's dev-videoctrl (carve archive/analysis/inputown/dev-videoctrl.elf, sha256 9a881b93..., PLABEL PL_qnx_dev-videoctrl_09494A)
 * is the resource manager /dev/videoctrl through which CicHighEceUsaRoot's CVideoControlInterface drives the video processors:
 * VP0 = ADV7180 (camera/AUX analogue inputs, I2C), VP1 = Carmine video capture (VCAP; input 0 = VP0, input 1 = DSP642).
 * This fake serves THE SAME devctl interface with the same semantics (all proven from the car's binary, addresses there):
 *   class 5, data = { s32 vp; s32 value } unless noted; nbytes must match exactly, vp < numberVPs, else EINVAL (0x8042642: r11=22)
 *     0x80080500 standard      -> state +0,  dirty 0x001     0x80080501 source     -> +8,  dirty 0x002 (src < numberInputs)
 *     0x80080502 saturation    -> +16, dirty 0x008 (-128..127)  0x80080503 contrast -> +24, dirty 0x020 (-128..127)
 *     0x80080504 brightness    -> +12, dirty 0x004 (-128..127)  0x80080505 hue      -> +20, dirty 0x010 (-128..127)
 *     0xc0080506 status (get)  0x80040507 UPDATE (u32, Root sends 0): apply every dirty field of every VP, then dirty = 0
 *     0xc0040508 no-op         0x80140509 viewport {vp,x,y,w,h} -> +28..+40, dirty 0x040
 *     0x800c050a input dim {vp,w,h} -> +44/+48, dirty 0x080     0x8008050b capture on/off (0..0x80) -> +52, dirty 0x100
 *     0x8008050c deinterlace mode (0 BOB, 1 WEAVE, 2 ODD ONLY) -> +4, dirty 0x200
 *   per-VP state: 60 bytes = 15 x s32 {standard, mode, source, brightness, saturation, hue, contrast, vx, vy, vw, vh, iw, ih,
 *   capture, dirty}; car: data 0x804a0e4 + 60 x vp, initial {8,0,0,0,0,0,0, 0,0,720,576, 720,576, 0, 0} for both VPs.
 *   UPDATE applies, for the VCAP VP, in this order (0x8042f60..0x80430b8): brightness, contrast, saturation, source, standard,
 *   viewport, input dimension, capture on/off (gf_vcap_enable / gf_vcap_disable), deinterlace (gf_vcap_set_flags: mode 0 ->
 *   flags 2 BOB, 1 -> 1 WEAVE, 2 -> 4 ODD ONLY), gf_vcap_update.  Log lines as the car's ("VP%d: mode changed to WEAVE").
 * What "apply" does here: the car's VCAP feeds the Carmine video layer; the emulator's equivalent is the SM501 host overlay
 * (QEMU 0025/0026/0032).  For VP1: capture on with source 1 (DSP642) -> QO_SRC/QO_SSIZE = capture input viewport, QO_CTRL
 * bits 3..1 = the gf_vcap flags (bit 0, the DSP output, is left to the DSP's feeder: naad); capture off or another source ->
 * QO_CTRL = 0 (no DSP picture on the layer; the emulator has no camera input).  Nothing else is touched.
 * The state array is the global `vc_state` and the devctl handler is `vc_devctl`: naaroute's emulator signature entry hashes
 * that function and reads that array through /proc/PID/as, exactly as it does with the car's binary (build.sh generates it).
 * EMULATOR ONLY.  usage: dev-videoctrl [-v]   (installed under the car's name so the route module finds it the same way) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <errno.h>
#include <devctl.h>
#include <sys/mman.h>
#include <sys/iofunc.h>
#include <sys/dispatch.h>

enum { V_STD, V_MODE, V_SRC, V_BRI, V_SAT, V_HUE, V_CON, V_VX, V_VY, V_VW, V_VH, V_IW, V_IH, V_CAP, V_DIRTY, V_N };
int32_t vc_state[2][V_N] = { { 8, 0, 0, 0, 0, 0, 0, 0, 0, 720, 576, 720, 576, 0, 0 }, { 8, 0, 0, 0, 0, 0, 0, 0, 0, 720, 576, 720, 576, 0, 0 } };
static const int NINPUTS[2] = { 5, 2 };       /* videoctrl-L6.cfg: VP0 7180 numberInputs=5, VP1 VCAP numberInputs=2 */
#define QL_PHYS 0x13ef0000ul
enum { QO_CTRL = 0x40, QO_SRC = 0x44, QO_SSIZE = 0x48 };
static volatile unsigned char *ql;
static resmgr_connect_funcs_t cf; static resmgr_io_funcs_t iof; static iofunc_attr_t attr;

static void say(const char *f, int vp, int v) { printf("VCTL "); printf(f, vp, v); printf("\n"); fflush(stdout); }
static void apply_vcap(int vp)
{
    int32_t *s = vc_state[vp]; int d = s[V_DIRTY]; static const char *mn[3] = { "BOB", "WEAVE", "ODD ONLY" };
    static const int fl[3] = { 2, 1, 4 };
    if (d & 0x004) say("VP%d: brightness changed to %d", vp, s[V_BRI]);
    if (d & 0x020) say("VP%d: contrast changed to %d", vp, s[V_CON]);
    if (d & 0x008) say("VP%d: saturation changed to %d", vp, s[V_SAT]);
    if (d & 0x002) say("VP%d: source changed to %d", vp, s[V_SRC]);
    if (d & 0x040) { say("VP%d: input viewport changed to     x1: %d", vp, s[V_VX]); say("VP%d: input viewport changed to     y1: %d", vp, s[V_VY]);
                     say("VP%d: input viewport changed to  width: %d", vp, s[V_VW]); say("VP%d: input viewport changed to height: %d", vp, s[V_VH]); }
    if (d & 0x080) say("VP%d: input dimension changed to %d", vp, s[V_IW]);
    if (d & 0x100) say(s[V_CAP] ? "VP%d: vcap enabled%.0d" : "VP%d: vcap disabled%.0d", vp, 0);
    if (d & 0x200) printf("VCTL VP%d: mode changed to %s\n", vp, mn[s[V_MODE] % 3]);
    fflush(stdout);
    if (!ql) return;
    if (s[V_CAP] && s[V_SRC] == 1) {             /* DSP642 captured: the overlay shows the DSP picture with this capture setup */
        *(volatile uint32_t *)(ql + QO_SRC) = (uint16_t)s[V_VX] | (uint32_t)(uint16_t)s[V_VY] << 16;
        *(volatile uint32_t *)(ql + QO_SSIZE) = (uint16_t)s[V_VW] | (uint32_t)(uint16_t)s[V_VH] << 16;
        *(volatile uint32_t *)(ql + QO_CTRL) = (*(volatile uint32_t *)(ql + QO_CTRL) & 1) | fl[s[V_MODE] % 3] << 1;
    } else *(volatile uint32_t *)(ql + QO_CTRL) = 0;
}
int vc_devctl(resmgr_context_t *ctp, io_devctl_t *msg, RESMGR_OCB_T *ocb)
{
    int rc = iofunc_devctl_default(ctp, msg, ocb), n, vp, i; int32_t *a;
    if (rc != (int)_RESMGR_DEFAULT) return rc;
    n = msg->i.nbytes; a = _DEVCTL_DATA(msg->i);
    switch ((unsigned)msg->i.dcmd) {
    case 0x80040507:                              /* UPDATE: apply dirty fields of every VP */
        if (n != 4) return EINVAL;
        for (vp = 0; vp < 2; vp++) { if (vc_state[vp][V_DIRTY] && vp == 1) apply_vcap(vp); vc_state[vp][V_DIRTY] = 0; }
        break;
    case 0xc0040508: if (n != 4) return EINVAL; break;
    case 0xc0080506:                              /* status: the car reads the decoder chip; VCAP: 0 */
        if (n != 8 || (unsigned)a[0] >= 2) return EINVAL;
        a[1] = 0; msg->o.ret_val = 0; return _RESMGR_PTR(ctp, &msg->o, sizeof msg->o + 8);
    case 0x80140509:
        if (n != 20 || (unsigned)a[0] >= 2) return EINVAL;
        for (i = 0; i < 4; i++) vc_state[a[0]][V_VX + i] = a[1 + i];
        vc_state[a[0]][V_DIRTY] |= 0x040; break;
    case 0x800c050a:
        if (n != 12 || (unsigned)a[0] >= 2) return EINVAL;
        vc_state[a[0]][V_IW] = a[1]; vc_state[a[0]][V_IH] = a[2]; vc_state[a[0]][V_DIRTY] |= 0x080; break;
    default: {
        static const struct { unsigned dcmd; int field, lo, hi, bit; } T[] = {
            { 0x80080500, V_STD, 0, 0x7fffffff, 0x001 }, { 0x80080501, V_SRC, 0, -1, 0x002 }, { 0x80080502, V_SAT, -128, 127, 0x008 },
            { 0x80080503, V_CON, -128, 127, 0x020 }, { 0x80080504, V_BRI, -128, 127, 0x004 }, { 0x80080505, V_HUE, -128, 127, 0x010 },
            { 0x8008050b, V_CAP, 0, 0x80, 0x100 }, { 0x8008050c, V_MODE, 0, 2, 0x200 } };
        for (i = 0; i < (int)(sizeof T / sizeof T[0]); i++) if (T[i].dcmd == (unsigned)msg->i.dcmd) break;
        if (i == (int)(sizeof T / sizeof T[0])) return EINVAL;
        if (n != 8 || (unsigned)a[0] >= 2) return EINVAL;
        if (a[1] < T[i].lo || a[1] > (T[i].hi < 0 ? NINPUTS[a[0]] - 1 : T[i].hi)) return EINVAL;
        vc_state[a[0]][T[i].field] = a[1]; vc_state[a[0]][V_DIRTY] |= T[i].bit;
    } }
    msg->o.ret_val = 0;
    return _RESMGR_PTR(ctp, &msg->o, sizeof msg->o);
}
int main(int argc, char **argv)
{
    dispatch_t *dpp; resmgr_attr_t ra; dispatch_context_t *ctp; void *m;
    (void)argc; (void)argv;
    setvbuf(stdout, 0, _IOLBF, 0);
    m = mmap_device_memory(0, 0x1000, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, QL_PHYS);
    if (m != MAP_FAILED && *(volatile uint32_t *)m == 0x514c4159u) ql = m; else printf("VCTL no SM501 host overlay window\n");
    dpp = dispatch_create(); if (!dpp) { perror("dispatch_create"); return 1; }
    memset(&ra, 0, sizeof ra); ra.nparts_max = 1; ra.msg_max_size = 2048;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &cf, _RESMGR_IO_NFUNCS, &iof); iof.devctl = vc_devctl;
    iofunc_attr_init(&attr, S_IFCHR | 0666, 0, 0);
    if (resmgr_attach(dpp, &ra, "/dev/videoctrl", _FTYPE_ANY, 0, &cf, &iof, &attr) == -1) { perror("resmgr_attach"); return 1; }
    printf("VCTL up pid=%d vc_state=%p vc_devctl=%p\n", getpid(), (void *)vc_state, (void *)vc_devctl);
    ctp = dispatch_context_alloc(dpp);
    for (;;) { if (!(ctp = dispatch_block(ctp))) { perror("dispatch_block"); return 1; } dispatch_handler(ctp); }
}
