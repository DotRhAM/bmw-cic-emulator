import re,struct,sys,subprocess
L='/private/tmp/claude-501/s/130954876499/scratchpad/lm/'
d=open(L+'lm.so','rb').read()
G=0x525c
rel={}
for line in open(sys.argv[1]):
    m=re.match(r'0x\w+ GOT\+(0x\w+) \d+ (\S+)',line)
    if m: rel[int(m.group(1),16)]=m.group(2)
syms={}
for line in open(L+'syms.txt'):
    p=line.split()
    if len(p)>=9 and p[3]=='FUNC' and p[2]!='00000000': syms[int(p[2],16)]=p[-1]
def plt(t):
    if t in syms: return syms[t]
    w=struct.unpack_from('<H',d,t)[0]
    if w>>12==0xd:  # mov.l disp,r0
        lit=((t&~3)+4+(w&0xff)*4); off=struct.unpack_from('<I',d,lit)[0]
        return rel.get(off,'GOT+%x'%off)
    return 'local_%x'%t
def s(a):
    if 0<a<len(d):
        e=d.find(b'\0',a); t=d[a:e]
        if 3<len(t)<200 and all(32<=c<127 for c in t): return repr(t.decode())
lo,hi=int(sys.argv[2],16),int(sys.argv[3],16)
lits={}
for line in open(L+'dis.txt'):
    m=re.match(r'\s+([0-9a-f]+):\t(.. ..)\s*\t(.*)',line)
    if not m: continue
    a=int(m.group(1),16)
    if not lo<=a<hi: continue
    ins=m.group(3); note=''
    mm=re.search(r'mov\.l\t0x\w+,(r\d+)\t! (0x[0-9a-f]+)',ins)
    if mm:
        v=int(mm.group(2),16); lits[mm.group(1)]=v
        st=s((G+v)&0xffffffff)
        if st: note=' ; str '+st
    mb=re.match(r"bsrf\t(r\d+)",ins)
    if mb and mb.group(1) in lits:
        t=(a+4+lits[mb.group(1)])&0xffffffff; note=' ; CALL %s (%x)'%(plt(t),t)
    print('%6x: %s%s'%(a,ins,note))
