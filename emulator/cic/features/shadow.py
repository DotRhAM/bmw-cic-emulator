"""Shadow mode (`cic run --shadow car|SRC`): the HMI is fed the real car's MOST state and controller events, live (a read-only tap on
the car over ssh) or from recorded files, and the session is recorded.  Nothing but the apps' read requests to the engine
(emulator/cic/features/engine.py, with --enable-apps) is ever sent toward the car.  The bridge itself is
emulator/cic/features/shadow_bridge.py."""
import os
import time

import paths

from ..config import cfg


def module():
    """emulator/cic/features/shadow_bridge.py (the bridge, replay and car tap)"""
    from . import shadow_bridge
    return shadow_bridge


def session(source: str, out: str | None = None, apps: bool = False):
    """a shadow-mode session for `source` ("car" or comma-separated recorded sources, prime:FILE with either); its host pipe is added to QEMU with qemu_args()"""
    m = cfg.shadow
    out = out or os.path.join(paths.RUNS, 'shadow-sessions', time.strftime('%Y%m%dT%H%M%S') + '-%s.mirror' % ('car' if 'car' in source.split(',') else 'replay'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    s = module().Session(source, port=m.port, out=out, knob=m.knob, speed=m.speed, seconds=m.seconds, trace=m.trace)
    if apps:
        from . import engine
        s.engine = engine.for_session(source, out, m.engine)
    return s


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
