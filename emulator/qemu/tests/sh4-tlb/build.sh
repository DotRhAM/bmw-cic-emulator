#!/bin/sh
cd "$(dirname "$0")"
docker run --rm --platform linux/amd64 -v "$PWD:/x" debian:bookworm sh -c '
  apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y binutils-sh4-linux-gnu >/dev/null 2>&1
  cd /x
  sh4-linux-gnu-as -little -isa=sh4a -o tlbtest.o tlbtest.S && sh4-linux-gnu-ld -EL -Ttext=0xA8800000 -e _start -o tlbtest.elf tlbtest.o && sh4-linux-gnu-objcopy -O binary tlbtest.elf tlbtest.bin && sh4-linux-gnu-objdump -d tlbtest.elf > tlbtest.dis
' 2>&1
ls -l tlbtest.bin
