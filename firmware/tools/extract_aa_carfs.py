#!/usr/bin/env python3
"""extract_aa_carfs.py [PROFILE] -- the car's own USB/audio/video-DSP files the Android Auto images need, copied READ-ONLY out of the dumps into
the profile's data directory, aa-carfs/ (paths.profile_data: firmware/profiles/<profile>/data for a tracked profile,
firmware/local/<profile> for an imported one):
  io-usb            the car's /sbin/io-usb, carved from the root ImageFS in private/dumps/flash-20261215/fs0p2.img
                    (offset 0x4de000, 0x1e02b bytes, from the boot IFS directory listing)
  libusbdi.so.2, libasound.so.2, libdspipc.so, devu-ohci.so, devu-ehci.so   from private/dumps/lib-20261215/lib (byte-identical to the fs0p2 carve)
Nothing under private/dumps is written."""
import os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'emulator')); import paths
prof = sys.argv[1] if len(sys.argv) > 1 else paths.DEFAULT_PROFILE
out = os.path.join(paths.profile_data(prof), 'aa-carfs'); os.makedirs(out, exist_ok=True)
img = os.path.join(paths.DUMPS, 'flash-20261215', 'fs0p2.img')
with open(img, 'rb') as f:
    f.seek(0x4de000); b = f.read(0x1e02b)
assert b[:4] == b'\x7fELF', 'io-usb carve does not start with an ELF header'
open(os.path.join(out, 'io-usb'), 'wb').write(b)
for src in ('libusbdi.so.2', 'libasound.so.2', 'libdspipc.so', 'dll/devu-ohci.so', 'dll/devu-ehci.so'):
    shutil.copyfile(os.path.join(paths.DUMPS, 'lib-20261215', 'lib', src), os.path.join(out, os.path.basename(src)))
for n in os.listdir(out): os.chmod(os.path.join(out, n), 0o644)
print('wrote', out, sorted(os.listdir(out)))
