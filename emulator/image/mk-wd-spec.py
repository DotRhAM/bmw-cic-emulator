#!/usr/bin/env python3
"""HMI watchdog model test images (emu/m4-notes/watchdog-model.md): cic.json + the car's /bin/slay (for `slay -h HmiMain`).
usage: python3 -I mk-wd-spec.py > cic-wd.json ; python3 -I mkifs.py cic-wd.json ../../var/images/cic-wd.ifs
       python3 -I mk-wd-spec.py crash CODINGDIR > cic-wdplug.json   (+ the crash-on-create NopPlugin from emu/plugin and the SYNTHETIC
       coding in CODINGDIR = us-best.args + REMOTE_HMI=-, as emulator/image/mkimg-aa.sh makes it; the G2 boot-loop rehearsal)
       python3 -I mk-wd-spec.py nop CODINGDIR  > ...                 (same with the no-op plugin)"""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..')); import paths
s = json.load(open(os.path.join(paths.IMAGE_BASE, 'cic.json')))
if not any(f['path'] == 'bin/slay' for f in s['files']):
    s['files'] += [{'path': 'bin/slay', 'src': '${CARFS}/ifs/slay', 'mode': '0o555', 'align': 4096}]
if len(sys.argv) > 2:
    var, cod = sys.argv[1], os.path.abspath(sys.argv[2])
    for f in s['files']:
        if f['path'].startswith('etc/coding/') and os.path.exists(os.path.join(cod, os.path.basename(f['path']))):
            f['src'] = os.path.join(cod, os.path.basename(f['path']))
    P = 'mnt/EFS_RO/Hmi/data/ro/Plugins/NOP/'
    s['files'] += [{'path': P + 'NopPlugin.manifest', 'src': '${EMU_PLUGIN}/NopPlugin.manifest', 'mode': '0o444'},
                   {'path': P + 'NopPlugin.xml', 'src': '${EMU_PLUGIN}/NopPlugin.xml', 'mode': '0o444'},
                   {'path': P + 'NopPlugin.so', 'src': '${EMU_PLUGIN}/build/' + ('NopPluginCrash.so' if var == 'crash' else 'NopPlugin.so'),
                    'mode': '0o555', 'align': 4096}]
json.dump(s, sys.stdout, indent=1)
