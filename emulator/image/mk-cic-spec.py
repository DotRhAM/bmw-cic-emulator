#!/usr/bin/env python3
"""The image spec every live image starts from: base/cic.json (the car's HMI stack, our fakes and display driver) + a generated coding
directory + the one guest boot script + the files the image adds.  Writes the spec (JSON) to stdout.

usage: python3 -I mk-cic-spec.py --coding DIR [--extra DST=SRC,DST=SRC,...] [--qconf FILE] > spec.json
                                       then   python3 -I mkifs.py spec.json OUT.ifs
  --coding DIR   Cod_Master files (emulator/image/common.sh `mkcoding` makes them from a profile's coding input)
  --extra        files added to the image (SRC may contain ${NAME} = emulator/paths.py NAME); executables and shared objects get mode 0555
                 and 4 KiB alignment (the loader needs it), everything else 0444
  --qconf FILE   another display driver configuration (default emulator/guest/drivers/qsm501.conf)
Also changes devc-sersci scif0 (/dev/ser2, the host key channel): RX trigger 1 byte instead of the car's 48.
Car files come from the profile (CIC_PROFILE, default f13-us), never from a fixed dump path: @EFS@/P = the profile's firmware.efs tree
(the files are in its needs.txt), @HMIRW@/P = the profile's optional "hmi_rw" directory (a copy of the HMI's rw store,
/usr/Hmi/data/rw on the car); without one the image carries no seed for it and the HMI starts with an empty store."""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..')); import paths

def parse(argv):
    o = {'coding': None, 'extra': '', 'qconf': None}; i = 0
    while i < len(argv):
        k = argv[i]
        if k in ('--coding', '--extra', '--qconf') and i + 1 < len(argv): o[k[2:]] = argv[i + 1]; i += 2
        else: sys.exit(__doc__)
    if not o['coding']: sys.exit('mk-cic-spec.py: --coding DIR is required\n' + __doc__)
    return o

EXEC_DIRS = ('sbin/', 'bin/', 'usr/bin/', 'usr/sbin/', 'mnt/EFS_RO/bin/', 'mnt/EFS_RO/opt/bin/')

def profile_inputs():
    """(efs dir, hmi rw dir or None) of the profile the image is built for"""
    prof = json.load(open(os.path.join(paths.profile_dir(paths.PROFILE), 'profile.json')))
    rw = prof.get('hmi_rw')
    return os.path.join(paths.ROOT, prof['firmware']['efs']), (os.path.join(paths.ROOT, rw) if rw else None)

def main():
    o = parse(sys.argv[1:]); cod = os.path.abspath(o['coding'])
    s = json.load(open(os.path.join(paths.IMAGE_BASE, 'cic.json')))
    efs, rw = profile_inputs()
    keep = []
    for f in s['files']:
        if f['src'].startswith('@EFS@/'):
            f['src'] = os.path.join(efs, f['src'][len('@EFS@/'):])
        elif f['src'].startswith('@HMIRW@/'):
            if not rw or not os.path.isfile(os.path.join(rw, f['src'][len('@HMIRW@/'):])): continue
            f['src'] = os.path.join(rw, f['src'][len('@HMIRW@/'):])
        keep.append(f)
    s['files'] = keep
    for f in s['files']:
        if f['src'].startswith('@CODING@/'):
            src = os.path.join(cod, f['src'][len('@CODING@/'):])
            if not os.path.isfile(src): sys.exit('mk-cic-spec.py: %s is not in the coding directory %s' % (os.path.basename(src), cod))
            f['src'] = src
        if o['qconf'] and f['path'] == 'etc/system/config/qsm501.conf': f['src'] = os.path.abspath(o['qconf'])
    for it in s['script']:
        if it.get('type') == 'external' and it['path'].endswith('devc-sersci'):
            a = it['argv']; i = a.index('scif1'); j = [k for k in range(i + 1, len(a)) if a[k] == '-t0,48'][0]; a[j] = '-t0,1'
    s['files'] += [{'path': 'etc/cic.sh', 'src': '${GUEST_BOOT}/cic.sh', 'mode': '0o555'},
                   {'path': 'etc/cic-most.txt', 'src': '${GUEST_FAKES}/mtp/rules/cic-most.txt', 'mode': '0o444'},
                   {'path': 'bin/slay', 'src': '${CARFS}/ifs/slay', 'mode': '0o555', 'align': 4096},      # the car's own slay (in its boot image)
                   {'path': 'usr/bin/qidle', 'src': '${GUEST_DRIVERS}/build/qidle', 'mode': '0o555', 'align': 4096}]   # idle hook that executes sleep
    for e in filter(None, o['extra'].split(',')):
        d, sr = e.split('=', 1)
        f = {'path': d, 'src': sr, 'mode': '0o444'}
        if d.startswith(EXEC_DIRS) or '.so' in d.rsplit('/', 1)[-1]: f['mode'] = '0o555'; f['align'] = 4096
        s['files'].append(f)
    json.dump(s, sys.stdout, indent=2)

main()
