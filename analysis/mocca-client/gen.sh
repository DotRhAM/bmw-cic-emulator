#!/bin/sh
# Regenerate every dump in analysis/mocca-client/ from the carved ELF.
# Offline, read-only on private/dumps/. Requires: python3 + docker container 'sh4qnx'
# with /sdk mounted (see analysis/cicroot/README.md).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC="$HERE/../cicroot"          # d.py + elf.py + CicHighEceUsaRoot.elf
D="python3 $SRC/d.py"
cd "$HERE"

# C8-1  slot record lookup + per-slot mapped-data lookup (the two halves of msg[1])
$D 0x807af28 0x40 > c8_slot_lookup.txt
$D 0x807b640 0x60 > c8_map_array.txt

# C8-2  per-slot mapping: RW only for i==ownSlotIndex, RO otherwise
$D 0x807b0fc 0xdc > c8_mapping.txt
$D 0x807af5c 0x30 > c8_mmap_wrapper.txt

# C8-3  transfer-area ctor: record init to -1, own record pid, own record channels
$D 0x807b1d8 0x150 > c8_ctor_head.txt
$D 0x807b300 0x110 > c8_ctor_tail.txt

# C8-4  shm creator: O_CREAT|O_RDWR, 0700, clear FD_CLOEXEC, ftruncate(size)
$D 0x808cb90 0x120 > c8_shm_creator.txt

# C8-5  receiver dispatch: doorbell, map-array lookup, reply-before-handler
$D 0x806c01c 0x160 > c8_receiver.txt

# C8-6  the payload stream: cyclic window, grant protocol
$D 0x808a92c 0x60 > c8_stream_ctor.txt
$D 0x808a9c8 0x120 > c8_stream_read.txt
$D 0x808aaec 0xa0 > c8_stream_release.txt
$D 0x808abc4 0xa0 > c8_stream_writer_ctor.txt
$D 0x808ac88 0x90 > c8_stream_write.txt

# C8-7  sender side: record[idx] -> ConnectAttach -> 12-byte doorbell
$D 0x806ba34 0x180 > c8_sender.txt
$D 0x806b9fc 0x30 > c8_send_slot_entry.txt

# C8-8  event decode side (proves a decoder exists in this binary)
$D 0x8064040 0x40 > c8_eventheader_read.txt
$D 0x82632e8 0x120 > c8_stub_hbmostdevice.txt
$D 0x8053af4 0x50 > c8_param_read.txt

# C8-9  the sorted {name, fn, classId} event-class table (data, not code)
python3 event_classes.py > c8_event_class_table.txt

ls -l c8_*.txt
