import struct,sys,subprocess,re,json,bisect,collections
import elf,dis
S=dis.SLOT2SYM
m16=elf.mem16;m32=elf.mem32
def s8(x): return x-256 if x&0x80 else x
def s16(x): return x-65536 if x&0x8000 else x
M=0xffffffff
def run(start,maxn=6000,regs=None):
    """linear walk to the first rts; yields ('call',addr,target,regs) and ('sym',addr,name,...)"""
    r={i:None for i in range(16)}; r[4]=('T',0)
    if regs: r.update(regs)
    ev=[];pc=start;end=None;pend=None
    for _ in range(maxn):
        w=m16(pc)
        if w is None: break
        n=(w>>8)&15;m=(w>>4)&15;op=w>>12;call=None
        if op==0xE: r[n]=s8(w&255)
        elif op==9: r[n]=s16(m16(pc+4+(w&255)*2) or 0)
        elif op==0xD: r[n]=m32(((pc+4)&~3)+(w&255)*4)
        elif (w&0xFF00)==0xC700: r[0]=((pc+4)&~3)+(w&255)*4
        elif op==7:
            a=r[n];i=s8(w&255)
            r[n]=(a[0],a[1]+i) if isinstance(a,tuple) and a[0]=='T' else (a+i if isinstance(a,int) else a)
        elif (w&0xF00F)==0x300C:
            a,b=r[n],r[m]
            if isinstance(a,int) and isinstance(b,int): r[n]=(a+b)&M
            elif isinstance(a,tuple) and a[0]=='T' and isinstance(b,int): r[n]=('T',a[1]+b)
            elif isinstance(b,tuple) and b[0]=='T' and isinstance(a,int): r[n]=('T',b[1]+a)
            else: r[n]=None
        elif (w&0xF00F)==0x6003: r[n]=r[m]
        elif (w&0xF00F)==0x000E:
            a,b=r[0],r[m];r[n]=None
            if isinstance(a,int) and isinstance(b,int):
                nm=S.get((a+b)&M)
                if nm: r[n]=('S',nm); ev.append(('sym',pc,nm))
        elif (w&0xF0FF)==0x0003 and isinstance(r[n],int): call=(pc+4+r[n])&M
        elif (w&0xF0FF)==0x400B and isinstance(r[n],int): call=r[n]
        elif op==0xB:
            d=w&0xFFF; d=d-0x1000 if d&0x800 else d; call=(pc+4+d*2)&M
        elif w==0x000B: end=pc
        elif (w&0xF00F)in(0x6002,0x6001,0x6000,0x6006,0x600C,0x600D,0x600E,0x600F,0x6008,0x6009,0x000C,0x000D) or op==5: r[n]=None
        if pend:
            ev.append(('call',pend[0],pend[1],dict(r))); 
            for i in range(8): r[i]=None
            r[0]=None; pend=None
        if call is not None: pend=(pc,call)
        if end is not None and pc==end+2: break
        pc+=2
    return ev
def refs(t):
    o=subprocess.run([sys.executable,'xref.py',hex(t)],capture_output=True,text=True).stdout
    return [int(x,16) for x in o.split('refs ')[1].split()]
def fstart(a):
    # back over code to first instr after a previous rts+delay+pool: find mova/r12 prologue pushes
    p=a
    while a-p<0x6000:
        w=m16(p)
        if (w&0xFF0F)==0x2F06 and (m16(p-2)&0xFF0F)!=0x2F06 and (m16(p-2)!=0x4F22):
            # verify a 'sts.l pr' soon
            if any(m16(p+2*k)==0x4F22 for k in range(1,14)): return p
        p-=2
base=refs(0x08d0c5e0);reg=refs(0x08d1b108)
def short(z):
    out=[];z=z[4:] if z.startswith('_ZTV') else z
    for g in re.finditer(r'(\d+)',z):
        pass
    i=0
    if z.startswith('N'): i=1
    while i<len(z) and z[i].isdigit():
        j=i
        while z[j].isdigit(): j+=1
        L=int(z[i:j]);out.append(z[j:j+L]);i=j+L
    return '::'.join(out) or z
cache={}
def cls(t):
    if t not in cache:
        zs=[e[2] for e in run(t,400) if e[0]=='sym' and e[2].startswith('_ZTV')]
        own=[z for z in zs]
        cache[t]=short(own[0]) if own else None
    return cache[t]
inits=collections.OrderedDict()
for a in reg:
    inits.setdefault(fstart(a),[]).append(a)
ctors=sorted({fstart(a) for a in base if fstart(a)})
out=[]
for f in inits:
    if f is None: continue
    k=bisect.bisect_left(ctors,f)-1
    c=ctors[k]; ev=run(c)
    fb=[e[3][5] for e in ev if e[0]=='call' and e[2]==0x08d0c5e0]
    name=[short(e[2]) for e in ev if e[0]=='sym' and e[2].startswith('_ZTV')][:1]
    mem={}
    for e in ev:
        if e[0]=='call' and isinstance(e[3][4],tuple) and e[3][4][0]=='T' and e[3][4][1]>=0x60:
            mem.setdefault(e[3][4][1],cls(e[2]))
    for e in run(f):
        if e[0]=='call' and e[2]==0x08d1b108:
            o=e[3][4];o=o[1] if isinstance(o,tuple) else None
            out.append((fb[0]&0xFF if fb and isinstance(fb[0],int) else None,name[0] if name else None,e[3][6],mem.get(o),o,f))
for x in out: print(*[(hex(v) if isinstance(v,int) else v) for v in x],sep='\t')
