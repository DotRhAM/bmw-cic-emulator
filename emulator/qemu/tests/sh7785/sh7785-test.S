/*
 * Bare-metal SH-4A test for the QEMU SH7785 personality (-M r2d -cpu sh7785).
 * Linked at P2 0xA8800000 (phys 0x08800000).  Little endian, GNU as syntax.
 *
 *  a) SCIF1 TX      -> -serial #1
 *  b) SCIF0 TX      -> -serial #0
 *  c) TMU0 underflow interrupt through INTC2 (mask regs + INT2PRI0), prints
 *     INTEVT seen by the handler; also checks it stays quiet while masked
 *  d) SCIF1 RXI: waits for a byte on -serial #1, prints INTEVT and the byte
 *  e) IRL: not exercised here
 */
        .macro LOADL reg, val
        mov.l   1f, \reg
        bra     2f
        nop
        .balign 4
1:      .long   \val
2:
        .endm

/*
 * Assembled with --defsym SH7750=1 this becomes a regression check for the
 * unchanged SH7750-family model (-cpu sh7750r / sh7751r): SCIF at 0xFFE80000,
 * IPRA-based TMU0 interrupt, INTEVT 0x400.
 */
        .ifdef  SH7750
        .equ    SCIF0,  0xFFE80000
        .equ    SCIF1,  0xFFE80000
        .equ    TMU0_EVT, 0x400
        .else
        .equ    SCIF0,  0xFFEA0000
        .equ    SCIF1,  0xFFEB0000
        .equ    TMU0_EVT, 0x580
        .endif
        .equ    VAR_CNT, 0xA8910000     /* interrupt counter            */
        .equ    VAR_EVT, 0xA8910004     /* last INTEVT seen in handler  */
        .equ    VAR_RXC, 0xA8910008     /* last received char           */
        .equ    VAR_RXN, 0xA891000C     /* number of RX interrupts      */

        .text
        .global _start
_start:
        LOADL   r15, 0xA8900000
        LOADL   r0, 0xA8802000          /* vector area, handler at +0x600 */
        ldc     r0, vbr

        /* clear variables */
        LOADL   r1, VAR_CNT
        mov     #0, r0
        mov.l   r0, @r1
        mov.l   r0, @(4,r1)
        mov.l   r0, @(8,r1)
        mov.l   r0, @(12,r1)

        /* ---- (a) SCIF1 ---- */
        LOADL   r13, SCIF1
        mov     #0x30, r4
        bsr     scif_init
        nop
        LOADL   r4, s_a
        bsr     puts
        nop

        .ifdef  SH7750
        bra     .Lreg7750
        nop
        .endif

        /* ---- (b) SCIF0 ---- */
        LOADL   r13, SCIF0
        mov     #0x30, r4
        bsr     scif_init
        nop
        LOADL   r4, s_b
        bsr     puts
        nop

        /* ---- (e) on-chip window: FRQCR keeps its value, WDT/BSC log -d unimp ---- */
        LOADL   r13, SCIF1
        LOADL   r1, 0xFFC80000          /* CPG FRQCR */
        LOADL   r0, 0x12345678
        mov.l   r0, @r1
        mov.l   @r1, r4
        LOADL   r1, 0xFFCC0004          /* WDT WTCSR (unmodelled) */
        mov.l   @r1, r0
        mov.l   r0, @r1
        LOADL   r1, 0xFE800000          /* DDR controller (unmodelled) */
        mov.l   @r1, r0
        mov     r4, r14
        LOADL   r4, s_e
        bsr     puts
        nop
        mov     r14, r4
        bsr     puthex32
        nop
        LOADL   r4, s_crlf
        bsr     puts
        nop

        /* ---- (c) TMU0 / INTC2 ---- all output below goes to SCIF1 */
        LOADL   r4, s_c
        bsr     puts
        nop

        /* TMU0: TCOR=TCNT=0x3000 (~1 ms at Pclk/4), UNIE, Pclk/4 */
        LOADL   r1, 0xFFD80008          /* TCOR0 */
        LOADL   r0, 0x3000
        mov.l   r0, @r1
        LOADL   r1, 0xFFD8000C          /* TCNT0 */
        mov.l   r0, @r1
        LOADL   r1, 0xFFD80010          /* TCR0 */
        mov     #0x20, r0
        mov.w   r0, @r1
        LOADL   r1, 0xFFD80004          /* TSTR */
        mov     #1, r0
        mov.b   r0, @r1

        /* enable interrupts: SR = MD, RB=0, BL=0, IMASK=0 */
        LOADL   r0, 0x40000000
        ldc     r0, sr

        /* c0: reset state, INT2MSKR all masked + INT2PRI0=0: must stay quiet */
        bsr     spin
        nop
        LOADL   r4, s_c0
        bsr     report
        nop

        /* c1: unmask all INT2 groups (INT2MSKCR), priority still 0 */
        LOADL   r1, 0xFFD4003C
        mov     #-1, r0
        mov.l   r0, @r1
        bsr     spin
        nop
        LOADL   r4, s_c1
        bsr     report
        nop

        /* c2: INT2PRI0 TMU0 field = 0xA: interrupts must arrive */
        LOADL   r1, 0xFFD40000
        LOADL   r0, 0x0A000000
        mov.l   r0, @r1
        LOADL   r14, 5
