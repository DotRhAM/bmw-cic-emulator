# generates tlbtest.S: bare-metal SH-4A TLB/ASID semantics test (privileged mode, MMU on, SV=0)
L=[]
def e(s): L.append(s)
VAR_RECOVER=0xA8910000
PAGES={'A':(0x08A00000,0xAAAA0001),'B':(0x08A01000,0xBBBB0002),'C':(0x08A02000,0xCCCC0003)}
e(r'''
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
''')
lab=[0]
def newlab():
    lab[0]+=1; return 'L%d'%lab[0]
def st32(addr,val):
    e('        LOADL r1, 0x%08x\n        LOADL r2, 0x%08x\n        mov.l r2, @r1'%(addr,val))
def st16(addr,val):
    e('        LOADL r1, 0x%08x\n        LOADL r2, 0x%08x\n        mov.w r2, @r1'%(addr,val))
def mmucr(v): st32(0xFF000010,v)
def asid(n): st32(0xFF000000,n)
def ldtlb(idx,vpn,asid_,phys,sz='4k',d=1,sh=0,pr=3,v=1):
    szb={'1k':0,'4k':0x10,'64k':0x80,'1m':0x90}[sz]
    ptel=(phys&0x1FFFFC00)|(0x100 if v else 0)|szb|(pr<<5)|(d<<2)|(sh<<1)
    mmucr((idx<<10)|1)
    st32(0xFF000000,(vpn&0xFFFFFC00)|asid_)
    st32(0xFF000004,ptel)
    st32(0xFF000034,0)
    e('        ldtlb\n        nop')
def utlb_addr_assoc(vpn,asid_,v,d):
    st32(0xF6000080,(vpn&0xFFFFFC00)|(d<<9)|(v<<8)|asid_)
def utlb_addr_idx(idx,vpn,asid_,v,d):
    st32(0xF6000000|(idx<<8),(vpn&0xFFFFFC00)|(d<<9)|(v<<8)|asid_)
def recover_to(l):
    e('        LOADL r3, %s\n        LOADL r2, 0x%08x\n        mov.l r3, @r2'%(l,VAR_RECOVER))
def rd(addr):
    l=newlab(); e('        LOADL r1, 0x%08x'%addr); recover_to(l)
    e('        mov #0, r0\n        mov.l @r1, r0\n        nop\n%s:'%l)
def wr(addr,val):
    l=newlab(); e('        LOADL r1, 0x%08x\n        LOADL r4, 0x%08x'%(addr,val)); recover_to(l)
    e('        mov #0, r0\n        mov.l r4, @r1\n        nop\n%s:'%l)
def call(addr):
    l=newlab(); e('        LOADL r1, 0x%08x'%addr); recover_to(l)
    e('        mov #0, r0\n        jsr @r1\n        nop\n%s:'%l)
strs=[]
def pr(name):
    # print "name=" + hex(r0) + CRLF
    s='s%d'%len(strs); strs.append((s,name+'='))
    e('        mov r0, r10\n        LOADL r4, %s\n        LOADL r1, puts\n        jsr @r1\n        nop\n        mov r10, r4\n        LOADL r1, puthex32\n        jsr @r1\n        nop\n        LOADL r4, s_crlf\n        LOADL r1, puts\n        jsr @r1\n        nop'%s)
def asid_rd(a,addr,name):
    asid(a); rd(addr); pr(name)   # PTEH store immediately followed by the U0 access (IRMCR.R2=0 rule)

# physical data
for k,(p,v) in PAGES.items(): st32(0xA0000000|p,v); st32(0xA0000000|p|4,0)
for k in range(12): st32(0xA0000000|(0x08A30000+k*0x1000),0x5000+k)
st32(0xA0000000|0x08A28000,0x64640008)            # second half of the 64K page at 0x08A20000
st32(0xA0000000|0x08A20000,0x64640000)
# code pages: mov #imm,r0 ; rts ; nop
def code(phys,imm):
    st16(0xA0000000|phys,0xE000|imm); st16(0xA0000000|phys+2,0x000B); st16(0xA0000000|phys+4,0x0009)
code(0x08A10000,0x11); code(0x08A11000,0x22)
for i in range(6): code(0x08A12000+i*0x1000,0x30+i)

mmucr(0x5)   # TI | AT, SV=0
# T1 ASID isolation + switching back and forth
ldtlb(0,0x00400000,1,0x08A00000)
ldtlb(1,0x00400000,2,0x08A01000)
for i in range(2):
    asid_rd(1,0x00400000,'T1 a1'); asid_rd(2,0x00400000,'T1 a2')
