
        .macro LOADL reg, val
        mov.l   1f, \reg
        bra     2f
        nop
        .balign 4
1:      .long   \val
2:
        .endm
        .equ SCIF1, 0xFFEB0000
        .text
        .global _start
_start:
        LOADL   r0, 0x400000F0          /* MD=1, RB=0, BL=0, IMASK=15 */
        ldc     r0, sr
        LOADL   r15, 0xA8900000
        LOADL   r0, vbr_base
        ldc     r0, vbr
        LOADL   r13, SCIF1
        mov     #0x30, r4
        LOADL   r1, scif_init
        jsr     @r1
        nop

        LOADL r1, 0xa8a00000
        LOADL r2, 0xaaaa0001
        mov.l r2, @r1
        LOADL r1, 0xa8a00004
        LOADL r2, 0x00000000
        mov.l r2, @r1
        LOADL r1, 0xa8a01000
        LOADL r2, 0xbbbb0002
        mov.l r2, @r1
        LOADL r1, 0xa8a01004
        LOADL r2, 0x00000000
        mov.l r2, @r1
        LOADL r1, 0xa8a02000
        LOADL r2, 0xcccc0003
        mov.l r2, @r1
        LOADL r1, 0xa8a02004
        LOADL r2, 0x00000000
        mov.l r2, @r1
        LOADL r1, 0xa8a30000
        LOADL r2, 0x00005000
        mov.l r2, @r1
        LOADL r1, 0xa8a31000
        LOADL r2, 0x00005001
        mov.l r2, @r1
        LOADL r1, 0xa8a32000
        LOADL r2, 0x00005002
        mov.l r2, @r1
        LOADL r1, 0xa8a33000
        LOADL r2, 0x00005003
        mov.l r2, @r1
        LOADL r1, 0xa8a34000
        LOADL r2, 0x00005004
        mov.l r2, @r1
        LOADL r1, 0xa8a35000
        LOADL r2, 0x00005005
        mov.l r2, @r1
        LOADL r1, 0xa8a36000
        LOADL r2, 0x00005006
        mov.l r2, @r1
        LOADL r1, 0xa8a37000
        LOADL r2, 0x00005007
        mov.l r2, @r1
        LOADL r1, 0xa8a38000
        LOADL r2, 0x00005008
        mov.l r2, @r1
        LOADL r1, 0xa8a39000
        LOADL r2, 0x00005009
        mov.l r2, @r1
        LOADL r1, 0xa8a3a000
        LOADL r2, 0x0000500a
        mov.l r2, @r1
        LOADL r1, 0xa8a3b000
        LOADL r2, 0x0000500b
        mov.l r2, @r1
        LOADL r1, 0xa8a28000
        LOADL r2, 0x64640008
        mov.l r2, @r1
        LOADL r1, 0xa8a20000
        LOADL r2, 0x64640000
        mov.l r2, @r1
        LOADL r1, 0xa8a10000
        LOADL r2, 0x0000e011
        mov.w r2, @r1
        LOADL r1, 0xa8a10002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a10004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xa8a11000
        LOADL r2, 0x0000e022
        mov.w r2, @r1
        LOADL r1, 0xa8a11002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a11004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xa8a12000
        LOADL r2, 0x0000e030
        mov.w r2, @r1
        LOADL r1, 0xa8a12002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a12004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xa8a13000
        LOADL r2, 0x0000e031
        mov.w r2, @r1
        LOADL r1, 0xa8a13002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a13004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xa8a14000
        LOADL r2, 0x0000e032
        mov.w r2, @r1
        LOADL r1, 0xa8a14002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a14004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xa8a15000
        LOADL r2, 0x0000e033
        mov.w r2, @r1
        LOADL r1, 0xa8a15002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a15004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xa8a16000
        LOADL r2, 0x0000e034
        mov.w r2, @r1
        LOADL r1, 0xa8a16002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a16004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xa8a17000
        LOADL r2, 0x0000e035
        mov.w r2, @r1
        LOADL r1, 0xa8a17002
        LOADL r2, 0x0000000b
        mov.w r2, @r1
        LOADL r1, 0xa8a17004
        LOADL r2, 0x00000009
        mov.w r2, @r1
        LOADL r1, 0xff000010
        LOADL r2, 0x00000005
        mov.l r2, @r1
        LOADL r1, 0xff000010
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00400001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a00174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00000401
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00400002
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a01174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L1
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L1:
        mov r0, r10
        LOADL r4, s0
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L2
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L2:
        mov r0, r10
        LOADL r4, s1
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L3
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L3:
        mov r0, r10
        LOADL r4, s2
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L4
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L4:
        mov r0, r10
        LOADL r4, s3
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000003
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L5
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L5:
        mov r0, r10
        LOADL r4, s4
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00400004
        LOADL r4, 0x12345678
        LOADL r3, L6
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l r4, @r1
        nop