.Lc2:   bsr     wait_change
        nop
        LOADL   r4, s_c2
        bsr     report
        nop
        LOADL   r1, VAR_CNT
        mov.l   @r1, r0
        cmp/ge  r14, r0
        bf      .Lc2

        /* stop TMU0 and its priority */
        LOADL   r1, 0xFFD40000
        mov     #0, r0
        mov.l   r0, @r1
        LOADL   r1, 0xFFD80004
        mov.b   r0, @r1

        /* c3: mask TMU012 again through INT2MSKR bit0, restart timer,
         * priority back on: must stay quiet
         */
        LOADL   r1, VAR_CNT
        mov     #0, r0
        mov.l   r0, @r1
        LOADL   r1, 0xFFD40038          /* INT2MSKR */
        mov     #1, r0
        mov.l   r0, @r1
        LOADL   r1, 0xFFD40000
        LOADL   r0, 0x0A000000
        mov.l   r0, @r1
        LOADL   r1, 0xFFD80004
        mov     #1, r0
        mov.b   r0, @r1
        bsr     spin
        nop
        LOADL   r4, s_c3
        bsr     report
        nop
        LOADL   r1, 0xFFD80004          /* stop timer */
        mov     #0, r0
        mov.b   r0, @r1
        LOADL   r1, 0xFFD80010          /* TCR0 = 0 */
        mov     #0, r0
        mov.w   r0, @r1

        /* ---- (d) SCIF1 RXI ---- */
        LOADL   r1, 0xFFD4003C          /* INT2MSKCR: unmask all */
        mov     #-1, r0
        mov.l   r0, @r1
        LOADL   r1, 0xFFD40008          /* INT2PRI2: SCIF1 = 0xA */
        LOADL   r0, 0x000A0000
        mov.l   r0, @r1
        mov     #0x70, r0               /* SCSCR1: TIE=0 RIE TE RE */
        mov     #0x08, r2
        mov     r0, r1
        mov     r2, r0
        mov.w   r1, @(r0,r13)
        LOADL   r4, s_d
        bsr     puts
        nop
.Ld1:   LOADL   r1, VAR_RXN
        mov.l   @r1, r0
        tst     r0, r0
        bt      .Ld1
        LOADL   r4, s_d1
        bsr     puts
        nop
        LOADL   r1, VAR_EVT
        mov.l   @r1, r4
        bsr     puthex32
        nop
        LOADL   r4, s_d2
        bsr     puts
        nop
        LOADL   r1, VAR_RXC
        mov.l   @r1, r4
        bsr     puthex32
        nop
        LOADL   r4, s_done
        bsr     puts
        nop
