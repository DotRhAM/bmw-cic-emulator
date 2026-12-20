#!/bin/sh
# Regenerate every artifact in analysis/mocca-encoder/ from the carve in analysis/cicroot/.
# Requires: analysis/cicroot/CicHighEceUsaRoot.elf (sha256 a3eb30d3…c7d4a),
#           python3, docker container "sh4qnx" with the QNX 6.3.2 SH-4 objdump at /opt/QNXsdk.
# Reads only private/dumps/flash-20261215/fs0p2.img via analysis/cicroot/carve.py. No car access.
set -e
cd "$(dirname "$0")"
D="python3 dis.py"
P="python3 ../cicroot/pv.py"

$D 0x8064040 0x38        > e01_header_transfer.txt      # 16-byte base-header transfer (+ its assert tail)
$D 0x8061bd0 0x50        > e02_service_req_classfn.txt  # CHBServiceRequestEvent::transfer
$D 0x805111c 0x40        > e03a_mvdc_classfn.txt        # CHBMOSTDeviceRequestEvent wrapper
$D 0x80514c8 0x28        > e03b_mvdc_body.txt
$D 0x80536f4 0x38        > e04_variant_accessor.txt     # *(container+8) + i*16, bound 0x3d4
$D 0x8062d98 0x48        > e05_variant_cmp.txt          # 16-byte variant comparator (word0, word1, tail)
$D 0x806bb4a 0x1e0       > e06_send_doorbell.txt        # name->entry search, msg[2]=entry->classId, writer, classFn
$D 0x808ac88 0x50        > e07_writer_write.txt         # writer vtable[5]: memcpy into ring
$D 0x805244a 0x20        > e08a_field_u32.txt           # width 4
$D 0x80528ea 0x20        > e08b_field_u16.txt           # width 2
$D 0x806e558 0x30        > e08c_field_string.txt        # length-prefixed string
$D 0x8073b78 0x30        > e08d_field_blob.txt          # count + bytes
$D 0x8105dfc 0xc0        > e09_derived_field_order.txt  # derived class: field order == call order
$D 0x8053bd0 0x60        > e10_arg_tag_getter.txt       # getArgument(0xC0000000+i), bounds 0..8
$D 0x8053f10 0x160       > e11_arg_slot_table.txt       # one vtable slot per tag: (field offset, tag)
$D 0x82632e8 0x150       > e12a_stub_dispatch.txt
$D 0x8263460 0x70        > e12b_stub_entry.txt
$D 0x81bf7f8 0x70        > e13a_impl_buildvc_adapter.txt
$D 0x81bf710 0x90        > e13b_impl_buildvc_body.txt
$D 0x806c030 0x120       > e14_receiver.txt

$P 0x8064040 0x84b6d5c 0x84b70dc 0x83adb68 0x81bf710 0x81bf7f8 > e15_pool_xrefs.txt
python3 table.py > e16_class_table.tsv
echo "ok"
