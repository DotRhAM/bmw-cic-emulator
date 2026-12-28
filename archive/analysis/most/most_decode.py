#!/usr/bin/env python3
"""Name the MOST messages in a recording of the car's :7331 trace. Phone numbers and texts are masked.
Usage: most_decode.py [-a] recording.log     (-a: every FBlock, default: Combox, phone, sound connections)"""
import re,sys,os,collections
H=os.path.dirname(os.path.abspath(__file__))
fk=collections.defaultdict(set)
for l in open(H+'/functions.tsv'):
    a,c,f,n=l.rstrip('\n').split('\t')
    if n!='-': fk[a,f].add(n)
conn={}
for l in open(H+'/connections.txt'):
    p=l.split(); conn[int(p[0],16)]=f'{p[1]}->{p[2]}'
OP={0:'Set',1:'Get',2:'SetGet/StartResult',6:'StartResultAck',9:'ErrorAck',12:'Status',13:'ResultAck',15:'Error'}
SHOW={'03','24','50','51','54','CE','DC','DD','DE','DF','D3','ED','EE'}
pat=re.compile(r'^\[(\w+(?::\w+)?)=>(\w+(?::\w+)?) ([\d:.]+)\] 0x(\w+) 0x(\w) - \((\d+)\) ?((?:[0-9A-F]{2} )*[0-9A-F]{2})?')
def main():
    al='-a' in sys.argv; last={}
    for l in open([a for a in sys.argv[1:] if a!='-a'][0],errors='replace'):
        m=pat.match(l)
        if not m: continue
        s,d,t,f,o,n,p=m.groups(); o=int(o,16); out=s=='HMI'; peer=(d if out else s).upper(); fb=peer[:2]
        if not al and fb not in SHOW: continue
        if f in('001','438','201','439'): continue        # subscriptions, play time
        b=bytes.fromhex(p.replace(' ','')) if p else b''; name='/'.join(sorted(fk.get((fb,f),{'?'})))
        x=p if p and len(b)<=8 else f'<{n} bytes>'
        if fb=='03' and f in('053','054') and o==6 and len(b)>=4: x=f'handle {b[0]:02X}{b[1]:02X} {conn.get(b[2]<<8|b[3])}'
        if fb=='03' and f=='C03': x='active: '+', '.join(f'{conn.get(b[i]<<8|b[i+1],"?")}[{b[i+2]}]' for i in range(2,len(b)-2,3))
        k=(peer,f,o,out)
        if last.get(k)==x: continue
        last[k]=x; print(t,'HMI->' if out else 'HMI<-',peer,f,name,OP.get(o,o),x)
main()
