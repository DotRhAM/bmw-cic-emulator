"""The `cic` command line: argument parsing and help text only; the work is in the other modules."""
import json
import subprocess
from enum import Enum
from typing import Annotated, Optional

import typer

import paths

app = typer.Typer(help='Run, control and test the CIC head-unit emulator.', no_args_is_help=True, add_completion=False, rich_markup_mode=None)
ctl_app = typer.Typer(help='Control a running unit through its control socket.', no_args_is_help=True)
unit_app = typer.Typer(help='Emulated cars: a profile plus its state on disk.', no_args_is_help=True)
image_app = typer.Typer(help='Boot images for the emulator.', no_args_is_help=True)
qemu_app = typer.Typer(help='The patched QEMU the emulator runs on.', no_args_is_help=True)
snap_app = typer.Typer(help='Boot snapshots: save the HMI-ready state, restore it in seconds.', no_args_is_help=True)
app.add_typer(ctl_app, name='ctl')
app.add_typer(unit_app, name='unit')
app.add_typer(image_app, name='image')
app.add_typer(qemu_app, name='qemu')
app.add_typer(snap_app, name='snapshot')


class AppName(str, Enum):
    naa = 'naa'
    mirror = 'mirror'


class SnapMode(str, Enum):
    auto = 'auto'
    off = 'off'
    refresh = 'refresh'


class Watchdog(str, Enum):
    car = 'car'
    off = 'off'


class ImageName(str, Enum):
    all = 'all'
    unit = 'unit'
    naa = 'naa'
    mirror = 'mirror'
    plain = 'plain'


@app.command()
def run(
    unit: Annotated[str, typer.Argument(help='unit to start (created when new)')] = 'car',
    profile: Annotated[str, typer.Option(help='profile of a new unit')] = paths.DEFAULT_PROFILE,
    headless: Annotated[bool, typer.Option('--headless', help='no window (drive it with `cic ctl`)')] = False,
    app_: Annotated[Optional[AppName], typer.Option('--app', help='boot with this feature: naa (the app platform + native AA) or mirror')] = None,
    naa_conf: Annotated[Optional[str], typer.Option(help='naa.conf lines to apply (with --app naa)')] = None,
    mirror: Annotated[str, typer.Option(help='recorded source(s) or "car" (with --app mirror)')] = '',
    fresh: Annotated[bool, typer.Option('--fresh', help='wipe the unit first (factory state)')] = False,
    snapshot: Annotated[SnapMode, typer.Option(help='boot snapshot: auto, off or refresh')] = SnapMode.auto,
    watchdog: Annotated[Watchdog, typer.Option(help='HMI watchdog model: car or off')] = Watchdog.car,
    ephemeral: Annotated[bool, typer.Option('--ephemeral', hidden=True)] = False,
    out: Annotated[Optional[str], typer.Option('--out', hidden=True)] = None,
    image: Annotated[Optional[str], typer.Option('--image', hidden=True)] = None,
):
    """Start a unit (window and keyboard, or --headless).

    Keys in the window: arrows pad, Enter press, Q/E rotate, 1-7 MENU BACK OPTION RADIO CD NAV TEL, F12 quit.
    """
    from . import session
    code = session.run(unit, profile, headless, app_.value if app_ else None, naa_conf, mirror, fresh, snapshot.value, watchdog.value, ephemeral, out, image)
    raise typer.Exit(code)


# ---- cic ctl ----
@ctl_app.callback()
def ctl_main(ctx: typer.Context, unit: Annotated[str, typer.Option('--unit', help='running unit to control')] = 'car'):
    ctx.obj = unit


def _ctl(ctx: typer.Context, line: str, timeout: float | None = 900):
    from . import control
    r = control.Client.for_unit(ctx.obj).send(line, timeout)
    print(r)
    if r.startswith('ERR'):
        raise typer.Exit(1)


@ctl_app.command()
def key(ctx: typer.Context, names: Annotated[list[str], typer.Argument(help='enter MENU BACK OPTION RADIO CD NAV TEL up right down left esc quit')],
        hold: Annotated[Optional[float], typer.Option('--hold', help='hold the key this many seconds')] = None):
    """Tap one or more keys (or hold one)."""
    _ctl(ctx, ('hold %s %s' % (names[0], hold)) if hold is not None else 'key ' + ' '.join(names))


@ctl_app.command()
def rot(ctx: typer.Context, n: Annotated[int, typer.Argument(help='detents: + clockwise, - counter-clockwise')]):
    """Turn the knob."""
    _ctl(ctx, 'rot %d' % n)


@ctl_app.command()
def shot(ctx: typer.Context, name: Annotated[str, typer.Argument(help='file name stem')] = 'shot'):
    """Take a screenshot; prints the .png path."""
    _ctl(ctx, 'shot ' + name)


@ctl_app.command()
def sh(ctx: typer.Context, command: Annotated[list[str], typer.Argument(help='shell command')],
       no_wait: Annotated[bool, typer.Option('--no-wait', help='type it and return at once')] = False):
    """Run a guest shell command and print its output."""
    _ctl(ctx, ('sh-nowait ' if no_wait else 'sh ') + ' '.join(command))


@ctl_app.command()
def logs(ctx: typer.Context, which: Annotated[str, typer.Argument(help='console, mtp, naa or apps (the platform supervisor)')] = 'console',
         n: Annotated[int, typer.Option('-n', help='last N lines')] = 40):
    """Show the console, fake-mtp, native-AA or platform supervisor log."""
    _ctl(ctx, 'logs %s %d' % (which, n))