.Lend:  bra     .Lend
        nop

        .ifdef  SH7750
.Lreg7750:
        LOADL   r1, 0xFFD80008          /* TCOR0 */
        LOADL   r0, 0x3000
        mov.l   r0, @r1
        LOADL   r1, 0xFFD8000C          /* TCNT0 */
        mov.l   r0, @r1
        LOADL   r1, 0xFFD80010          /* TCR0: UNIE, Pclk/4 */
        mov     #0x20, r0
        mov.w   r0, @r1
        LOADL   r1, 0xFFD80004          /* TSTR */
        mov     #1, r0
        mov.b   r0, @r1
        LOADL   r1, 0xFFD00004          /* IPRA: TMU0 priority 0xA */
        LOADL   r0, 0xA000
        mov.w   r0, @r1
        LOADL   r0, 0x40000000
        ldc     r0, sr
        LOADL   r14, 5
.Lr1:   bsr     wait_change
        nop
        LOADL   r4, s_r
        bsr     report
        nop
        LOADL   r1, VAR_CNT
        mov.l   @r1, r0
        cmp/ge  r14, r0
        bf      .Lr1
        LOADL   r4, s_done
        bsr     puts
        nop
        bra     .Lend
        nop
        .endif

/* wait ~a few ms of guest execution */
spin:
        LOADL   r1, 0x300000
.Lsp:   dt      r1
        bf      .Lsp
        rts
        nop

/* wait until VAR_CNT changes */
wait_change:
        LOADL   r1, VAR_CNT
        mov.l   @r1, r2
.Lwc:   mov.l   @r1, r0
        cmp/eq  r2, r0
        bt      .Lwc
        rts
        nop

/* print "<r4 string> cnt=<VAR_CNT> evt=<VAR_EVT>\r\n" */
report:
        sts.l   pr, @-r15
        bsr     puts
        nop
        LOADL   r1, VAR_CNT
        mov.l   @r1, r4
        bsr     puthex32
        nop
        LOADL   r4, s_evt
        bsr     puts
        nop
        LOADL   r1, VAR_EVT
        mov.l   @r1, r4
        bsr     puthex32
        nop
        LOADL   r4, s_crlf
        bsr     puts
        nop
        lds.l   @r15+, pr
        rts
        nop

/* SCIF init: r13 = base, r4 = SCSCR value (clobbers r0-r2) */
scif_init:
        mov     #0, r1
        mov     #0x08, r0
        mov.w   r1, @(r0,r13)           /* SCSCR = 0 */
        mov     #0x00, r0
        mov.w   r1, @(r0,r13)           /* SCSMR = 0 */
        mov     #26, r1
        mov     #0x04, r0
        mov.b   r1, @(r0,r13)           /* SCBRR */
        mov     #6, r1
        mov     #0x18, r0
        mov.w   r1, @(r0,r13)           /* SCFCR: reset FIFOs */
        mov     #0, r1
        mov.w   r1, @(r0,r13)           /* SCFCR = 0 */
        mov     r4, r1
        mov     #0x08, r0
        mov.w   r1, @(r0,r13)           /* SCSCR */
        rts
        nop

/* putc: r4 = char, r13 = port base */
putc:
.Lp1:   mov     #0x10, r0
        mov.w   @(r0,r13), r1
        mov     #0x20, r2
        tst     r2, r1
        bt      .Lp1                    /* wait TDFE */
        mov     #0x0c, r0
        mov.b   r4, @(r0,r13)           /* SCFTDR */
        LOADL   r1, 0xFF9F
        mov     #0x10, r0
        mov.w   r1, @(r0,r13)           /* clear TDFE, TEND */
