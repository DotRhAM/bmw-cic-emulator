import struct, sys, elf
d=elf.data
LOADS=[(p[2],p[1],p[4]) for p in elf.LOADS]
LITS=[]
for b,o,f in LOADS:
    for i in range(0,f-4,2):
        w=struct.unpack_from('<H',d,o+i)[0]
        if (w&0xF000)!=0xD000: continue
        a=b+i
        LITS.append((a, ((a+4)&~3)+(w&0xFF)*4))
def refs(val):
    slots=[]
    for b,o,f in LOADS:
        for i in range(0,f-4,4):
            if struct.unpack_from('<I',d,o+i)[0]==val: slots.append(b+i)
    out=[]
    for s in slots:
        out+= [a for a,t in LITS if t==s]
    return slots,out
for a in sys.argv[1:]:
    s,o=refs(int(a,0))
    print(hex(int(a,0)),'slots',[hex(x) for x in s],'loads',[hex(x) for x in o])
