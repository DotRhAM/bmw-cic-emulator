#!/usr/bin/env python3
"""m4v.json = m4seed.json with the car's 8-layer display setup (qsm501.conf layers=8, car layermanager.cfg) and the m4v.sh guest script.
usage: python3 -I mk-m4v-spec.py > m4v.json ; python3 -I mkifs.py m4v.json ../../var/images/m4v.ifs   (extra files: env M4V_EXTRA='dst=src,dst=src')"""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..')); import paths
s = json.load(open(os.path.join(paths.IMAGE_BASE, 'm4seed.json')))   # srcs are ${NAME} placeholders (paths.py), expanded by mkifs
for f in s['files']:
    if f['path'] == 'etc/system/config/qsm501.conf': f['src'] = os.environ.get('M4V_QCONF', '${GUEST_DRIVERS}/qsm501.conf')
    if f['path'] == 'proc/boot/devg-qsm501.so': f['src'] = '${GUEST_DRIVERS}/build/devg-qsm501.so'
    if f['path'] == 'etc/layermanager.cfg': f['src'] = os.environ.get('M4V_LMCFG', '${EMU_M3C}/etc/layermanager-car.cfg')
    if f['path'] == 'etc/m4seed.sh': f['path'] = 'etc/m4v.sh'; f['src'] = '${EMU_M4}/etc/m4v.sh'
cd = os.environ.get('M4V_CODING')      # dir of Cod_Master files replacing ${CARFS}/hmi/coding
if cd:
    for f in s['files']:
        if f['path'].startswith('etc/coding/'):
            alt = os.path.join(cd, f['path'][len('etc/coding/'):])
            if os.path.exists(alt): f['src'] = os.path.abspath(alt)
s['files'].append({'path': 'usr/bin/qidle', 'src': '${GUEST_DRIVERS}/build/qidle', 'mode': '0o555', 'align': 4096})   # B33: idle hook that executes sleep
for e in filter(None, os.environ.get('M4V_EXTRA', '').split(',')):
    d, sr = e.split('=')
    s['files'].append({'path': d, 'src': sr, 'mode': '0o444'})
json.dump(s, sys.stdout, indent=2)