L6:
        mov r0, r10
        LOADL r4, s5
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xa8a01004
        LOADL r3, L7
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L7:
        mov r0, r10
        LOADL r4, s6
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xa8a00004
        LOADL r3, L8
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L8:
        mov r0, r10
        LOADL r4, s7
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0x00400004
        LOADL r3, L9
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L9:
        mov r0, r10
        LOADL r4, s8
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0xf6000080
        LOADL r2, 0x00400201
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L10
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L10:
        mov r0, r10
        LOADL r4, s9
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L11
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L11:
        mov r0, r10
        LOADL r4, s10
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0xff000010
        LOADL r2, 0x00000401
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00400002
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a02174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L12
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L12:
        mov r0, r10
        LOADL r4, s11
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00000801
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00500002
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a00174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00500004
        LOADL r4, 0x00000055
        LOADL r3, L13
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l r4, @r1
        nop
L13:
        mov r0, r10
        LOADL r4, s12
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0x00500004
        LOADL r3, L14
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L14:
        mov r0, r10
        LOADL r4, s13
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xf6000080
        LOADL r2, 0x00500102
        mov.l r2, @r1
        LOADL r1, 0x00500004
        LOADL r4, 0x00000066
        LOADL r3, L15
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l r4, @r1
        nop
L15:
        mov r0, r10
        LOADL r4, s14
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0x00500004
        LOADL r3, L16
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L16:
        mov r0, r10
        LOADL r4, s15
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00000c01
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00600002
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a201e4
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00600000
        LOADL r3, L17
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L17:
        mov r0, r10
        LOADL r4, s16
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0x00608000
        LOADL r3, L18
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L18:
        mov r0, r10
        LOADL r4, s17
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xf6000300
        LOADL r2, 0x00600002
        mov.l r2, @r1
        LOADL r1, 0x00608000
        LOADL r3, L19
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L19:
        mov r0, r10
        LOADL r4, s18
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0x00600000
        LOADL r3, L20
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L20:
        mov r0, r10
        LOADL r4, s19
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00001001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00700005
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a00176
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00700000
        LOADL r3, L21
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L21:
        mov r0, r10
        LOADL r4, s20
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000007
        mov.l r2, @r1
        LOADL r1, 0x00700000
        LOADL r3, L22
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L22:
        mov r0, r10
        LOADL r4, s21
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0xf6000080
        LOADL r2, 0x00700209
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00700000
        LOADL r3, L23
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L23:
        mov r0, r10
        LOADL r4, s22
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000007
        mov.l r2, @r1
        LOADL r1, 0x00700000
        LOADL r3, L24
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L24:
        mov r0, r10
        LOADL r4, s23
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00001401
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00800001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a10174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00001801
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00800002
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a11174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0x00800000
        LOADL r3, L25
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L25:
        mov r0, r10
        LOADL r4, s24
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00800000
        LOADL r3, L26
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L26:
        mov r0, r10
        LOADL r4, s25
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        LOADL r1, 0x00800000
        LOADL r3, L27
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L27:
        mov r0, r10
        LOADL r4, s26
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00800000
        LOADL r3, L28
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L28:
        mov r0, r10
        LOADL r4, s27
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00001c01
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00900001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a12174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00002001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00901001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a13174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00002401
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00902001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a14174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00002801
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00903001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a15174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00002c01
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00904001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a16174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00003001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00905001
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a17174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000001
        mov.l r2, @r1
        mov #0, r8
        LOADL r1, 0x00900000
        LOADL r3, L29
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L29:
        add r0, r8
        LOADL r1, 0x00901000
        LOADL r3, L30
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L30:
        add r0, r8
        LOADL r1, 0x00902000
        LOADL r3, L31
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L31:
        add r0, r8
        LOADL r1, 0x00903000
        LOADL r3, L32
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L32:
        add r0, r8
        LOADL r1, 0x00904000
        LOADL r3, L33
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L33:
        add r0, r8
        LOADL r1, 0x00905000
        LOADL r3, L34
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L34:
        add r0, r8
        LOADL r1, 0x00900000
        LOADL r3, L35
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L35:
        add r0, r8
        LOADL r1, 0x00901000
        LOADL r3, L36
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L36:
        add r0, r8
        LOADL r1, 0x00902000
        LOADL r3, L37
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L37:
        add r0, r8
        LOADL r1, 0x00903000
        LOADL r3, L38
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L38:
        add r0, r8
        LOADL r1, 0x00904000
        LOADL r3, L39
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L39:
        add r0, r8
        LOADL r1, 0x00905000
        LOADL r3, L40
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L40:
        add r0, r8
        LOADL r1, 0x00900000
        LOADL r3, L41
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L41:
        add r0, r8
        LOADL r1, 0x00901000
        LOADL r3, L42
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L42:
        add r0, r8
        LOADL r1, 0x00902000
        LOADL r3, L43
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L43:
        add r0, r8
        LOADL r1, 0x00903000
        LOADL r3, L44
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L44:
        add r0, r8
        LOADL r1, 0x00904000
        LOADL r3, L45
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L45:
        add r0, r8
        LOADL r1, 0x00905000
        LOADL r3, L46
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L46:
        add r0, r8
        mov r8, r0
        mov r0, r10
        LOADL r4, s28
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xf6000080
        LOADL r2, 0x00902201
        mov.l r2, @r1
        LOADL r1, 0x00902000
        LOADL r3, L47
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L47:
        mov r0, r10
        LOADL r4, s29
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0x00903000
        LOADL r3, L48
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        jsr @r1
        nop
