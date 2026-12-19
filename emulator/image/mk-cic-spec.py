#!/usr/bin/env python3
"""cic.json = the accepted m4v/M5 image with the US English best-evidence coding (ifs/m4v-cicbase.json) + Doom + the key serial path.
Changes: etc/cic-most.txt (fake-mtp rules for the Settings devices, emu/m4-notes/hmi-fidelity.md); devc-sersci scif0 (/dev/ser2, host key channel) RX trigger 1 byte instead of the car's 48; etc/cic.sh, etc/cic-doom.sh;
usr/bin/doomgeneric_cic + doom2.wad (local, not committed).  Driver: the single emu/m3 one from the base spec (per-surface pixel layout,
LEDGER B44: HMI and Doom colours both right; needs QEMU patch 0023).
usage: python3 -I mk-cic-spec.py > cic.json ; python3 -I mkifs.py cic.json ../../var/images/cic.ifs
       python3 -I mk-cic-spec.py BASE.json   (other m4v base spec; emulator/image/mkimg-aa.sh uses it for the Android Auto image)"""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..')); import paths
s = json.load(open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(paths.IMAGE_BASE, 'm4v-cicbase.json')))
for it in s['script']:
    if it.get('type') == 'external' and it['path'].endswith('devc-sersci'):
        a = it['argv']; i = a.index('scif1'); j = [k for k in range(i + 1, len(a)) if a[k] == '-t0,48'][0]; a[j] = '-t0,1'
s['files'] += [{'path': 'etc/cic.sh', 'src': '${GUEST_BOOT}/cic.sh', 'mode': '0o555'},
               {'path': 'etc/cic-most.txt', 'src': '${GUEST_FAKES}/mtp/rules/cic-most.txt', 'mode': '0o444'},
               {'path': 'etc/cic-doom.sh', 'src': '${GUEST_BOOT}/cic-doom.sh', 'mode': '0o555'},
               {'path': 'usr/bin/doomgeneric_cic', 'src': '${EMU_DOOM}/doomgeneric_cic', 'mode': '0o555', 'align': 4096},
               {'path': 'usr/share/doom/doom2.wad', 'src': '${EMU_DOOM}/doom2.wad', 'mode': '0o444'},
               {'path': 'bin/slay', 'src': '${CARFS}/ifs/slay', 'mode': '0o555', 'align': 4096}]   # the car's own slay (in its boot image)
json.dump(s, sys.stdout, indent=2)
