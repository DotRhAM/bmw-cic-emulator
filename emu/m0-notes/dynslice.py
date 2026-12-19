# usage: dynslice.py ELF OUTDIR regex  -> writes <sym>.bin + prints "sym vaddr size"
import struct,sys,re,os
p,out,rx=sys.argv[1],sys.argv[2],re.compile(sys.argv[3])
d=open(p,'rb').read()
_,_,_,_,phoff,_,_,_,phes,phn=struct.unpack_from('<HHIIIIIHHH',d,16)
ph=[struct.unpack_from('<8I',d,phoff+i*phes) for i in range(phn)]
loads=[q for q in ph if q[0]==1]
def v2o(a):
    for q in loads:
        if q[2]<=a<q[2]+q[4]: return a-q[2]+q[1]
dyn=[q for q in ph if q[0]==2][0]; tags={}
for i in range(dyn[4]//8):
    t,v=struct.unpack_from('<II',d,dyn[1]+i*8)
    if t==0: break
    tags.setdefault(t,v)
so,ho,sto=v2o(tags[6]),v2o(tags[4]),v2o(tags[5]); n=struct.unpack_from('<II',d,ho)[1]
os.makedirs(out,exist_ok=True)
for i in range(n):
    nm,val,sz,info,_,sh=struct.unpack_from('<IIIBBH',d,so+i*16)
    name=d[sto+nm:d.index(b'\0',sto+nm)].decode()
    if (info&0xf)==2 and sz and sh and rx.search(name):
        o=v2o(val); open(f'{out}/{name}.bin','wb').write(d[o:o+sz]); print(name,hex(val),sz)
