"""Board L consistency checks. Every check returns a list of problems; empty means it held."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
HARDWARE = ROOT / 'hardware/board-l'
FIRMWARE = ROOT / 'firmware/board-l'
FIXTURES = Path(__file__).resolve().parent / 'fixtures'
BOARD = HARDWARE / 'boards/board-l/board-l.kicad_pcb'
SCHEMATIC = HARDWARE / 'boards/board-l/board-l.kicad_sch'
FOOTPRINTS = HARDWARE / 'footprints/kicad/zudo-led-lamp.pretty'

sys.dont_write_bytecode = True
sys.path.insert(0, str(HARDWARE / 'scripts/schgen'))
from sexp import atom, find_all, load  # noqa: E402


def properties(node):
    return {atom(p[1]): atom(p[2]) for p in find_all(node, 'property')}


def attributes(footprint):
    return {atom(a) for group in find_all(footprint, 'attr') for a in group[1:]}


def placement(footprint):
    at = [float(atom(v)) for v in find_all(footprint, 'at')[0][1:]]
    side = {'F.Cu': 'Top', 'B.Cu': 'Bottom'}[atom(find_all(footprint, 'layer')[0][1])]
    return [round(at[0], 4), round(at[1], 4), (at[2] if len(at) > 2 else 0) % 360, side]


def pads(footprint):
    result = []
    for pad in find_all(footprint, 'pad'):
        net = find_all(pad, 'net')
        result.append((atom(pad[1]), atom(net[0][-1]) if net else ''))
    return result


def read_board(path=BOARD):
    """(tree, {ref: [footprints]}); mounting holes all share the reference REF**."""
    tree = load(str(path))
    by_ref = {}
    for footprint in find_all(tree, 'footprint'):
        by_ref.setdefault(properties(footprint)['Reference'], []).append(footprint)
    return tree, by_ref


def check_population(spec, by_ref):
    problems = []
    refs = {r for r in by_ref if r != 'REF**'}
    if refs != set(spec.COMPONENTS):
        problems.append(f'references differ: {sorted(refs ^ set(spec.COMPONENTS))}')
    for ref in sorted(refs & set(spec.COMPONENTS)):
        if len(by_ref[ref]) != 1:
            problems.append(f'{ref}: placed {len(by_ref[ref])} times')
        _symbol, value, code, footprint, dnp, _xy = spec.COMPONENTS[ref]
        node = by_ref[ref][0]
        props = properties(node)
        if atom(node[1]) != footprint:
            problems.append(f'{ref}: footprint {atom(node[1])} != {footprint}')
        if props.get('Value') != value:
            problems.append(f'{ref}: value {props.get("Value")} != {value}')
        for field in ('LCSC', 'LCSC Part'):
            if props.get(field, '') != code:
                problems.append(f'{ref}: {field} {props.get(field, "")!r} != spec {code!r}')
        if ('dnp' in attributes(node)) != dnp:
            problems.append(f'{ref}: DNP attribute differs from spec {dnp}')
    return problems


def check_nets(spec, by_ref):
    expected = {pin: net for net, pins in spec.NETS.items() for pin in pins}
    problems, seen, single = [], set(), Counter()
    for ref, nodes in by_ref.items():
        if ref == 'REF**':
            continue
        for number, net in pads(nodes[0]):
            pin = f'{ref}.{number}'
            seen.add(pin)
            if pin in expected:
                if net != expected[pin]:
                    problems.append(f'{pin}: {net!r} != {expected[pin]!r}')
            elif pin in spec.NO_CONNECT:
                single[net] += 1
                if not net.startswith('unconnected-('):
                    problems.append(f'{pin}: no-connect pad is on {net!r}')
            else:
                problems.append(f'{pin}: pad is neither connected nor NC in the spec')
    problems += [f'{net}: shared by {n} no-connect pads' for net, n in single.items() if n != 1]
    missing = (set(expected) | set(spec.NO_CONNECT)) - seen
    if missing:
        problems.append(f'pins without a pad: {sorted(missing)}')
    return problems


def check_nc_copper(spec, tree):
    problems = []
    for kind in ('segment', 'arc', 'via', 'zone'):
        for item in find_all(tree, kind):
            for net in find_all(item, 'net'):
                if atom(net[-1]).startswith('unconnected-('):
                    problems.append(f'{kind} routed on no-connect net {atom(net[-1])}')
    return problems


def copper_digest(tree):
    """Hash of every parsed item of a kind, including order and KiCad UUIDs."""
    result = {}
    for kind in ('segment', 'via', 'zone', 'gr_rect'):
        items = find_all(tree, kind)
        text = json.dumps(items, separators=(',', ':'))
        result[kind] = {'count': len(items), 'sha256': hashlib.sha256(text.encode()).hexdigest()}
    return result


def is_zero_length(item):
    return atom(item[0]) == 'fp_line' and find_all(item, 'start')[0][1:] == find_all(item, 'end')[0][1:]


def graphics_digest(footprint, skip_zero_length=False):
    items = [i for i in footprint if isinstance(i, list) and atom(i[0]).startswith('fp_')
             and not (skip_zero_length and is_zero_length(i))]
    return hashlib.sha256(json.dumps(items, separators=(',', ':')).encode()).hexdigest()


def check_against_order(tree, by_ref, order):
    problems = []
    for kind, value in copper_digest(tree).items():
        if value != order['copper'][kind]:
            problems.append(f'{kind}: differs from the 2026-09-19 board')
    holes = sorted(placement(f)[:2] for f in by_ref.get('REF**', []))
    if holes != order['mounting_holes_mm']:
        problems.append(f'mounting holes moved: {holes}')
    for ref, old in order['footprints'].items():
        if ref not in by_ref:
            problems.append(f'{ref}: missing')
            continue
        node = by_ref[ref][0]
        if placement(node) != old['placement']:
            problems.append(f'{ref}: placement {placement(node)} != {old["placement"]}')
        if atom(node[1]) != old['footprint']:
            problems.append(f'{ref}: footprint changed')
        if sorted(map(list, pads(node))) != old['pads']:
            problems.append(f'{ref}: pad mapping changed')
        # The ordered copy dropped SW2's zero-length silkscreen line; the source still has it.
        if graphics_digest(node, skip_zero_length=ref == 'SW2') != old['graphics_sha256']:
            problems.append(f'{ref}: footprint graphics changed')
    return problems


def check_bom_cpl(spec, by_ref, order, population_overrides=('J3',)):
    """The ordered BOM/CPL against the current source. J3 was ordered fitted; the source is DNP."""
    problems = []
    fitted = {ref: c[2] for ref, c in spec.COMPONENTS.items()
              if c[2] and (not c[4] or ref in population_overrides)}
    if order['bom'] != fitted:
        diff = sorted(set(order['bom'].items()) ^ set(fitted.items()))
        problems.append(f'BOM differs from spec population: {diff}')
    if set(order['cpl']) != set(order['bom']):
        problems.append('CPL and BOM references differ')
    for ref, (x, y, rotation, side) in order['cpl'].items():
        if ref not in by_ref:
            problems.append(f'{ref}: in CPL, not on the board')
            continue
        bx, by, br, bside = placement(by_ref[ref][0])
        offset = order['cpl_rotation_offsets'].get(ref, 0)
        if (x, -y, side) != (bx, by, bside) or (br + offset) % 360 != rotation:
            problems.append(f'{ref}: CPL {x, y, rotation, side} vs board {bx, by, br, bside}')
    return problems


def check_library(spec, footprints_dir=FOOTPRINTS):
    """A land shared by several parts must not carry one part's order code."""
    codes = {}
    for component in spec.COMPONENTS.values():
        codes.setdefault(component[3].split(':')[1], set()).add(component[2])
    problems = []
    files = {p.stem: p for p in Path(footprints_dir).glob('*.kicad_mod')}
    if set(files) != set(codes):
        problems.append(f'library differs from used footprints: {sorted(set(files) ^ set(codes))}')
    generic = {'C0603', 'C0805', 'C1206', 'R0603', 'R0805', 'R2512'}
    for name in sorted(set(files) & set(codes)):
        code = properties(load(str(files[name]))).get('LCSC Part')
        if code and (name in generic or codes[name] != {code}):
            problems.append(f'{name}: library carries {code}, used by {sorted(codes[name])}')
    return problems


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_manifest(manifest, root=ROOT):
    problems, listed = [], set()
    for entry in manifest['files']:
        path = Path(root) / entry['path']
        listed.add(entry['path'])
        if not path.is_file():
            problems.append(f'{entry["path"]}: missing')
        elif entry['status'] == 'identical' and sha256(path) != entry['upstream_sha256']:
            problems.append(f'{entry["path"]}: differs from upstream but is marked identical')
        elif entry['status'] == 'modified':
            if sha256(path) == entry['upstream_sha256']:
                problems.append(f'{entry["path"]}: marked modified but equals upstream')
            if sha256(path) != entry.get('sha256'):
                problems.append(f'{entry["path"]}: differs from the recorded modification')
            if not entry.get('change'):
                problems.append(f'{entry["path"]}: modification has no reason')
    local = set(manifest['local_files'])
    skip = ('/build/', '/__pycache__/')
    for base in ('hardware/board-l', 'firmware/board-l'):
        for path in (Path(root) / base).rglob('*'):
            name = path.relative_to(root).as_posix()
            if path.is_file() and not any(s in '/' + name for s in skip) and name not in listed | local:
                problems.append(f'{name}: not recorded in the port manifest')
    return problems
