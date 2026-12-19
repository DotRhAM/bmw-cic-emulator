#!/bin/sh
# Regenerate every dump in analysis/mocca/ from the carved ELF. Offline, read-only on private/dumps/.
# Requires: python3, docker container 'sh4qnx' with /sdk mounted (see analysis/cicroot/README.md).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC="$HERE/../cicroot"          # d.py + elf.py + CicHighEceUsaRoot.elf live here
D="python3 $SRC/d.py"
cd "$HERE"

# T7-1  the shm create/open site and its name construction
$D 0x808cb40 0x120 > t7_shm_open.txt

# T7-2  the transfer-area constructor (size, header, slot records, channels, mappings)
$D 0x807b1d8 0x230 > t7_transfer_ctor.txt
$D 0x807af5c 0x30  > t7_mmap_wrapper.txt
$D 0x807af28 0x40  > t7_slot_lookup.txt

# T7-3  the receiver loop: doorbell decode, transfer-area lookup, table dispatch
$D 0x806bec0 0x2d0 > t7_receiver.txt
$D 0x806bf5c 0x70  > t7_receiver_ctor.txt

# T7-4  the event object (bounded stream over a slot region) + its refill
$D 0x808a92c 0x60  > t7_event_ctor.txt
$D 0x808aaec 0xa0  > t7_event_refill.txt

# T7-5  the client-side command senders and the reply wait
$D 0x807b460 0x90  > t7_cmd_send_2.txt
$D 0x807b4fc 0x90  > t7_cmd_send_1.txt
$D 0x807b5bc 0x60  > t7_cmd_send_3.txt
$D 0x807b6ac 0x60  > t7_reply_wait.txt
$D 0x807822c 0x60  > t7_msgsend_wrapper.txt
$D 0x80781d8 0x50  > t7_msgreceive_wrapper.txt

# T7-6  the only caller of the transfer-area ctor: application start
$D 0x805c608 0xd8  > t7_app_start.txt
$D 0x805c3f0 0x40  > t7_receiver_factory.txt

# T7-7  pulse sites are not this protocol (MSS-NAL / HBTimer)
$D 0x82b9dd0 0x60  > t7_pulse_mssnal.txt

ls -l t7_*.txt
