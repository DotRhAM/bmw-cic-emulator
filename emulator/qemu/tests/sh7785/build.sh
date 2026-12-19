#!/bin/sh
# Assemble sh7785-test.S -> sh7785-test.bin and sh7750-regress.bin (--defsym SH7750=1) using binutils-sh4-linux-gnu in Docker.
set -e
cd "$(dirname "$0")"
docker run --rm --platform linux/amd64 -v "$PWD:/x" debian:bookworm sh -c '
  apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y binutils-sh4-linux-gnu >/dev/null 2>&1
  cd /x
  for v in sh7785-test sh7750-regress; do
    d=; [ $v = sh7750-regress ] && d="--defsym SH7750=1"
    sh4-linux-gnu-as -little -isa=sh4a $d -o $v.o sh7785-test.S
    sh4-linux-gnu-ld -EL -Ttext=0xA8800000 -e _start -o $v.elf $v.o
    sh4-linux-gnu-objcopy -O binary $v.elf $v.bin
    sh4-linux-gnu-objdump -d $v.elf > $v.dis
  done
'
ls -l sh7785-test.bin sh7750-regress.bin
