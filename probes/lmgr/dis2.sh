#!/bin/sh
# usage: dis2.sh START END  (vaddr in CicHighEceUsaSecond, base 0x8040000)
S=$(($1)); E=$(($2)); OFF=$((S-0x8040000)); CNT=$((E-S))
docker exec sh4qnx sh -c "dd if=/tmp/Second.elf bs=1 skip=$OFF count=$CNT of=/tmp/r2.bin 2>/dev/null; /opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=$1 /tmp/r2.bin" | grep -v "\.word" | sed -n '8,$p'