.Lp2:   mov     #0x10, r0
        mov.w   @(r0,r13), r1
        mov     #0x40, r2
        tst     r2, r1
        bt      .Lp2                    /* wait TEND */
        rts
        nop

puts:
        sts.l   pr, @-r15
.Lps:   mov.b   @r4+, r0
        tst     r0, r0
        bt      .Lpe
        mov.l   r4, @-r15
        extu.b  r0, r4
        bsr     putc
        nop
        mov.l   @r15+, r4
        bra     .Lps
        nop
.Lpe:   lds.l   @r15+, pr
        rts
        nop

/* puthex32: r4 = value (uses r11, r12) */
puthex32:
        sts.l   pr, @-r15
        mov.l   r11, @-r15
        mov.l   r12, @-r15
        mov     r4, r11
        mov     #8, r12
.Lh1:   mov     r11, r4
        shlr16  r4
        shlr8   r4
        shlr2   r4
        shlr2   r4
        mov     #0x0f, r0
        and     r0, r4
        add     #0x30, r4
        mov     #0x39, r0
        cmp/gt  r0, r4
        bf      .Lh2
        add     #7, r4
.Lh2:   bsr     putc
        nop
        shll2   r11
        shll2   r11
        dt      r12
        bf      .Lh1
        mov.l   @r15+, r12
        mov.l   @r15+, r11
        lds.l   @r15+, pr
        rts
        nop

        .balign 4
s_a:    .asciz  "A: hello from SCIF1\r\n"
s_b:    .asciz  "B: hello from SCIF0\r\n"
s_e:    .asciz  "E: FRQCR readback="
s_c:    .asciz  "C: TMU0 via INTC2\r\n"
s_c0:   .asciz  "c0 (INT2MSKR masked, pri=0)   cnt="
s_c1:   .asciz  "c1 (unmasked, INT2PRI0=0)     cnt="
s_c2:   .asciz  "c2 (INT2PRI0 TMU0=0xA)        cnt="
s_c3:   .asciz  "c3 (INT2MSKR bit0 set, pri=A) cnt="
s_r:    .asciz  "sh7750-family TMU0 via IPRA cnt="
s_evt:  .asciz  " INTEVT="
s_crlf: .asciz  "\r\n"
s_d:    .asciz  "D: RXI1 ready\r\n"
s_d1:   .asciz  "d RXI1 INTEVT="
s_d2:   .asciz  " char="
s_done: .asciz  "\r\nDONE\r\n"

/* ---------------- vector area ---------------- */
        .org    0x2000
vbr_base:
        .org    0x2600
irq_handler:                            /* runs on register bank 1 */
        LOADL   r0, 0xFF000028          /* INTEVT */
        mov.l   @r0, r1
        LOADL   r2, VAR_EVT
        mov.l   r1, @r2
        LOADL   r2, VAR_CNT
        mov.l   @r2, r3
        add     #1, r3
        mov.l   r3, @r2
        LOADL   r4, TMU0_EVT
        cmp/eq  r4, r1
        bf      .Lh_rx
        LOADL   r5, 0xFFD80010          /* TCR0: clear UNF, keep UNIE */
        mov     #0x20, r6
        mov.w   r6, @r5
        bra     .Lh_done
        nop
.Lh_rx: LOADL   r4, 0x7C0               /* SCIF1 RXI (inferred order) */
        cmp/eq  r4, r1
        bf      .Lh_done
        LOADL   r5, 0xFFEB0014          /* SCFRDR1 */
        mov.b   @r5, r6
        extu.b  r6, r6
        LOADL   r2, VAR_RXC
        mov.l   r6, @r2
        LOADL   r2, VAR_RXN
        mov.l   @r2, r3
        add     #1, r3
        mov.l   r3, @r2
        LOADL   r5, 0xFFEB0010          /* SCFSR1: clear RDF, DR */
        mov.w   @r5, r6
        LOADL   r7, 0xFFFC
        mov.w   r7, @r5
.Lh_done:
        rte
        nop
