import struct,sys
d=open(sys.argv[1],'rb').read()
def v2o(v): return v if v<0x5000 else v-0x1000
dyn={}
o=0x4174
for i in range(0,0xc8,8):
    t,v=struct.unpack_from('<II',d,o+i); dyn.setdefault(t,v)
symtab,strtab=dyn[6],dyn[5]
def name(i):
    st=struct.unpack_from('<I',d,v2o(symtab)+16*i)[0]
    s=v2o(strtab)+st; return d[s:d.index(b'\0',s)].decode()
got=dyn.get(3)
print('PLTGOT',hex(got))
for tag,sz in ((23,2),(7,8)):
    if tag not in dyn: continue
    base=dyn[tag]; size=dyn[2] if tag==23 else dyn[8]
    for i in range(0,size,12):
        off,info,add=struct.unpack_from('<IIi',d,v2o(base)+i)
        print(hex(off),'GOT+'+hex(off-got),info&0xff,name(info>>8),hex(add))