asid_rd(3,0x00400000,'T1 a3miss')
# T2 write under asid 2
asid(2); wr(0x00400004,0x12345678); pr('T2 wr')
rd(0xA8A01004); pr('T2 physB+4'); rd(0xA8A00004); pr('T2 physA+4')
asid(1); rd(0x00400004); pr('T2 a1+4')
# T3 associative invalidate of the asid-1 entry while asid 2 is current
asid(2); utlb_addr_assoc(0x00400000,1,0,1)
asid_rd(2,0x00400000,'T3 a2'); asid_rd(1,0x00400000,'T3 a1miss')
# T4 LDTLB replaces the asid-2 entry while asid 1 is current
asid(1); ldtlb(1,0x00400000,2,0x08A02000); asid(1)
asid_rd(2,0x00400000,'T4 a2C')
# T5 D bit cleared by associative write -> initial page write
ldtlb(2,0x00500000,2,0x08A00000)
asid(2); wr(0x00500004,0x55); pr('T5 wr1'); rd(0x00500004); pr('T5 rd1')
utlb_addr_assoc(0x00500000,2,1,0)
wr(0x00500004,0x66); pr('T5 wr2initial'); rd(0x00500004); pr('T5 rd2')
# T6 64K page: second 4K-half, then invalidate by non-associative address-array write
ldtlb(3,0x00600000,2,0x08A20000,sz='64k')
asid(2); rd(0x00600000); pr('T6 lo'); rd(0x00608000); pr('T6 hi')
utlb_addr_idx(3,0x00600000,2,0,0)
rd(0x00608000); pr('T6 himiss'); rd(0x00600000); pr('T6 lomiss')
# T7 shared page
ldtlb(4,0x00700000,5,0x08A00000,sh=1)
asid_rd(2,0x00700000,'T7 a2'); asid_rd(7,0x00700000,'T7 a7')
asid(2); utlb_addr_assoc(0x00700000,9,0,1)
asid_rd(2,0x00700000,'T7 a2miss'); asid_rd(7,0x00700000,'T7 a7miss')
# T8 instruction fetch per ASID
ldtlb(5,0x00800000,1,0x08A10000); ldtlb(6,0x00800000,2,0x08A11000)
for i in range(2):
    asid(1); call(0x00800000); pr('T8 x1'); asid(2); call(0x00800000); pr('T8 x2')
# T9 ITLB thrash (6 code pages > 4 ITLB entries), then invalidate one
for i in range(6): ldtlb(7+i,0x00900000+i*0x1000,1,0x08A12000+i*0x1000)
asid(1)
e('        mov #0, r8')
for rep in range(3):
    for i in range(6):
        call(0x00900000+i*0x1000); e('        add r0, r8')
e('        mov r8, r0'); pr('T9 sum')
utlb_addr_assoc(0x00902000,1,0,1)
call(0x00902000); pr('T9 x2miss'); call(0x00903000); pr('T9 x3')
e('        LOADL r1, 0xFF00000C\n        mov.l @r1, r0'); pr('T9 tea')
# T10 more ASIDs than softmmu slots
for k in range(12): ldtlb(20+k,0x00A00000,10+k,0x08A30000+k*0x1000)
e('        mov #0, r9')
for rep in range(2):
    for k in range(12):
        asid(10+k); rd(0x00A00000)
        l=newlab(); e('        LOADL r5, 0x%08x\n        cmp/eq r0, r5\n        bt %s\n        add #1, r9\n%s:'%(0x5000+k,l,l))
e('        mov r9, r0'); pr('T10 mismatches')
asid(21); rd(0x00A00000); pr('T10 a21'); asid(10); rd(0x00A00000); pr('T10 a10')
# T11 MMUCR.TI
mmucr(0x5); asid(10); rd(0x00A00000); pr('T11 a10miss')
asid(2); rd(0x00400000); pr('T11 a2miss')
e('        LOADL r4, s_done\n        LOADL r1, puts\n        jsr @r1\n        nop\n9:      bra 9b\n        nop')
e(r'''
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
        LOADL   r1, %s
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
''' % hex(VAR_RECOVER))
for s,t in strs: e('%s: .asciz "%s"'%(s,t))
open('tlbtest.S','w').write('\n'.join(L)+'\n')