L48:
        mov r0, r10
        LOADL r4, s30
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xFF00000C
        mov.l @r1, r0
        mov r0, r10
        LOADL r4, s31
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00005001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a0000a
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a30174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00005401
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a0000b
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a31174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00005801
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a0000c
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a32174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00005c01
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a0000d
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a33174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00006001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a0000e
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a34174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00006401
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a0000f
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a35174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00006801
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a00010
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a36174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00006c01
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a00011
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a37174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00007001
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a00012
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a38174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00007401
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a00013
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a39174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00007801
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a00014
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a3a174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00007c01
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x00a00015
        mov.l r2, @r1
        LOADL r1, 0xff000004
        LOADL r2, 0x08a3b174
        mov.l r2, @r1
        LOADL r1, 0xff000034
        LOADL r2, 0x00000000
        mov.l r2, @r1
        ldtlb
        nop
        mov #0, r9
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000a
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L49
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L49:
        LOADL r5, 0x00005000
        cmp/eq r0, r5
        bt L50
        add #1, r9
L50:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000b
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L51
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L51:
        LOADL r5, 0x00005001
        cmp/eq r0, r5
        bt L52
        add #1, r9
L52:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000c
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L53
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L53:
        LOADL r5, 0x00005002
        cmp/eq r0, r5
        bt L54
        add #1, r9
