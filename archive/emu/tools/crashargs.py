# Boot the image, wait for the guest reset (paused), read r14/r15, dump kprintf args.
import subprocess,time,re,sys,os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../emulator')); import paths
q=subprocess.Popen([paths.QEMU_BIN,'-M','r2d','-cpu','sh7785','-display','none','-monitor','stdio',
  '-serial','null','-serial','null','-action','reboot=shutdown,shutdown=pause',
  '-device','loader,file='+paths.image('m1-minimal.ifs')+',addr=0x08010000,force-raw=on',
  '-device','loader,addr=0x880117a0,cpu-num=0'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
def cmd(c):
    q.stdin.write(c+'\n'); q.stdin.flush(); time.sleep(0.5)
time.sleep(6)
import os
os.set_blocking(q.stdout.fileno(), False)
def drain():
    time.sleep(0.8); 
    try: return q.stdout.read() or ''
    except TypeError: return ''
cmd('info registers'); out=drain()
r14=int(re.search(r'r14=0x([0-9a-f]+)',out).group(1),16); r15=int(re.search(r'r15=0x([0-9a-f]+)',out).group(1),16)
cmd('x/3wx %#x'%(r14+152)); cmd('x/24wx 0x8807e090'); out+=drain()
cmd('quit'); out+=q.communicate(timeout=10)[0] or ''
print('\n'.join(l for l in out.splitlines() if l.startswith(('pc=','r14','8'))))
r14=int(re.search(r'r14=0x([0-9a-f]+)',out).group(1),16); r15=int(re.search(r'r15=0x([0-9a-f]+)',out).group(1),16)
print('r14=%#x r15=%#x -> regargs@%#x stackargs@%#x'%(r14,r15,r14+152,r15+196))
