"""Acceptance tests.  Each test module drives the emulator only through the control client and the unit API; `cic test` runs them.

REGISTRY: name -> (module, function, kind).  kind: boot tests run first and save the snapshots the others start from; phone tests need the
phone (`cic test --phone`)."""
import importlib

REGISTRY = {
    'boot': ('boot', 'run', 'boot'),
    'boot-installer': ('boot', 'run', 'boot'),
    'boot-naa': ('boot', 'run', 'boot'),
    'installer': ('external', 'run_installer', 'test'),       # longest first: this is the run order
    'guard': ('external', 'run_guard', 'test'),
    'naa-conf': ('naa', 'run_conf', 'test'),
    'naa-ui': ('naa', 'run_ui', 'test'),
    'nav': ('nav', 'run', 'test'),
    'settings': ('settings', 'run', 'test'),
    'mirror': ('mirror', 'run', 'test'),
    'watchdog': ('watchdog', 'run', 'test'),
    'displayoff': ('displayoff', 'run', 'test'),
    'accept': ('accept', 'run', 'test'),
    'naa-route': ('naa', 'run_route', 'test'),
    'input': ('input', 'run', 'test'),
    'naa': ('naa', 'run_naa', 'phone'),
    'aa': ('aa', 'run', 'phone'),
    'aa-cpu': ('naa', 'run_aacpu', 'phone'),
}


def load(name: str):
    """the test function of a registered test"""
    mod, fn, _ = REGISTRY[name]
    return getattr(importlib.import_module('.' + mod, __name__), fn)