L54:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000d
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L55
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L55:
        LOADL r5, 0x00005003
        cmp/eq r0, r5
        bt L56
        add #1, r9
L56:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000e
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L57
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L57:
        LOADL r5, 0x00005004
        cmp/eq r0, r5
        bt L58
        add #1, r9
L58:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000f
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L59
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L59:
        LOADL r5, 0x00005005
        cmp/eq r0, r5
        bt L60
        add #1, r9
L60:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000010
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L61
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L61:
        LOADL r5, 0x00005006
        cmp/eq r0, r5
        bt L62
        add #1, r9
L62:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000011
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L63
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L63:
        LOADL r5, 0x00005007
        cmp/eq r0, r5
        bt L64
        add #1, r9
L64:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000012
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L65
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L65:
        LOADL r5, 0x00005008
        cmp/eq r0, r5
        bt L66
        add #1, r9
L66:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000013
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L67
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L67:
        LOADL r5, 0x00005009
        cmp/eq r0, r5
        bt L68
        add #1, r9
L68:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000014
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L69
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L69:
        LOADL r5, 0x0000500a
        cmp/eq r0, r5
        bt L70
        add #1, r9
L70:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000015
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L71
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L71:
        LOADL r5, 0x0000500b
        cmp/eq r0, r5
        bt L72
        add #1, r9
L72:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000a
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L73
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L73:
        LOADL r5, 0x00005000
        cmp/eq r0, r5
        bt L74
        add #1, r9
L74:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000b
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L75
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L75:
        LOADL r5, 0x00005001
        cmp/eq r0, r5
        bt L76
        add #1, r9
L76:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000c
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L77
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L77:
        LOADL r5, 0x00005002
        cmp/eq r0, r5
        bt L78
        add #1, r9
L78:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000d
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L79
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L79:
        LOADL r5, 0x00005003
        cmp/eq r0, r5
        bt L80
        add #1, r9
L80:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000e
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L81
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L81:
        LOADL r5, 0x00005004
        cmp/eq r0, r5
        bt L82
        add #1, r9
L82:
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000f
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L83
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L83:
        LOADL r5, 0x00005005
        cmp/eq r0, r5
        bt L84
        add #1, r9
L84:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000010
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L85
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L85:
        LOADL r5, 0x00005006
        cmp/eq r0, r5
        bt L86
        add #1, r9
L86:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000011
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L87
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L87:
        LOADL r5, 0x00005007
        cmp/eq r0, r5
        bt L88
        add #1, r9
L88:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000012
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L89
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L89:
        LOADL r5, 0x00005008
        cmp/eq r0, r5
        bt L90
        add #1, r9
L90:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000013
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L91
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L91:
        LOADL r5, 0x00005009
        cmp/eq r0, r5
        bt L92
        add #1, r9
L92:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000014
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L93
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L93:
        LOADL r5, 0x0000500a
        cmp/eq r0, r5
        bt L94
        add #1, r9
L94:
        LOADL r1, 0xff000000
        LOADL r2, 0x00000015
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L95
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L95:
        LOADL r5, 0x0000500b
        cmp/eq r0, r5
        bt L96
        add #1, r9
L96:
        mov r9, r0
        mov r0, r10
        LOADL r4, s32
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000015
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L97
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L97:
        mov r0, r10
        LOADL r4, s33
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000a
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L98
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L98:
        mov r0, r10
        LOADL r4, s34
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000010
        LOADL r2, 0x00000005
        mov.l r2, @r1
        LOADL r1, 0xff000000
        LOADL r2, 0x0000000a
        mov.l r2, @r1
        LOADL r1, 0x00a00000
        LOADL r3, L99
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L99:
        mov r0, r10
        LOADL r4, s35
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r1, 0xff000000
        LOADL r2, 0x00000002
        mov.l r2, @r1
        LOADL r1, 0x00400000
        LOADL r3, L100
        LOADL r2, 0xa8910000
        mov.l r3, @r2
        mov #0, r0
        mov.l @r1, r0
        nop
