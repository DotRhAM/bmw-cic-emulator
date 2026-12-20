#!/bin/sh
# kdis.sh <vaddr-start-hex> <len-hex> : disassemble car procnto text (vaddr 0x88020000 @ file off 0x1000)
cd /Users/isaacrivas10/Personal/bmw/emu/run
python3 -I -c "
import sys;d=open('../../firmware/local/f13-us/carfs/ifs/procnto-instr','rb').read();s=int('$1',16);n=int('$2',16)
o=s-0x88020000+0x1000;open('kd.bin','wb').write(d[o:o+n])"
docker run --rm --platform linux/amd64 -v "$PWD:/x:ro" debian:bookworm sh -c "apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y binutils-sh4-linux-gnu >/dev/null 2>&1; sh4-linux-gnu-objdump -D -b binary -m sh4a -EL --adjust-vma=0x$1 /x/kd.bin" 2>/dev/null | grep -E '^ +[0-9a-f]+:'
