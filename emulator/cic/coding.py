#!/usr/bin/env python3
"""Decode CIC coding by feature name.

Coding is NOT a firmware image: it is configuration the HMI reads at boot from six Cod_Master files (HMI, ExBox,
Audio_System, Telefon_Telematik_Online, System_Adjustment, APIX), served on the car by /dev/eeprom and in the emulator
by fake-eeprom.  This module turns those bytes into named feature values using HmiMain's OWN static feature table
(firmware/tools/cafd/params-f9-006-008-004.json: 630 features, each with block, first-byte offset, mask and value
aliases).  Placement is HmiMain's rule, proven from disassembly (coding-review G1/G3):

    value = (file[block][offset] & mask) >> ctz(mask)

Pure and read-only: nothing here touches a car.  car.coding_read() reads the live files over the existing FTP transport
(class READ-ONLY, as car.py already does for REMOTE_HMI); this module only interprets the bytes.
"""
import json
import os

import paths

MODEL = os.path.join(paths.FW_TOOLS, 'cafd', 'params-f9-006-008-004.json')
MORE = os.path.join(paths.FW_TOOLS, 'cafd', 'params-codingtool.json')      # 14 features only the car's codingtool knows
# The feature blocks HmiMain reads.  APIX_CID is HmiMain's open name; the car ships APIX, not APIX_CID (coding-review G4).
BLOCKS = ('HMI', 'ExBox', 'Audio_System', 'Telefon_Telematik_Online', 'System_Adjustment', 'APIX')

# Features longer than the one byte our model describes: their bytes (BMW's table in the car's codingtool, CODING-WRITE-PATH.md 2.1).  Only
# their length is shown and they cannot be set.
LONG = {'AUDIO_SIGNAL_ROUTING': 16, 'MODELL': 4, 'DIM_CURVE_X1': 2, 'DIM_CURVE_X2': 2, 'DIM_CURVE_X3': 2, 'DIM_CURVE_Y1': 2,
        'DIM_CURVE_Y2': 2, 'DIM_CURVE_Y3': 2, 'DIM_FILT_CHANGE_SENS': 2, 'TEMP_THRESHOLD1': 2, 'TEMP_THRESHOLD2': 2, 'TEMP_THRESHOLD3': 2, 'TEMP_THRESHOLD4': 2}


def ctz(m: int) -> int:
    """count trailing zero bits: the shift a mask applies"""
    n = 0
    while m and not m & 1:
        m >>= 1
        n += 1
    return n


def load_model() -> list[dict]:
    """every codable feature, from HmiMain's table and codingtool's, in file order (block, then first byte, then mask).  A setting it has no name for
    ('-') is "aktiv": all 402 of them have that name in the car's codingtool"""
    feats = [f for p in (MODEL, MORE) for f in json.load(open(p))['features'] if f.get('block') in BLOCKS]
    for f in feats:
        f['values'] = [dict(v, alias='aktiv' if v['alias'] == '-' else v['alias']) for v in f['values']]
    return sorted(feats, key=lambda f: (BLOCKS.index(f['block']), f['offset'], f['mask']))


def read_dir(path: str) -> dict:
    """{block: bytes} for the Cod_Master files present in a directory; a block whose file is absent is left out"""
    out = {}
    for b in BLOCKS:
        p = os.path.join(path, b)
        if os.path.isfile(p):
            out[b] = open(p, 'rb').read()
    if not out:
        raise SystemExit('%s holds no Cod_Master files (%s)' % (path, ', '.join(BLOCKS)))
    return out


def decode(files: dict, model: list[dict] | None = None) -> list[dict]:
    """value and alias of every feature whose block file is present.  alias is None when no alias matches the raw value
    (a value not in the table: the caller shows the raw number)."""
    model = model or load_model()
    rows = []
    for f in model:
        blk = files.get(f['block'])
        if blk is None or f['offset'] >= len(blk):
            continue
        val = (blk[f['offset']] & f['mask']) >> ctz(f['mask'])
        alias = next((v['alias'] for v in f['values'] if v['value'] == val), None)
        if f['name'] in LONG:
            val, alias = blk[f['offset']:f['offset'] + LONG[f['name']]], None      # bytes, not a number
        rows.append({'block': f['block'], 'name': f['name'], 'offset': f['offset'], 'mask': f['mask'],
                     'value': val, 'alias': alias})
    return rows