L100:
        mov r0, r10
        LOADL r4, s36
        LOADL r1, puts
        jsr @r1
        nop
        mov r10, r4
        LOADL r1, puthex32
        jsr @r1
        nop
        LOADL r4, s_crlf
        LOADL r1, puts
        jsr @r1
        nop
        LOADL r4, s_done
        LOADL r1, puts
        jsr @r1
        nop
9:      bra 9b
        nop

scif_init:
        mov     #0, r1
        mov     #0x08, r0
        mov.w   r1, @(r0,r13)
        mov     #0x00, r0
        mov.w   r1, @(r0,r13)
        mov     #26, r1
        mov     #0x04, r0
        mov.b   r1, @(r0,r13)
        mov     #6, r1
        mov     #0x18, r0
        mov.w   r1, @(r0,r13)
        mov     #0, r1
        mov.w   r1, @(r0,r13)
        mov     r4, r1
        mov     #0x08, r0
        mov.w   r1, @(r0,r13)
        rts
        nop
putc:
.Lp1:   mov     #0x10, r0
        mov.w   @(r0,r13), r1
        mov     #0x20, r2
        tst     r2, r1
        bt      .Lp1
        mov     #0x0c, r0
        mov.b   r4, @(r0,r13)
        LOADL   r1, 0xFF9F
        mov     #0x10, r0
        mov.w   r1, @(r0,r13)
.Lp2:   mov     #0x10, r0
        mov.w   @(r0,r13), r1
        mov     #0x40, r2
        tst     r2, r1
        bt      .Lp2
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
handler:
        LOADL   r1, 0xFF000024
        mov.l   @r1, r2
        LOADL   r1, 0xEEEE0000
        or      r2, r1
        ldc     r1, r0_bank
        LOADL   r1, 0xa8910000
        mov.l   @r1, r2
        ldc     r2, spc
        rte
        nop
        .balign 4096
vbr_base:
        .org vbr_base + 0x100
        bra handler
        nop
        .org vbr_base + 0x400
        bra handler
        nop
        .org vbr_base + 0x600
        bra handler
        nop
s_crlf: .asciz "\r\n"
s_done: .asciz "DONE\r\n"

s0: .asciz "T1 a1="
s1: .asciz "T1 a2="
s2: .asciz "T1 a1="
s3: .asciz "T1 a2="
s4: .asciz "T1 a3miss="
s5: .asciz "T2 wr="
s6: .asciz "T2 physB+4="
s7: .asciz "T2 physA+4="
s8: .asciz "T2 a1+4="
s9: .asciz "T3 a2="
s10: .asciz "T3 a1miss="
s11: .asciz "T4 a2C="
s12: .asciz "T5 wr1="
s13: .asciz "T5 rd1="
s14: .asciz "T5 wr2initial="
s15: .asciz "T5 rd2="
s16: .asciz "T6 lo="
s17: .asciz "T6 hi="
s18: .asciz "T6 himiss="
s19: .asciz "T6 lomiss="
s20: .asciz "T7 a2="
s21: .asciz "T7 a7="
s22: .asciz "T7 a2miss="
s23: .asciz "T7 a7miss="
s24: .asciz "T8 x1="
s25: .asciz "T8 x2="
s26: .asciz "T8 x1="
s27: .asciz "T8 x2="
s28: .asciz "T9 sum="
s29: .asciz "T9 x2miss="
s30: .asciz "T9 x3="
s31: .asciz "T9 tea="
s32: .asciz "T10 mismatches="
s33: .asciz "T10 a21="
s34: .asciz "T10 a10="
s35: .asciz "T11 a10miss="
s36: .asciz "T11 a2miss="
