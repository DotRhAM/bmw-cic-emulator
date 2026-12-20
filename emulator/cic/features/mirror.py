"""Shadow mode: the HMI is fed the real car's MOST state and controller events, live (a read-only tap on the car over ssh) or from
recorded files.  Nothing is ever sent toward the car.  The bridge itself is emu/mirror/mirror.py."""
import importlib.util
import os
import sys
import time

import paths

from ..config import cfg


def module():
    """emu/mirror/mirror.py (the bridge, replay and car tap)"""
    if 'cicmirror' not in sys.modules:
        sp = importlib.util.spec_from_file_location('cicmirror', os.path.join(paths.EMU_MIRROR, 'mirror.py'))
        m = importlib.util.module_from_spec(sp)
        sys.modules['cicmirror'] = m
        sp.loader.exec_module(m)
    return sys.modules['cicmirror']


def session(source: str, out: str | None = None):
    """a shadow-mode session for `source` ("car" or comma-separated recorded sources); its host pipe is added to QEMU with qemu_args()"""
    m = cfg.mirror
    out = out or os.path.join(paths.RUNS, 'mirror-sessions', time.strftime('%Y%m%dT%H%M%S') + '-%s.mirror' % ('car' if source == 'car' else 'replay'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    return module().Session(source, port=m.port, out=out, knob=m.knob, speed=m.speed, seconds=m.seconds, trace=m.trace)


def guest_cmd() -> str:
    """console line that starts the guest end of the host pipe before /etc/cic.sh"""
    return module().GUEST_CMD


def source_ids(spec: str) -> list:
    """(source, content id) of every recorded file, part of the snapshot key"""
    from .. import snapshot
    ids = []
    for it in [x for x in (spec or '').split(',') if x]:
        path = it.split(':', 1)[-1].split('@', 1)[0]
        ids.append((it, snapshot.file_id(path) if os.path.isfile(path) else None))
    return ids
