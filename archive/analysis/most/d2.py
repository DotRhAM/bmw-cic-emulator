import struct,re,sys,subprocess
R='../../../private/dumps/flash-20261215/fs0p2.img'
f=open(R,'rb'); f.seek(0x56d000); d=f.read(34553856)
A,B=0x8040000,0x9f53938+0x0
def off(v):
    if 0x8040000<=v<0x8040000+0x1f12938: return v-0x8040000
    if 0x9f53938<=v<0x9f53938+0x1df9c4: return v-0x9f53938+0x1f12938
def w32(v):
    o=off(v); return struct.unpack_from('<I',d,o)[0] if o is not None else None
def cs(v):
    o=off(v) if v else None
    if o is None: return None
    e=d.find(b'\0',o,o+140); b=d[o:e] if e>o else b''
    return b.decode() if len(b)>2 and all(32<=c<127 or c==10 for c in b) else None
def lit(v):
    r=[];b=struct.pack('<I',v);i=d.find(b)
    while i>=0:
        if i%4==0: r.append(i+0x8040000 if i<0x1f12938 else i-0x1f12938+0x9f53938)
        i=d.find(b,i+1)
    return r
def dis(a,b):
    p=subprocess.run(['docker','exec','-i','sh4qnx','sh','-c','cat >/tmp/r.bin; /opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=0x%x /tmp/r.bin'%a],input=d[off(a):off(a)+b-a],capture_output=True)
    for l in p.stdout.decode().splitlines():
        m=re.match(r'\s*([0-9a-f]+):\s+(?:[0-9a-f]{2} )+\s*(.*)',l)
        if not m: continue
        t=m.group(2); x=re.search(r'mov\.l\s+0x([0-9a-f]+),r(\d+)',t)
        if x:
            v=w32(int(x.group(1),16)); s=cs(v) if v else None
            t+='   ; =%#x %s'%(v or 0, repr(s)[:90] if s else '')
        print(m.group(1),t)
if __name__=='__main__':
    if sys.argv[1]=='lit':
        for a in sys.argv[2:]: print(a,[hex(x) for x in lit(int(a,16))])
    else: dis(int(sys.argv[2],16),int(sys.argv[3],16))
