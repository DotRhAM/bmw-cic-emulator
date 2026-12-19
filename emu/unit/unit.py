#!/usr/bin/env python3
"""Emulated car UNITS = PROFILE + STATE (emu/unit-notes/unit.md).  EMULATOR ONLY.

A profile (emu/unit/profiles/<name>/profile.json) describes a car: image, coding input, flash images, HDD layout and seed.
A unit's state lives in emu/run/cic-state/units/<name>/ (ephemeral units: $TMPDIR/opencode/units/<name>-<pid>/):
  unit.json      profile, slot (host ports), factory state
  nv-efs.bin     QEMU patch 0034 NV window 'efs' = the car's EFS_RO flash file system (fs0p3 byte copy at creation)
  nv-sys.bin     NV window 'sys' = the car's equalizing, HBpersistence, logistics file systems (fs0p1, fs0p5, fs0p6 copies)
  nv-*.base      the NV contents at the start of the current session (tripwire baseline)
  hdd.img        sparse 80 GB disk, MBR with the six qnx6 partitions (formatted in the guest on the first boot)
  mtp-state.txt  settings the HMI hands to devices outside the head unit (fake-mtp state, e.g. display brightness)
  target.env     while running: how the car tools reach this unit (CIC_TARGET=emu[:NAME]; emulator-only credentials)
  guard/         per-session guard reports (tripwire)

  unit.py list                    units, their profile, ports, running or not
  unit.py target [NAME]           print the target.env path of a running unit (for CIC_TARGET users)
  unit.py report NAME             guard report of the last session
"""
import json, os, shutil, socket, struct, subprocess, sys, tarfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); EMU = os.path.dirname(HERE); ROOT = os.path.dirname(EMU)
UNITS = os.path.join(EMU, 'run', 'cic-state', 'units')
PROFILE_CACHE = os.path.join(EMU, 'run', 'cic-state', 'profiles')     # per profile: hdd-factory.img (formatted + seeded HDD, cloned into new units)
EMU_ENV = os.path.join(HERE, 'emu.env')
GUEST_IP, HOST_IP = '169.254.199.99', '169.254.199.2'
PORT_BASE, SLOTS = 52000, 8          # slot k: 52000+100k + {21 ftp, 22 ssh, 23 telnet, 31 trace 7331, 44 console}

def profile(name):
    p = json.load(open(os.path.join(HERE, 'profiles', name, 'profile.json'))); p['_dir'] = os.path.join(HERE, 'profiles', name); return p

def emu_creds():
    """the EMULATOR-only account (emu/unit/emu.env); never the car's"""
    env = dict(l.strip().split('=', 1) for l in open(EMU_ENV) if '=' in l and not l.startswith('#'))
    return env['CIC_USER'], env['CIC_PASS']

def ports_of(slot):
    b = PORT_BASE + 100 * slot
    return {'ftp': b + 21, 'ssh': b + 22, 'telnet': b + 23, 'trace': b + 31, 'console': b + 44}

def port_free(p):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try: s.bind(('127.0.0.1', p)); return True
    except OSError: return False
    finally: s.close()

def pid_alive(pid):
    try: os.kill(pid, 0); return True
    except (OSError, TypeError): return False

def mbr(sectors, parts_gib):
    """MBR + EBR chain: three primary type-77 (0x4D) partitions, the rest as logical type-77 in an extended (0x05) one,
    1 MiB aligned.  QNX names them hd0t77, hd0t77.1, ... in table order (checked in the guest)."""
    al = 2048; tab = {}; lba = al; ent = []
    for g in parts_gib:
        n = g * (1 << 30) // 512; ent.append((lba, n)); lba += n + al
    if lba > sectors: raise SystemExit('HDD partitions larger than the disk')
    def pe(t, start, n): return struct.pack('<B3sB3sII', 0, b'\xfe\xff\xff', t, b'\xfe\xff\xff', start, n)
    prim, logi = ent[:3], ent[3:]
    m = bytearray(512)
    for i, (s, n) in enumerate(prim): m[446 + 16 * i:462 + 16 * i] = pe(0x4D, s, n)
    if logi:
        ext0 = logi[0][0] - al; ext_end = logi[-1][0] + logi[-1][1]
        m[446 + 48:462 + 48] = pe(0x05, ext0, ext_end - ext0)
        for i, (s, n) in enumerate(logi):
            e = bytearray(512); eb = s - al
            e[446:462] = pe(0x4D, al, n)
            if i + 1 < len(logi):
                nb = logi[i + 1][0] - al; e[462:478] = pe(0x05, nb - ext0, logi[i + 1][1] + al)
            e[510:512] = b'\x55\xaa'; tab[eb] = bytes(e)
    m[510:512] = b'\x55\xaa'; tab[0] = bytes(m)
    return tab

