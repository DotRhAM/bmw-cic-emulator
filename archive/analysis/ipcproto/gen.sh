#!/bin/sh
# Regenerate every .txt in analysis/ipcproto/ from the carve.
# Needs: python3 + the sh4qnx container (see analysis/cicroot/README.md).
# Reads only analysis/cicroot/CicHighEceUsaRoot.elf; writes only files in this directory.
set -e
cd "$(dirname "$0")"
C=../cicroot

python3 "$C/d.py" 0x8396988 0x40  > t13_class_table.txt      # class/method name table
python3 "$C/d.py" 0x839603c 0x120 > t13_protocol_init.txt     # CHBIpcProtocol::init
python3 "$C/d.py" 0x8380608 0xf0  > t13_ipcd_init.txt         # IPCD::init (only caller of init)
python3 "$C/d.py" 0x8380688 0x40  > t13_ipcd_call.txt         # the call itself: r5 = 4
python3 "$C/d.py" 0x82306c0 0x30  > t13_devname_getter.txt    # returns "/dev/ipc/ioc/ch"
python3 "$C/d.py" 0x8396144 0x190 > t13_receive_thread.txt    # frame counter / 0xFADE / retries
python3 "$C/d.py" 0x83961e2 0x80  > t13_receive_magic.txt     # the 0xFA / 0xDE compare
python3 "$C/d.py" 0x8395e50 0x80  > t13_transmit_telegram.txt # frame build + write + EINTR
python3 "$C/d.py" 0x839638c 0x60  > t13_destructor.txt        # Stop Rx/Tx Thread
python3 "$C/d.py" 0x83965a0 0x120 > t13_transmit_thread.txt    # "waiting for external clients (THREAD TERMINATED)"
python3 "$C/d.py" 0x808cc6a 0x30  > t13_shmcloexec.txt        # fcntl F_GETFD/F_SETFD, flags &~1
python3 "$C/pv.py" 0x839603c 0x82306d0 0x845113c > t13_refs.txt   # single caller, device-string owner
python3 "$C/pv.py" 0x807b1d8 0x807af5c >> t13_refs.txt            # single ctor / mmap sites
