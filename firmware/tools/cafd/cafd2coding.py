#!/usr/bin/env python3
"""cafd2coding.py - build the six CIC Cod_Master files from a parameter model + a vehicle order (FA) + a rule set.

STATUS (read this): the PSdZData .caf files are CMS-encrypted (see docs/research/emulator/m4-notes/cafd.md). This tool therefore CANNOT read
a CAF.  Its parameter model (names, block, first-byte offset, mask, value aliases) comes from HmiMain's own static
table (params-f9-006-008-004.json, generated from the same cafd_000000f9 006.008.004 FDL, written by
`--export-params` or already shipped).  The CAFD *rules and defaults* are NOT in that table, so the rules file is
whatever you give it: the shipped rules-assumed-us.json is an ASSUMPTION set, not a decoded CAFD.

usage:
  cafd2coding.py inspect FILE.caf                      # header facts only; says if it is encrypted
  cafd2coding.py build --order order.json --rules rules.json --out DIR [--params P.json]
  cafd2coding.py build --defaults-only --order order.json --out DIR
  cafd2coding.py deps --rules rules.json               # which FA fields / SA codes the rules read
  cafd2coding.py export-params OUT.json                # (re)generate the model from the car's HmiMain (firmware/local/<profile>/carfs/hmi/HmiMain)

order.json : {"series":"F13","type_key":"...","market":"US","country":"us","sa":["609", ...], "label":"..."}
rules.json : {"rules":[{"feature":F,"value":ALIAS_SUFFIX|int,"when":EXPR,"confidence":..,"source":..}, ...]}
  value may also be {"from":"series"} (alias == order field).  EXPR is a restricted Python expression over
  series, type_key, market, country and sa("CODE"); later rules override earlier ones for the same feature.
Value placement is HmiMain's rule: byte = (byte & ~mask) | ((value << ctz(mask)) & mask) at the FIRST byte offset
(coding-review G1/G3; proven from disassembly).  Alias '-' means the un-suffixed alias va_<FEATURE>.
"""
import argparse, ast, base64, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PARAMS = os.path.join(HERE, 'params-f9-006-008-004.json')


def ctz(m):
    n = 0
    while m and not m & 1:
        m >>= 1
        n += 1
    return n


def load_params(path):
    p = json.load(open(path))
    byname = {}
    for f in p['features']:
        byname.setdefault(f['name'], []).append(f)
    return p, byname


def resolve_value(feat, spec):
    """spec: alias suffix (str) or int -> (value, alias)"""
    if isinstance(spec, int):
        for v in feat['values']:
            if v['value'] == spec:
                return v['value'], v['alias']
        raise KeyError('value %r not in %s' % (spec, feat['name']))
    for v in feat['values']:
        if v['alias'] == spec:
            return v['value'], v['alias']
    raise KeyError('alias %r not in %s: %s' % (spec, feat['name'], [v['alias'] for v in feat['values']]))


ALLOWED = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare, ast.Eq, ast.NotEq, ast.In,
           ast.NotIn, ast.Name, ast.Load, ast.Constant, ast.Call, ast.List, ast.Tuple)


def safe_eval(expr, env):
    tree = ast.parse(expr, mode='eval')
    for n in ast.walk(tree):
        if not isinstance(n, ALLOWED):
            raise ValueError('disallowed syntax in rule expression: %s' % type(n).__name__)
        if isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id == 'sa'):
            raise ValueError('only sa("CODE") may be called')
    return bool(eval(compile(tree, '<rule>', 'eval'), {'__builtins__': {}}, env))


def env_for(order):
    sas = {str(x).upper() for x in order.get('sa', [])}
    return {'series': order.get('series', ''), 'type_key': order.get('type_key', ''), 'market': order.get('market', ''),
            'country': order.get('country', ''), 'sa': lambda c: str(c).upper() in sas}