class Unit:
    """state of one unit.  ephemeral=True: a throwaway unit under $TMPDIR (automated tests), deleted at close()."""
    def __init__(s, name='car', prof=None, fresh=False, ephemeral=False):
        s.name = name; s.ephemeral = ephemeral
        if ephemeral:
            s.dir = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'opencode', 'units', '%s-%d-%d' % (name, os.getpid(), int(time.time() * 1000) % 100000))
        else:
            s.dir = os.path.join(UNITS, name)
        if fresh and os.path.isdir(s.dir):
            s._check_not_running(); shutil.rmtree(s.dir)
        os.makedirs(s.dir, exist_ok=True)
        s.meta_path = os.path.join(s.dir, 'unit.json')
        s.meta = json.load(open(s.meta_path)) if os.path.exists(s.meta_path) else {}
        if s.meta and prof and s.meta.get('profile') != prof: raise SystemExit('unit %s has profile %s, not %s (use --fresh to recreate it)' % (name, s.meta.get('profile'), prof))
        s.meta.setdefault('profile', prof or 'f13-us'); s.meta.setdefault('created', time.strftime('%Y-%m-%d %H:%M:%S'))
        s.meta.setdefault('factory_done', False)
        s.p = profile(s.meta['profile'])
        s.nv = {w: os.path.join(s.dir, 'nv-%s.bin' % w) for w in s.p['flash']['windows']}; s.hdd = os.path.join(s.dir, 'hdd.img'); s.state = os.path.join(s.dir, 'mtp-state.txt')
        s.target_env = os.path.join(s.dir, 'target.env'); s.seed = os.path.join(s.dir, 'seed.tar')
        old = os.path.join(EMU, 'run', 'cic-state', 'mtp-state.txt')        # settings state of cic-play before units: now the unit 'car''s
        if name == 'car' and not ephemeral and os.path.exists(old) and not os.path.exists(s.state): shutil.move(old, s.state)
        s._create()
        s.save()
    def save(s):
        json.dump(s.meta, open(s.meta_path + '.tmp', 'w'), indent=1); os.replace(s.meta_path + '.tmp', s.meta_path)
    def _check_not_running(s):
        try: m = json.load(open(os.path.join(s.dir, 'unit.json')))
        except OSError: return
        if pid_alive(m.get('pid')): raise SystemExit('unit %s is running (pid %s); quit it first' % (s.name, m.get('pid')))
    # ---- factory: state files from the profile ----
    def _create(s):
        fl = s.p['flash']
        nv_existed = all(os.path.exists(s.nv[w]) for w in fl['windows'])
        for w, wd in fl['windows'].items():
            if os.path.exists(s.nv[w]): continue
            with open(s.nv[w] + '.tmp', 'wb') as o:
                for img, mp in wd['parts']:
                    d = open(os.path.join(ROOT, fl['dir'], img), 'rb').read()      # private/dumps/ read-only: copied, never written
                    if len(d) % fl['unit_size']: raise SystemExit('%s: not a whole number of %d B units' % (img, fl['unit_size']))
                    o.write(d)
                n = o.tell()
                if n > wd['size']: raise SystemExit('flash window %s: parts larger than the window' % w)
                o.write(b'\xff' * (wd['size'] - n))                                    # erased flash
            os.replace(s.nv[w] + '.tmp', s.nv[w])
        h = s.p['hdd']; tpl = s.hdd_template()
        if not os.path.exists(s.hdd) and os.path.exists(tpl):
            subprocess.run(['cp', '-c', tpl, s.hdd], check=True)                    # APFS clone: instant, sparse
            s.meta['factory_done'] = True; s.meta['hdd_from'] = 'profile factory image'
            s.meta['pristine'] = not nv_existed     # disks exactly as the profile makes them, never booted: a boot snapshot can stand in for the boot
        if not os.path.exists(s.hdd):
            with open(s.hdd + '.tmp', 'wb') as f:
                f.truncate(h['sectors'] * 512)                                       # sparse
                for lba, sec in mbr(h['sectors'], [x[2] for x in h['parts']]).items(): f.seek(lba * 512); f.write(sec)
            os.replace(s.hdd + '.tmp', s.hdd)
            s.meta['factory_done'] = False
    def hdd_template(s): return os.path.join(PROFILE_CACHE, s.meta['profile'], 'hdd-factory.img')
    def factory_finished(s):
        """the guest printed UNIT-FACTORY-DONE (partitions formatted, seed unpacked, synced): keep a clone of the HDD as the profile's
        factory image, so the next new unit of this profile starts from it in a second instead of a ~15 min factory run"""
        s.meta['factory_done'] = True; s.save()
        tpl = s.hdd_template()
        if not os.path.exists(tpl):
            os.makedirs(os.path.dirname(tpl), exist_ok=True)
            subprocess.run(['cp', '-c', s.hdd, tpl + '.tmp'], check=True); os.replace(tpl + '.tmp', tpl)
        try: os.remove(s.seed)
        except OSError: pass
    def build_seed(s):
        """the profile's HDD seed as one tar (top dirs = mount names under /mnt), padded to 512 B, for the slave disk"""
        sd = s.p['hdd']['seed']; src = os.path.join(ROOT, sd['src']); skip = set(sd['skip'])
        def flt(ti):
            rel = ti.name
            if any(rel == k or rel.startswith(k + '/') for k in skip): return None
            ti.uid = ti.gid = 0; ti.uname = ti.gname = 'root'; return ti
        with tarfile.open(s.seed, 'w', format=tarfile.USTAR_FORMAT) as t:
            for d in sd['dirs']: t.add(os.path.join(src, d), arcname=d, filter=flt)
        n = os.path.getsize(s.seed)
        with open(s.seed, 'ab') as f: f.write(b'\0' * ((-n) % 512 + 512 * 20))
        return os.path.getsize(s.seed)
    # ---- one session ----
    def pick_slot(s):
        pref = s.meta.get('slot')
        order = ([pref] if pref is not None else []) + [k for k in range(SLOTS) if k != pref]
        taken = set()
        if os.path.isdir(UNITS):
            for n in os.listdir(UNITS):
                try: m = json.load(open(os.path.join(UNITS, n, 'unit.json')))
                except (OSError, ValueError): continue
                if n != s.name and pid_alive(m.get('pid')) and m.get('slot') is not None: taken.add(m['slot'])
        for k in order:
            if k in taken: continue
            if all(port_free(p) for p in ports_of(k).values()):
                if not s.ephemeral: s.meta['slot'] = k
                return k
        raise SystemExit('no free host port slot (ports %d..%d busy)' % (PORT_BASE, PORT_BASE + 100 * SLOTS))
    def qemu_args(s, factory=False):
        """QEMU arguments of this unit (NV window, HDD, NIC with the host forwards); call start() first"""
        pt = s.ports
        fw = ','.join('hostfwd=tcp:127.0.0.1:%d-%s:%d' % (pt[k], GUEST_IP, g) for k, g in (('ftp', 21), ('ssh', 22), ('telnet', 23), ('trace', 7331)))
        a = []
        for w, wd in s.p['flash']['windows'].items():
            a += ['-object', 'memory-backend-file,id=%s,size=%d,share=on,mem-path=%s' % (wd['qemu_id'], wd['size'], s.nv[w])]
        a += ['-drive', 'if=ide,index=0,format=raw,file=%s' % s.hdd,
             '-nic', 'user,model=smc91c111,net=169.254.0.0/16,host=%s,dhcpstart=169.254.199.100,%s' % (HOST_IP, fw)]
        if factory: a += ['-drive', 'if=ide,index=1,format=raw,file=%s' % s.seed]
        return a
    # ---- boot snapshots (emu/run/snapshot.py, emu/play-notes/snapshots.md) ----
    def snap_inputs(s):
        """what a pristine unit of this profile looks like before its first boot (part of the snapshot key)"""
        sys.path.insert(0, os.path.join(EMU, 'run')); import snapshot
        fl = s.p['flash']; tpl = s.hdd_template(); st = os.stat(tpl)
        return {'profile': s.meta['profile'], 'profile_json': open(os.path.join(s.p['_dir'], 'profile.json')).read(),
                'flash': {img: snapshot.file_id(os.path.join(ROOT, fl['dir'], img)) for wd in fl['windows'].values() for img, _ in wd['parts']},
                'hdd_factory': [st.st_ino, st.st_size, st.st_mtime_ns], 'factory_done': s.meta['factory_done']}
    def snap_files(s):
        """the unit's disk files captured with a snapshot: NV windows (mmap'ed by QEMU: plain copy), HDD (clone)"""
        return [('nv-%s' % w, p, 'mmap') for w, p in sorted(s.nv.items())] + [('hdd', s.hdd, 'clone')]
    def start(s):
        """claim the unit for this process: port slot, pid, tripwire baseline.  Returns the ports."""
        s._check_not_running()
        s.pristine = bool(s.meta.get('pristine')) and s.meta.get('factory_done') and os.path.exists(s.hdd_template())
        s.meta['pristine'] = False          # this session boots it: from now on its disks are its own
        s.ports = ports_of(s.pick_slot()); s.meta['pid'] = os.getpid(); s.meta['session_start'] = time.time(); s.save()
        for w in s.nv: shutil.copyfile(s.nv[w], s.nv[w][:-4] + '.base')
        sys.path.insert(0, HERE); import guard; s.monitor = guard.Monitor(s)
        user, pw = emu_creds()
        with open(s.target_env, 'w') as f:
            os.chmod(s.target_env, 0o600)
            f.write('# EMULATED unit %s (profile %s), written by emu/unit/unit.py while it runs.  Emulator-only credentials.\n'
                    'CIC_TARGET_KIND=emu\nCIC_HOST=127.0.0.1\nCIC_FTP_PORT=%d\nCIC_SSH_PORT=%d\nCIC_TELNET_PORT=%d\nCIC_TRACE_PORT=%d\n'
                    'CIC_FTP_ADVERTISE=%s\nCIC_USER=%s\nCIC_PASS=%s\nCIC_SSH_KEY=%s\nCIC_KNOWN_HOSTS=%s\nCIC_UNIT_DIR=%s\n'
                    % (s.name, s.meta['profile'], s.ports['ftp'], s.ports['ssh'], s.ports['telnet'], s.ports['trace'], HOST_IP, user, pw,
                       os.path.join(s.dir, 'keys', 'client_ed25519'), os.path.join(s.dir, 'keys', 'known_hosts'), s.dir))
        return s.ports
    def stop(s, console_text=''):
        """end of session: guard report, release the unit"""
        rep = None
        try:
            import guard; s.monitor.stop(); rep = guard.report(s, console_text, s.monitor)
        except Exception as e:
            print('[unit] guard report failed: %s' % e, flush=True)
        s.meta['pid'] = None; s.save()
        try: os.remove(s.target_env)
        except OSError: pass
        if s.ephemeral:
            if rep and rep.get('_path'):          # the unit goes, its guard report stays (next to the ephemeral units)
                keep = os.path.join(os.path.dirname(s.dir), 'guard-%s-%s' % (os.path.basename(s.dir), os.path.basename(rep['_path'])))
                shutil.move(rep['_path'], keep); rep['_path'] = keep; print('[guard] ephemeral unit: report kept at %s' % keep, flush=True)
            shutil.rmtree(s.dir, ignore_errors=True)
        return rep
    def banner(s):
        p = s.ports
        return ('unit %s (profile %s, state %s%s)\n  ftp 127.0.0.1:%d  ssh 127.0.0.1:%d  telnet 127.0.0.1:%d  trace(7331) 127.0.0.1:%d  -> %s\n'
                '  car tools: CIC_TARGET=emu%s <tool>   (target file %s)'
                % (s.name, s.meta['profile'], s.dir, ', EPHEMERAL' if s.ephemeral else '', p['ftp'], p['ssh'], p['telnet'], p['trace'], GUEST_IP,
                   '' if s.name == 'car' else ':' + s.name, s.target_env))

