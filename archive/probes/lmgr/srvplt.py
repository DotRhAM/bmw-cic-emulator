import struct,re
d=open('layermanager.elf','rb').read()
B=0x8040000
def o(v): return v-B if v<0x807466c else v-0x807466c+0x3366c
jmprel,sz,symtab,strtab=0x8042c08,1368,0x80407a4,0x8041624
names={}
for i in range(0,sz,12):
    off,info,add=struct.unpack_from('<IIi',d,o(jmprel)+i)
    st=struct.unpack_from('<I',d,o(symtab)+16*(info>>8))[0]
    s=o(strtab)+st; names[off]=d[s:d.index(b'\0',s)].decode()
text=d[:0x3366c]
stubs={}
for slot,n in names.items():
    p=struct.pack('<I',slot); i=text.find(p)
    while i!=-1:
        if i%4==0: stubs.setdefault(n,[]).append(hex(B+i))
        i=text.find(p,i+1)
import json
json.dump({'names':{hex(k):v for k,v in names.items()},'lits':stubs},open('srvplt.json','w'),indent=0)
for n in ('gf_layer_set_src_viewport','gf_layer_set_dst_viewport','gf_draw_blit2','gf_layer_update_multi','gf_layer_set_surfaces','MsgReply','MsgError'):
    print(n,stubs.get(n))
