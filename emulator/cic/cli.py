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
shadow_app = typer.Typer(help='Shadow mode sessions (cic run --shadow records them).', no_args_is_help=True)
usb_app = typer.Typer(help='The USB dump stick, the FALLBACK when ssh (cic firmware import) is not possible: the car stores and runs the stick script from /mnt/HBpersistence (a flash write by the car).', no_args_is_help=True)
fw_app = typer.Typer(help='Firmware: profiles made from a dump of your car.', no_args_is_help=True)
app.add_typer(ctl_app, name='ctl')
app.add_typer(usb_app, name='usb')
app.add_typer(fw_app, name='firmware')
app.add_typer(unit_app, name='unit')
app.add_typer(image_app, name='image')
app.add_typer(qemu_app, name='qemu')
app.add_typer(snap_app, name='snapshot')
app.add_typer(shadow_app, name='shadow')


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
    apps = 'apps'
    shadow = 'shadow'
    plain = 'plain'


@app.command()
def run(
    unit: Annotated[str, typer.Argument(help='unit to start (created when new)')] = 'car',
    profile: Annotated[str, typer.Option(help='profile of a new unit')] = paths.DEFAULT_PROFILE,
    headless: Annotated[bool, typer.Option('--headless', help='no window (drive it with `cic ctl`)')] = False,
    enable_apps: Annotated[bool, typer.Option('--enable-apps', help='the app platform, every app of car/apps and sshd (default: the stock car)')] = False,
    aa_conf: Annotated[Optional[str], typer.Option(metavar='FILE', help='a file of naa.conf lines for the aa app at this boot, appended to its naa.conf (with --enable-apps); e.g. one line "screen = native"')] = None,
    shadow: Annotated[str, typer.Option(help='shadow mode: "car" (read-only live tap) or recorded source(s), comma-separated')] = '',
    fresh: Annotated[bool, typer.Option('--fresh', help='wipe the unit first (factory state)')] = False,
    snapshot: Annotated[SnapMode, typer.Option(help='boot snapshot: auto, off or refresh')] = SnapMode.auto,
    watchdog: Annotated[Watchdog, typer.Option(help='HMI watchdog model: car (a dead or hung HmiMain resets the unit) or off (never resets; the car\'s own NO_HMI_WATCHDOG flag is modelled by creating /dev/shmem/NO_HMI_WATCHDOG in the guest)')] = Watchdog.car,
    ephemeral: Annotated[bool, typer.Option('--ephemeral', hidden=True)] = False,
    out: Annotated[Optional[str], typer.Option('--out', hidden=True)] = None,
    image: Annotated[Optional[str], typer.Option('--image', hidden=True)] = None,
):
    """Start a unit (window and keyboard, or --headless): the stock car, or with --enable-apps the app platform.

    Keys in the window: arrows pad, Enter press, Q/E or ,/. rotate, Space/Ctrl fire (Doom), Esc long press, Backspace/Delete BACK held
    long, 1-7 MENU BACK OPTION RADIO CD NAV TEL, F12 quit.
    """
    from . import session
    code = session.run(unit, profile, headless, enable_apps, aa_conf, shadow, fresh, snapshot.value, watchdog.value, ephemeral, out, image)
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
def logs(ctx: typer.Context, which: Annotated[str, typer.Argument(help='console, mtp, aa or apps (the platform supervisor)')] = 'console',
         n: Annotated[int, typer.Option('-n', help='last N lines')] = 40):
    """Show the console, fake-mtp, Android Auto app or platform supervisor log."""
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
def image_build(target: Annotated[ImageName, typer.Argument(help='image to build; all also builds the guest binaries')] = ImageName.all,
                profile: Annotated[Optional[str], typer.Option(help='profile of the unit or apps image (an imported one: cic firmware list)')] = None):
    """Build boot images from the tracked sources plus your local firmware inputs."""
    if profile and target not in (ImageName.unit, ImageName.apps):
        raise SystemExit('--profile applies to the unit and apps images')
    if target == ImageName.all:
        script = ['sh', paths.EMULATOR + '/build-all.sh']
    elif target == ImageName.apps:
        script = ['sh', paths.IMAGE_BUILDER + '/mkimg-unit.sh', '--apps'] + ([profile] if profile else [])
    elif target == ImageName.unit:
        script = ['sh', paths.IMAGE_BUILDER + '/mkimg-unit.sh'] + ([profile] if profile else [])
    else:
        script = ['sh', '%s/mkimg-%s.sh' % (paths.IMAGE_BUILDER, target.value)]
    raise typer.Exit(subprocess.run(script).returncode)


@qemu_app.command('build')
def qemu_build():
    """Fetch, patch and build QEMU."""
    raise typer.Exit(subprocess.run(['sh', paths.EMULATOR + '/qemu/build.sh']).returncode)


# ---- cic usb ----
ACCEPT = typer.Option('--accept-fs0p5-write', help='acknowledge that the car\'s USB mechanism stores the script on its flash (fs0p5)')


@usb_app.command('prepare')
def usb_prepare(stick: Annotated[str, typer.Argument(help='the stick: a FAT32 volume such as /Volumes/NAME')],
                force_dir: Annotated[bool, typer.Option('--force-dir', help='write to any directory (a test directory), not only a mounted volume')] = False,
                accept: Annotated[bool, ACCEPT] = False):
    """Write the dump script (encoded as the copie_scr.sh the car runs) onto a stick and verify it.  Fallback only: prefer `cic firmware import` over ssh."""
    from . import usb
    usb.require_ack(accept)
    usb.prepare(stick, force_dir)