def cmd_build(a):
    params, byname = load_params(a.params)
    order = json.load(open(a.order))
    # APIX_CID is HmiMain's open name, but the car has only APIX (coding-review G4): not emitted
    files = {k: bytearray(v) for k, v in params['sizes'].items() if k != 'APIX_CID'}
    applied = []

    def put(feat, value, why):
        blk = feat['block']
        if blk is None:
            return
        off, mask = feat['offset'], feat['mask']
        files[blk][off] = (files[blk][off] & ~mask & 255) | ((value << ctz(mask)) & mask)

    # identity (always): BAUREIHE from the order's series; PRODUKTLINIE l6_w (CIC product line; coding-review: proven effect)
    base = [('BAUREIHE', order['series'], 'order.series'), ('PRODUKTLINIE', 'l6_w', 'baseline (proven to clear the product-line error)')]
    for name, spec, why in base:
        f = byname[name][0]
        v, al = resolve_value(f, spec)
        put(f, v, why)
        applied.append({'feature': name, 'alias': al, 'value': v, 'byte': hex((v << ctz(f['mask'])) & f['mask']),
                        'block': f['block'], 'offset': f['offset'], 'mask': hex(f['mask']), 'why': why})
    if not a.defaults_only:
        rules = json.load(open(a.rules))['rules']
        env = env_for(order)
        chosen = {}
        for r in rules:
            if r.get('when') is None or safe_eval(r['when'], env):
                chosen[r['feature']] = r
        for name, r in chosen.items():
            f = byname[name][0]
            spec = r['value']
            if isinstance(spec, dict):
                spec = order[spec['from']]
            v, al = resolve_value(f, spec)
            put(f, v, r.get('source'))
            applied.append({'feature': name, 'alias': al, 'value': v, 'block': f['block'], 'offset': f['offset'],
                            'mask': hex(f['mask']), 'confidence': r.get('confidence'), 'source': r.get('source')})
    os.makedirs(a.out, exist_ok=True)
    for k, v in files.items():
        open(os.path.join(a.out, k), 'wb').write(bytes(v))
    json.dump({'order': {k: order[k] for k in order if k != 'vin'}, 'mode': 'defaults-only' if a.defaults_only else 'rules',
               'params': os.path.basename(a.params), 'applied': applied}, open(os.path.join(a.out, 'manifest.json'), 'w'), indent=1)
    if order.get('assumed'):
        open(os.path.join(a.out, 'SYNTHETIC.txt'), 'w').write(
            'SYNTHETIC / ASSUMED FA. This coding was produced from an ASSUMED vehicle order (%s) and a hand-written ASSUMPTION rule set,\n'
            'not from this car\'s FA and not from a decoded CAFD. Not car data. See docs/research/emulator/m4-notes/cafd.md.\n' % order.get('label', ''))
    print('wrote %s (%d fields set, mode=%s)' % (a.out, len(applied), 'defaults-only' if a.defaults_only else 'rules'))


def cmd_deps(a):
    rules = json.load(open(a.rules))['rules']
    names, sas, calls = set(), set(), set()
    for r in rules:
        if r.get('when'):
            t = ast.parse(r['when'], mode='eval')
            for n in ast.walk(t):
                if isinstance(n, ast.Name) and n.id != 'sa':
                    names.add(n.id)
                if isinstance(n, ast.Call):
                    sas.add(n.args[0].value)
        if isinstance(r['value'], dict):
            names.add(r['value']['from'])
    names.add('series')  # BAUREIHE baseline always reads order.series
    print('FA fields read:', sorted(names))
    print('SA codes read :', sorted(sas))


def cmd_inspect(a):
    d = open(a.file, 'rb').read()
    head = d[:600].decode('latin1')
    attrs = dict(re.findall(r'(isEncrypted|isNormalized|isCompressed|version)="([^"]*)"', head))
    print('size', len(d), 'attrs', attrs)
    m = re.search(rb'<encryptedData>(.*?)</encryptedData>', d, re.S)
    if m:
        der = base64.b64decode(m.group(1))
        print('CMS blob %d bytes, DER prefix %s (30 82 = SEQUENCE; pkcs7-envelopedData)' % (len(der), der[:4].hex()))
        print('=> encrypted; a private key that is NOT in PSdZData is required. This tool does not attempt decryption.')
        sys.exit(3)
    print('no <encryptedData>: plaintext CAF/FDL schema is not implemented here (unseen, untested)')
    sys.exit(4)


def cmd_export(a):
    import importlib.util
    sp = importlib.util.spec_from_file_location('mkcoding_v', os.path.join(HERE, '..', 'mkcoding_v.py'))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    out = {'_source': 'HmiMain static feature table; NOT read from a CAF; defaults absent',
           'block_ids': {'0x3000': 'HMI', '0x3001': 'ExBox', '0x3002': 'Audio_System', '0x3003': 'Telefon_Telematik_Online',
                         '0x3004': 'System_Adjustment', '0x3005': 'APIX'}, 'sizes': m.SIZES, 'features': []}
    for (blk, name, off, mask), vals in m.feats.items():
        out['features'].append({'block': blk, 'name': name, 'offset': off, 'mask': mask,
                                'values': [{'value': v, 'alias': al, 'id': i} for v, al, i in vals]})
    json.dump(out, open(a.out_json, 'w'), indent=0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('--order', required=True)
    b.add_argument('--rules')
    b.add_argument('--out', required=True)
    b.add_argument('--params', default=DEFAULT_PARAMS)
    b.add_argument('--defaults-only', action='store_true')
    b.set_defaults(f=cmd_build)
    d = sub.add_parser('deps')
    d.add_argument('--rules', required=True)
    d.set_defaults(f=cmd_deps)
    i = sub.add_parser('inspect')
    i.add_argument('file')
    i.set_defaults(f=cmd_inspect)
    e = sub.add_parser('export-params')
    e.add_argument('out_json')
    e.set_defaults(f=cmd_export)
    a = ap.parse_args()
    if a.cmd == 'build' and not a.defaults_only and not a.rules:
        ap.error('--rules required unless --defaults-only')
    a.f(a)


if __name__ == '__main__':
    main()
