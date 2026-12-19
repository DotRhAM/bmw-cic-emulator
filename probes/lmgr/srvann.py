import json,re,sys
j=json.load(open('srvplt.json'))
d=open('layermanager.elf','rb').read()
B=0x8040000
stub={}
for n,l in j['lits'].items():
    for a in l: stub[int(a,16)-0x14]=n
def s(v):
    if B<=v<B+0x3366c:
        oo=v-B; e=d.find(b'\0',oo); t=d[oo:e]
        if 4<len(t)<200 and all(32<=c<127 for c in t): return t.decode()
out=open('srv.ann','w')
for line in open('srv.dis'):
    m=re.search(r'! (0x[0-9a-f]+)',line); note=''
    if m:
        v=int(m.group(1),16)
        if v in stub: note=' ;; STUB '+stub[v]
        else:
            t=s(v)
            if t: note=' ;; "'+t[:110]+'"'
    out.write(line.rstrip('\n')[:70]+note+'\n')