@usb_app.command('import')
def usb_import(stick: Annotated[str, typer.Argument(help='the stick the car wrote its dump to (or the directory holding CICDUMP/)')],
               name: Annotated[Optional[str], typer.Option('--name', help='profile name (default usb-<date>)')] = None,
               force: Annotated[bool, typer.Option('--force', help='replace an existing profile of that name')] = False):
    """Read a dump from the stick, verify it holds what the emulator needs and make the profile firmware/local/NAME."""
    import time
    from . import usb
    usb.import_stick(stick, name or time.strftime('usb-%Y%m%d'), force=force)


@usb_app.command('zip')
def usb_zip(out: Annotated[str, typer.Argument(help='zip file to write')], accept: Annotated[bool, ACCEPT] = False):
    """Write the release stick zip: the files `prepare` writes, byte for byte, to unzip onto a FAT32 stick.  Fallback only."""
    from . import usb
    usb.require_ack(accept)
    usb.zip_to(out)


# ---- cic firmware ----
@fw_app.command('import')
def firmware_import(name: Annotated[Optional[str], typer.Option('--name', help='profile name (default car-<date>)')] = None,
                    target: Annotated[Optional[str], typer.Option(help='where to read: car (default; CIC_TARGET) or emu[:NAME], an emulated unit')] = None,
                    dump_only: Annotated[Optional[str], typer.Option('--dump-only', help='only pull the dump into this directory, make no profile')] = None,
                    force: Annotated[bool, typer.Option('--force', help='replace an existing profile of that name')] = False):
    """Pull the firmware the emulator needs over ssh (read-only, through the guard) and make the profile firmware/local/NAME."""
    import tempfile
    import time
    from . import firmware
    name = name or time.strftime('car-%Y%m%d')
    dump = dump_only or tempfile.mkdtemp(prefix='cic-dump-')
    problems = firmware.pull_ssh(dump, target)
    if problems:
        print('the unit did not give everything:\n  ' + '\n  '.join(problems))
    if dump_only:
        raise typer.Exit(1 if problems else 0)
    try:
        firmware.import_dump(dump, name, force=force)
    finally:
        import shutil
        shutil.rmtree(dump, ignore_errors=True)


@fw_app.command('scrub')
def firmware_scrub(out: Annotated[str, typer.Option('--out', help='output directory (a dump-shaped example set; replaced if it is an earlier scrub output)')] = 'var/release/f13-us',
                   import_as: Annotated[Optional[str], typer.Option('--import', help='also make the profile firmware/local/NAME of it')] = None,
                   force: Annotated[bool, typer.Option('--force', help='with --import: replace an existing profile of that name')] = False):
    """Make an EXAMPLE CAR from the default profile's inputs: the owner's personal data (contacts, phones, radio stations, media,
    navigation, caches) replaced by made-up values of the same shape, checked against a denylist of the owner's own values (in memory
    only; the report shows categories and counts).  Reads the owner's dump, never writes it."""
    import os
    from . import firmware, scrub
    out = os.path.join(paths.ROOT, out) if not os.path.isabs(out) else out
    rec = scrub.build(out)
    print(json.dumps({k: rec[k] for k in ('denylist', 'scan', 'size_bytes')}, indent=1))
    if import_as:
        firmware.import_dump(out, import_as, force=force)


@fw_app.command('list')
def firmware_list():
    """List the profiles (tracked and imported) and whether their firmware inputs are all there."""
    from . import firmware
    for p in firmware.profiles():
        print('%-14s %-8s %s' % (p['name'], p['kind'], 'ready' if p['ready'] else 'missing %d input(s), e.g. %s' % (len(p['missing']), p['missing'][0])))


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


# ---- cic shadow ----
@shadow_app.command('report')
def shadow_report(session: Annotated[str, typer.Argument(help='recorded session file (*.mirror)')],
                  json_out: Annotated[Optional[str], typer.Option('--json', help='also write the report as JSON here')] = None):
    """Decode a recorded session: car state, controller and ch2/ch4 traffic, the fake values it would replace."""
    import os
    from .features import shadow_bridge
    if not os.path.isfile(session):
        raise SystemExit('no session file %s' % session)
    raise typer.Exit(shadow_bridge.report_session(session, json_out or ''))


# ---- cic test ----
def _test_names() -> list[str]:
    from .tests import REGISTRY
    return list(REGISTRY)


@app.command()
def test(
    names: Annotated[Optional[list[str]], typer.Argument(help='tests to run (default: all that need no phone): ' + ', '.join(_test_names()))] = None,
    jobs: Annotated[int, typer.Option(help='tests at once')] = 4,
    phone: Annotated[bool, typer.Option('--phone', help='include the tests that need the phone (aa)')] = False,
    keep: Annotated[bool, typer.Option('--keep', help='keep the units of the tests')] = False,
    mode: Annotated[Optional[str], typer.Option(help='watchdog test mode: kill (default), suspend, idle, crash or late')] = None,
):
    """Run the acceptance tests.

    Boot tests first (they save the snapshots), then the rest in parallel. Results in var/runs/suite/<time>/.
    """
    from . import suite
    raise typer.Exit(suite.run(names or [], jobs, phone, keep, mode))


if __name__ == '__main__':
    app()
