#!/usr/bin/env python3
"""doom.json = display stack (as m4v: car 8-layer cfg, qsm501 layers=8) + fake-ch4 + Doom + WAD, NO HmiMain / MTP.
usage: python3 -I mk-doom-spec.py > doom.json ; python3 -I mkifs.py doom.json ../../var/images/doom.ifs"""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
s = json.load(open(os.path.join(here, 'm4seed.json')))
drop = ('usr/Hmi/', 'mnt/', 'etc/hmirw/', 'etc/coding/', 'etc/mtp-queue', 'usr/bin/fake-mtp', 'usr/bin/mtp-client', 'usr/bin/fake-otf',
        'usr/bin/fake-eeprom', 'usr/bin/thrstat', 'usr/bin/memdump', 'usr/bin/walklist', 'usr/bin/memscan', 'proc/boot/libCoreFramework',
        'proc/boot/libAppFramework', 'proc/boot/libhmibidi', 'etc/m4.sh', 'etc/m4v.sh', 'etc/m4seed.sh', 'sbin/', 'usr/bin/flashctl')
files = []
for f in s['files']:
    if f['path'].startswith(drop): continue
    if f['path'] == 'etc/system/config/qsm501.conf': f['src'] = '../m4v/etc/qsm501.conf'
    if f['path'] == 'proc/boot/devg-qsm501.so': f['src'] = '../m3/build/devg-qsm501.so'
    if f['path'] == 'etc/layermanager.cfg': f['src'] = os.environ.get('M4V_LMCFG', '../m3c/etc/layermanager-car.cfg')
    files.append(f)
files += [{'path': 'etc/doom.sh', 'src': '../m4/etc/doom.sh', 'mode': '0o444'},
          {'path': 'usr/bin/qidle', 'src': '../m3/build/qidle', 'mode': '0o555', 'align': 4096},
          {'path': 'usr/bin/doomgeneric_cic', 'src': '../doom/doomgeneric_cic', 'mode': '0o555', 'align': 4096},
          {'path': 'usr/share/doom/doom2.wad', 'src': '../doom/doom2.wad', 'mode': '0o444'}]
s['files'] = files
# SCIF0 (/dev/ser2) carries host key events: RX trigger 1 byte (the car's -t0,48 only interrupts on the 15-etu DR timeout for short frames
# and stalled seconds under emulation; see emu/doom-notes/doom-emu.md "Interactive play").  scif1 (console) keeps the car's options.
for it in s['script']:
    if it.get('type') == 'external' and it['path'].endswith('devc-sersci'):
        a = it['argv']; i = a.index('scif1'); j = [k for k in range(i + 1, len(a)) if a[k] == '-t0,48'][0]; a[j] = '-t0,1'
s['links'] = [l for l in s['links'] if l['path'] != 'usr/Hmi/data/ro']
json.dump(s, sys.stdout, indent=2)
