from d2 import *
def h16(v): return struct.unpack_from('<h',d,off(v))[0]
def u16(v): return struct.unpack_from('<H',d,off(v))[0]
def execname(fn,val):
    """tiny SH4 interpreter for the name switch"""
    r=[0]*16; r[4]=val&0xffffffff; pc=fn; T=0; M=0xffffffff; steps=0
    sg=lambda x: x-(1<<32) if x>>31 else x
    s8=lambda x:x-256 if x&128 else x
    def ex(pc):
        nonlocal T
        w=u16(pc);n=w>>8&15;m=w>>4&15;o=w>>12
        if o==14:r[n]=s8(w&255)&M
        elif o==7:r[n]=(r[n]+s8(w&255))&M
        elif w&0xF00F==0x300C:r[n]=(r[n]+r[m])&M
        elif w&0xF00F==0x6003:r[n]=r[m]
        elif w&0xF00F==0x3007:T=sg(r[n])>sg(r[m])
        elif w&0xF00F==0x3006:T=r[n]>r[m]
        elif w&0xF00F==0x3000:T=r[n]==r[m]
        elif w&0xFF00==0x8800:T=r[0]==(s8(w&255)&M)
        elif w&0xF00F==0x2008:T=(r[n]&r[m])==0
        elif w&0xF0FF==0x4015:T=sg(r[n])>0
        elif w&0xFF00==0xC700:r[0]=((pc+4)&~3)+(w&255)*4
        elif o==13:r[n]=w32(((pc+4)&~3)+(w&255)*4)
        elif o==9:r[n]=h16(pc+4+(w&255)*2)&M
        elif w&0xF00F==0x000D:r[n]=h16((r[0]+r[m])&M)&M
        elif w&0xF00F==0x000C:
            b=d[off((r[0]+r[m])&M)]; r[n]=s8(b)&M
        elif w&0xF0FF==0x4000: r[n]=(r[n]<<1)&M
        elif w&0xF00F==0x600C: r[n]=r[m]&255
        elif w&0xF00F==0x600D: r[n]=r[m]&0xffff
    while steps<200:
        steps+=1; w=u16(pc); o=w>>12
        if w==0x000B: ex(pc+2); return cs(r[0])
        if o==10:
            x=w&0xfff;x-=0x1000 if x&0x800 else 0; ex(pc+2); pc=pc+4+x*2; continue
        if w&0xF0FF==0x0023: t=(pc+4+r[w>>8&15])&M; ex(pc+2); pc=t; continue
        hi=w>>8
        if hi in(0x89,0x8B,0x8D,0x8F):
            tk=(T if hi in(0x89,0x8D) else not T); t=pc+4+s8(w&255)*2
            if hi in(0x8D,0x8F): ex(pc+2); pc=t if tk else pc+4
            else: pc=t if tk else pc+2
            continue
        ex(pc); pc+=2
    return '?'
def table():
    out=[]
    for i in range(177):
        a=0x9945e80+32*i; o=off(a); c,=struct.unpack_from('<H',d,o); s,k,t=struct.unpack_from('<iii',d,o+4); b=d[o+16:o+32]
        out.append((c,(execname(0x93f0fa8,s)or str(s)).replace('eSRC_',''),(execname(0x93f14b4,k)or str(k)).replace('eSNK_',''),t,b[0],b[1],b[2],b[3],b[4],b[5]))
    return out
if __name__=='__main__':
    for x in table(): print('%03X %-28s %-16s %2d src %02X.%02X #%02X  sink %02X.%02X #%02X'%x)
