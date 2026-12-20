import struct,sys
p=sys.argv[1]; d=open(p,'rb').read()
phoff=struct.unpack_from('<I',d,28)[0]; phnum=struct.unpack_from('<H',d,44)[0]
phs=[struct.unpack_from('<8I',d,phoff+i*32) for i in range(phnum)]
loads=[(x[2],x[1],x[4]) for x in phs if x[0]==1]
dynseg=[x for x in phs if x[0]==2][0]
dyn={}
for i in range(dynseg[4]//8):
    t,v=struct.unpack_from('<iI',d,dynseg[1]+i*8)
    if t==0: break
    dyn.setdefault(t,[]).append(v)
def v2o(va):
    for base,off,fsz in loads:
        if base<=va<base+max(fsz,1): return off+(va-base)
    return None
strtab=v2o(dyn[5][0]); symtab=v2o(dyn[6][0]); syment=dyn.get(11,[16])[0]
def symname(i):
    n=struct.unpack_from('<I',d,symtab+i*syment)[0]
    if n==0: return ('LOCAL',)
    e=d.find(b'\0',strtab+n); name=d[strtab+n:e].decode('latin-1')
    val=struct.unpack_from('<I',d,symtab+i*syment+4)[0]
    return name,val
print("SONAME",[d[strtab+n0:d.find(b'\0',strtab+n0)].decode() for n0 in (dyn[14] if 14 in dyn else [])])
print("NEEDED",[d[strtab+n0:d.find(b'\0',strtab+n0)].decode() for n0 in dyn.get(1,[])])
print("GOT",hex(dyn.get(3,[0])[0]),"PLTGOT",hex(dyn.get(3,[0])[0]))
for tag,nm in ((17,'REL'),(7,'RELA')):
    if tag not in dyn: continue
    off=v2o(dyn[tag][0]); sz=dyn.get(tag+1,[0])[0]
    ent=8 if tag==17 else 12
    print(f"-- {nm} @ {hex(dyn[tag][0])} size {sz} entries {sz//ent}")
    for i in range(sz//ent):
        r_off,r_info=struct.unpack_from('<II',d,off+i*ent)
        typ=r_info&0xff; si=r_info>>8
        sn=symname(si)
        print(f"  {hex(r_off):>10s} type={typ:3d} sym={sn}")