def target_env_path(spec):
    """CIC_TARGET=emu[:NAME] -> the running unit's target.env (or SystemExit with a hint)"""
    name = spec.split(':', 1)[1] if ':' in spec else 'car'
    p = os.path.join(UNITS, name, 'target.env')
    if not os.path.exists(p):           # an ephemeral unit: the newest one of that name
        import glob
        eph = sorted(glob.glob(os.path.join(os.environ.get('TMPDIR', '/tmp'), 'opencode', 'units', glob.escape(name) + '-*-*', 'target.env')), key=os.path.getmtime)
        if eph: p = eph[-1]
    if not os.path.exists(p): raise SystemExit('CIC_TARGET=%s: unit %s is not running (start it: python3 emu/run/cic-play.py --unit %s)' % (spec, name, name))
    return p

def main():
    a = sys.argv[1:] or ['list']
    if a[0] == 'list':
        for n in sorted(os.listdir(UNITS)) if os.path.isdir(UNITS) else []:
            try: m = json.load(open(os.path.join(UNITS, n, 'unit.json')))
            except (OSError, ValueError): continue
            run = pid_alive(m.get('pid')); pt = ports_of(m['slot']) if m.get('slot') is not None else {}
            print('%-10s profile %-8s factory %-5s %s  %s' % (n, m.get('profile'), m.get('factory_done'), 'RUNNING pid %s' % m['pid'] if run else 'off', pt))
    elif a[0] == 'target':
        print(target_env_path('emu:' + (a[1] if len(a) > 1 else 'car')))
    elif a[0] == 'report':
        import guard; print(open(guard.last_report(os.path.join(UNITS, a[1]))).read())

if __name__ == '__main__':
    main()