@ctl_app.command('wait-line')
def wait_line(ctx: typer.Context, pattern: Annotated[str, typer.Argument(help='text of the console line')],
              secs: Annotated[float, typer.Option('--secs', help='give up after this many seconds')] = 60):
    """Wait for a console line containing PATTERN; prints it."""
    _ctl(ctx, 'wait-line %s 0 %s' % (secs, pattern), secs + 30)


@ctl_app.command('wait-quiet')
def wait_quiet(ctx: typer.Context, secs: Annotated[float, typer.Argument(help='quiet time')] = 4):
    """Wait until the screen stops changing."""
    _ctl(ctx, 'wait-quiet %s' % secs)


@ctl_app.command()
def inj(ctx: typer.Context, line: Annotated[list[str], typer.Argument(help="fake-mtp inject line, e.g. 'rot 1', 'click', 'hex 00 0D ...'")]):
    """Inject one fake-mtp line (a MOST telegram) into the HMI."""
    _ctl(ctx, 'inj ' + ' '.join(line))


@ctl_app.command()
def reset(ctx: typer.Context):
    """Reboot the unit (IOC reset); the disks keep their state."""
    _ctl(ctx, 'reset')


@ctl_app.command()
def status(ctx: typer.Context):
    """Show readiness, unit, ports, boot timings and snapshot facts."""
    from . import control
    print(json.dumps(control.Client.for_unit(ctx.obj).status(), indent=1))


@ctl_app.command()
def quit(ctx: typer.Context):
    """End the emulator."""
    _ctl(ctx, 'quit')


# ---- cic unit ----
@unit_app.command('list')
def unit_list():
    """List units, their profile, ports and whether they run."""
    from . import unit
    for u in unit.list_units():
        print('%-12s profile %-8s factory %-5s %s  %s' % (u['name'], u['profile'], u['factory_done'], 'RUNNING pid %s' % u['pid'] if u['running'] else 'off', u['ports']))


@unit_app.command('create')
def unit_create(name: Annotated[str, typer.Argument(help='unit name')], profile: Annotated[str, typer.Option(help='profile')] = paths.DEFAULT_PROFILE):
    """Create a unit in the factory state of its profile."""
    from . import unit
    u = unit.create(name, profile)
    print('created unit %s (profile %s) in %s' % (name, profile, u.dir))


@unit_app.command('info')
def unit_info(name: Annotated[str, typer.Argument(help='unit name')]):
    """Show a unit's profile, state, ports and last guard report."""
    from . import unit
    print(json.dumps(unit.info(name), indent=1))


@unit_app.command('reset')
def unit_reset(name: Annotated[str, typer.Argument(help='unit name')]):
    """Return a unit to the factory state of its profile."""
    from . import unit
    unit.reset(name)
    print('unit %s reset to the factory state' % name)


@unit_app.command('delete')
def unit_delete(name: Annotated[str, typer.Argument(help='unit name')]):
    """Delete a unit and everything it stored."""
    from . import unit
    unit.delete(name)
    print('unit %s deleted' % name)


# ---- cic image / qemu ----
@image_app.command('build')
def image_build(target: Annotated[ImageName, typer.Argument(help='image to build; all also builds the guest binaries')] = ImageName.all):
    """Build boot images from the tracked sources plus your local firmware inputs."""
    script = ['sh', paths.EMULATOR + '/build-all.sh'] if target == ImageName.all else ['sh', '%s/mkimg-%s.sh' % (paths.IMAGE_BUILDER, target.value)]
    raise typer.Exit(subprocess.run(script).returncode)


@qemu_app.command('build')
def qemu_build():
    """Fetch, patch and build QEMU."""
    raise typer.Exit(subprocess.run(['sh', paths.EMULATOR + '/qemu/build.sh']).returncode)


# ---- cic snapshot ----
@snap_app.command('list')
def snap_list():
    """List stored snapshots."""
    from . import snapshot
    for e in snapshot.entries():
        print('%-34s %-6s %6.1f GB  %s' % (e['name'], e['kind'], e['bytes'] / 2**30, e['created']))


@snap_app.command('prune')
def snap_prune():
    """Drop the oldest snapshots over the count and size caps."""
    from . import snapshot
    snapshot.prune()
    print('%d snapshots kept' % len(snapshot.entries()))


@snap_app.command('clear')
def snap_clear():
    """Remove every snapshot."""
    from . import snapshot
    print('%d snapshots removed' % snapshot.clear())


# ---- cic mirror ----
@app.command(context_settings={'allow_extra_args': True, 'ignore_unknown_options': True, 'help_option_names': []})
def mirror(ctx: typer.Context):
    """Shadow-mode bridge: replay recorded car data, tap the car read-only, report a session, selftest (`cic mirror --help`)."""
    from .features import mirror_bridge
    raise typer.Exit(mirror_bridge.main(ctx.args))


# ---- cic test ----
@app.command()
def test(
    names: Annotated[Optional[list[str]], typer.Argument(help='tests to run (default: all that need no phone)')] = None,
    jobs: Annotated[int, typer.Option(help='tests at once')] = 4,
    phone: Annotated[bool, typer.Option('--phone', help='include the tests that need the phone (naa)')] = False,
    keep: Annotated[bool, typer.Option('--keep', help='keep the units of the tests')] = False,
    mode: Annotated[Optional[str], typer.Option(help='watchdog test mode: kill, suspend or idle')] = None,
):
    """Run the acceptance tests.

    Boot tests first (they save the snapshots), then the rest in parallel. Results in var/runs/suite/<time>/.
    """
    from . import suite
    raise typer.Exit(suite.run(names or [], jobs, phone, keep, mode))


if __name__ == '__main__':
    app()