def resolve(f: dict, token) -> int:
    """the numeric value a feature should hold for TOKEN: an int (or a digit string) is taken as the raw value; any other string is
    matched against the feature's aliases.  Raises SystemExit (a clear message) when the alias is unknown or the value does not fit
    the mask.  The inverse of decode()'s value = (byte & mask) >> ctz(mask): the value must fit in the mask's width."""
    if f['name'] in LONG:
        raise SystemExit('%s is %d bytes long: only features of one byte can be set' % (f['name'], LONG[f['name']]))
    if isinstance(token, str) and not token.lstrip('-').isdigit():
        val = next((v['value'] for v in f['values'] if v['alias'] == token), None)
        if val is None:
            raise SystemExit('%s has no setting %r; its settings are: %s'
                             % (f['name'], token, ', '.join('%s (%d)' % (v['alias'], v['value']) for v in f['values']) or 'none named'))
    else:
        val = int(token)
    top = f['mask'] >> ctz(f['mask'])                 # the largest value the mask can hold
    if val < 0 or val > top:
        raise SystemExit('%s = %d does not fit mask 0x%02x (it holds 0..%d)' % (f['name'], val, f['mask'], top))
    return val


def encode(files: dict, model: list[dict] | None = None, changes: dict | None = None) -> dict:
    """a NEW {block: bytes}, byte-for-byte equal to FILES except that each feature named in CHANGES holds its new value.  CHANGES maps a
    feature name to a new value (a number, a digit string, or an alias string resolved via the model).  Lengths are never changed: a
    coding file is fixed length (codingtool: "not allowed to change the length"), so a field is set in place with
        byte = (byte & ~mask) | ((value << ctz(mask)) & mask)
    at the field's first offset byte, in the field's block.  Raises SystemExit (a clear message) for an unknown feature, a block that
    was not read, or a value/alias that does not fit."""
    model = model or load_model()
    by_name = {f['name']: f for f in model}
    out = {b: bytearray(d) for b, d in files.items()}
    for name, token in (changes or {}).items():
        f = by_name.get(name)
        if f is None:
            raise SystemExit('unknown feature %r; it is not in the coding table (%d features in %s)' % (name, len(model), ', '.join(BLOCKS)))
        if f['block'] not in out:
            raise SystemExit('feature %s is in block %s, which was not read from the unit' % (name, f['block']))
        if f['offset'] >= len(out[f['block']]):
            raise SystemExit('feature %s is at offset %d, past the end of the %d-byte %s block' % (name, f['offset'], len(out[f['block']]), f['block']))
        val, sh, m, off = resolve(f, token), ctz(f['mask']), f['mask'], f['offset']
        out[f['block']][off] = (out[f['block']][off] & ~m & 0xff) | ((val << sh) & m)
    return {b: bytes(d) for b, d in out.items()}


def diff(a: list[dict], b: list[dict]) -> list[dict]:
    """features present in both decodes whose value differs, keyed by (block, name)"""
    bi = {(r['block'], r['name']): r for r in b}
    out = []
    for r in a:
        o = bi.get((r['block'], r['name']))
        if o and o['value'] != r['value']:
            out.append({'block': r['block'], 'name': r['name'],
                        'a_value': r['value'], 'a_alias': r['alias'], 'b_value': o['value'], 'b_alias': o['alias']})
    return out


def show_alias(row: dict) -> str:
    """how one feature's current setting reads: 'alias (N)', 'N' when no alias matches, only the length of a long one"""
    if isinstance(row['value'], bytes):
        return '(%d bytes)' % len(row['value'])
    return '%s (%d)' % (row['alias'], row['value']) if row['alias'] is not None else str(row['value'])
