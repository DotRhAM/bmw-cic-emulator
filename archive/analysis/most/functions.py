import re
src=open('fkt_lib.py').read().split("inits=collections")[0]
exec(src)
GOT=(0x8ce7c3c+0x579158)&M
# all top-level proxy vtable loads
load=collections.defaultdict(list)
for p in elf.LOADS[:1]:
    pc=p[2]&~1; end=p[2]+p[4]
    while pc<end-8:
        w=m16(pc)
        if w is not None and (w>>8)==0xD0:
            v=m32(((pc+4)&~3)+(w&255)*4)
            for k in range(1,4):
                x=m16(pc+2*k)
                if x is not None and (x&0xF0FF)==0x00CE:
                    nm=S.get((v+GOT)&M)
                    if nm and re.match(r'_ZTV\d+CPxy',nm): load[short(nm)].append(pc)
                    break
        pc+=2
# class->fblock through the lookup function
fbof={}
for a in refs(0x08d0dcd4):
    f=fstart(a); ev=run(f,80)
    fb=[e[3][4] for e in ev if e[0]=='call' and e[2]==0x08d0dcd4]
    ti=[e[2] for e in ev if e[0]=='sym' and e[2].startswith('_ZTI') and 'CPxy' in e[2]]
    if fb and ti: fbof[short(ti[0].replace('_ZTI','_ZTV'))]=fb[0]&255 if isinstance(fb[0],int) else None
pts=sorted((pc,c) for c,l in load.items() for pc in l)
keys=[p[0] for p in pts]
inits=collections.OrderedDict()
for a in reg: inits.setdefault(fstart(a),[]).append(a)
seen=set()
for f in inits:
    if f is None: continue
    k=bisect.bisect_left(keys,f)-1
    c=pts[k][1]
    best={}
    regs=[(e[3][4][1],e[3][6]) for e in run(f) if e[0]=='call' and e[2]==0x08d1b108 and isinstance(e[3][4],tuple)]
    off={o for o,_ in regs}
    for pc in load[c]:
        g=fstart(pc)
        if g is None: continue
        mem={}
        for e in run(g):
            if e[0]=='call' and isinstance(e[3][4],tuple) and e[3][4][0]=='T' and e[3][4][1] in off and e[3][4][1]>0x100:
                n=cls(e[2])
                if n: mem.setdefault(e[3][4][1],n)
        if len(mem)>len(best): best=mem
    for o,fk in regs:
        fb=fbof.get(c)
        key=(fb,fk,best.get(o),c)
        if key in seen: continue
        seen.add(key)
        print('%s\t%s\t%s\t%s'%('%02X'%fb if fb is not None else '??',c,'%03X'%fk if isinstance(fk,int) else fk,(best.get(o)or'-').replace(c+'::','')))
