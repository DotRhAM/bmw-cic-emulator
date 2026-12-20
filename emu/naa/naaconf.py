"""emu/naa/naaconf.py -- host side of native AA's settings file (emu/naa/naa.conf, emu/naa-notes/native-aa-design.md "Configuration"),
used by emulator/runner/cic-play.py:

  --naa-conf FILE   the active lines of FILE are typed into the guest (/dev/shmem/naa.conf.host) before /etc/cic.sh runs (CIC_NAA=1); the
                    script writes /mnt/hbuser/naa/naa.conf = the image's commented default + those lines (the last value of a key wins)
  --naa-mode MODE   shorthand: one more line "screen = MODE" after them
  logs              pull_logs(): /mnt/hbuser/naa/logs/* -> a host directory (cic-play does it when a --naa run ends)

Only the active lines are typed (comments stripped): the serial console types ~80 characters a second."""
import os, re

DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'naa.conf')
HOST_FILE = '/dev/shmem/naa.conf.host'
SCREENS = ('normal', 'centred', 'left', 'right', 'stretched', 'full', 'native')


def active_lines(path):
    """key = value lines of a naa.conf (comments and blank lines dropped), as written"""
    out = []
    for l in open(path, encoding='utf-8', errors='replace'):
        l = l.split('#', 1)[0].strip()
        if l: out.append(l)
    return out


def lines_for(a):
    """the lines cic-play stages for this run (None = stage nothing: the unit keeps its own naa.conf or gets the default)"""
    conf, mode, extra = getattr(a, 'naa_conf', None), getattr(a, 'naa_mode', None), list(getattr(a, 'naa_extra', []) or [])
    if not conf and not mode and not extra: return None
    lines = active_lines(conf) if conf else []
    if mode: lines.append('screen = %s' % mode)
    return lines + extra


def value(lines, key, default):
    """the value naad will use for key: the last line wins; an invalid screen value means the default (as naad)"""
    v = default
    for l in active_lines(DEFAULT) + list(lines or []):
        k, sep, x = l.partition('=')
        if sep and k.strip().lower() == key: v = x.strip().lower()
    if key == 'screen' and v not in SCREENS: v = default
    return v


def stage_cmds(lines, label):
    """guest shell lines that write HOST_FILE (single-quoted echo; a line with a quote is dropped and reported)"""
    cmds = ["echo '# ---- set by cic-play (%s): these lines override the defaults above ----' > %s"
            % (re.sub(r'[^\w./ -]', '_', label), HOST_FILE)]
    for l in lines:
        if "'" in l or '\\' in l:
            print('[cic-play] naa.conf line skipped (quote/backslash): %s' % l, flush=True); continue
        cmds.append("echo '%s' >> %s" % (l, HOST_FILE))
    return cmds


def pull_logs(emu, dest, secs=300):
    """copy /mnt/hbuser/naa/logs/* from the running guest to dest (over the serial console); returns the host paths"""
    names = [n for n in emu.gsh('/bin/ls /mnt/hbuser/naa/logs 2>/dev/null', 60).split() if re.match(r'^[\w.-]+\.log$', n)]
    got = []
    for n in names:
        t = emu.gsh('/bin/cat /mnt/hbuser/naa/logs/%s' % n, secs)
        os.makedirs(dest, exist_ok=True); p = os.path.join(dest, n)
        body = [l for l in t.replace('\r\n', '\n').replace('\r', '\n').split('\n') if 'echo GSH' not in l]   # (wrapped command echo)
        while body and not body[0].strip(): body.pop(0)
        open(p, 'w').write('\n'.join(body)); got.append(p)
    return got
