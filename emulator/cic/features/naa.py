"""Native Android Auto: the settings file (naa.conf) staged into the guest before boot, and the logs pulled out afterwards.

`cic run --app naa --naa-conf FILE` types the active lines of FILE into /dev/shmem/naa.conf.host before /etc/cic.sh runs; the guest
script writes the app's naa.conf (/mnt/hbuser/cicapps/apps/naa) as the image's commented default plus those lines (the last value of a
key wins).  Only active
lines are typed (comments stripped): the serial console types about 80 characters a second."""
import os
import re

import paths

DEFAULT = os.path.join(paths.CAR_NAA, 'naa.conf')
HOST_FILE = '/dev/shmem/naa.conf.host'
APP_DIR = '/mnt/hbuser/cicapps/apps/naa'                       # the app's directory on the unit (platform layout)
SCREENS = ('normal', 'centred', 'left', 'right', 'stretched', 'full', 'native')


def active_lines(path: str) -> list[str]:
    """key = value lines of a naa.conf, comments and blank lines dropped"""
    out = []
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.split('#', 1)[0].strip()
            if line:
                out.append(line)
    return out


def lines_for(conf: str | None, extra: list[str] | None = None) -> list[str] | None:
    """the lines to stage for this run (None: stage nothing, the app keeps the image's default naa.conf)"""
    if not conf and not extra:
        return None
    return (active_lines(conf) if conf else []) + list(extra or [])


def value(lines: list[str] | None, key: str, default: str) -> str:
    """the value naad will use for a key: the last line wins; an invalid screen value means the default"""
    v = default
    for line in active_lines(DEFAULT) + list(lines or []):
        k, sep, x = line.partition('=')
        if sep and k.strip().lower() == key:
            v = x.strip().lower()
    if key == 'screen' and v not in SCREENS:
        v = default
    return v


def stage_cmds(lines: list[str], label: str) -> list[str]:
    """guest shell lines that write HOST_FILE (single-quoted echo; a line with a quote is dropped and reported)"""
    cmds = ["echo '# ---- set by cic (%s): these lines override the defaults above ----' > %s" % (re.sub(r'[^\w./ -]', '_', label), HOST_FILE)]
    for line in lines:
        if "'" in line or '\\' in line:
            print('[cic] naa.conf line skipped (quote/backslash): %s' % line, flush=True)
            continue
        cmds.append("echo '%s' >> %s" % (line, HOST_FILE))
    return cmds


def pull_logs(guest, dest: str, secs: int = 300) -> list[str]:
    """copy the app's logs/* from the running guest to dest (over the serial console); returns the host paths"""
    names = [n for n in guest.gsh('/bin/ls %s/logs 2>/dev/null' % APP_DIR, 60).split() if re.match(r'^[\w.-]+\.log$', n)]
    got = []
    for n in names:
        text = guest.gsh('/bin/cat %s/logs/%s' % (APP_DIR, n), secs)
        os.makedirs(dest, exist_ok=True)
        p = os.path.join(dest, n)
        body = [l for l in text.replace('\r\n', '\n').replace('\r', '\n').split('\n') if 'echo GSH' not in l]   # the wrapped command echo
        while body and not body[0].strip():
            body.pop(0)
        with open(p, 'w') as f:
            f.write('\n'.join(body))
        got.append(p)
    return got
