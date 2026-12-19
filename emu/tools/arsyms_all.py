# print every named symbol (bind/type/shndx) of selected members of an ar archive of ELF32 LE objects
import struct,sys
data=open(sys.argv[1],'rb').read(); want=set(sys.argv[2:]); off=8; names=b''
while off < len(data):
    h=data[off:off+60]; nm=h[:16].decode().strip(); sz=int(h[48:58]); body=data[off+60:off+60+sz]
    if nm=='//': names=body
    elif nm.startswith('/') and nm[1:].isdigit():
        i=int(nm[1:]); nm=names[i:names.index(b'/\n',i)].decode()
    else: nm=nm.rstrip('/')
    if nm in want and body[:4]==b'\x7fELF':
        shoff,=struct.unpack_from('<I',body,32); shes,shn=struct.unpack_from('<HH',body,46)
        sh=[struct.unpack_from('<10I',body,shoff+i*shes) for i in range(shn)]
        for s in sh:
            if s[1]==2:
                strt=sh[s[6]]; 
                for k in range(s[5]//16):
                    n,v,z,info,o,x=struct.unpack_from('<IIIBBH',body,s[4]+k*16)
                    if not n: continue
                    name=body[strt[4]+n:body.index(b'\0',strt[4]+n)].decode()
                    print(f'{nm}: {"LGW"[min(info>>4,2)]} type{info&15} shn={x:#x} {name}')
    off+=60+sz+(sz&1)
