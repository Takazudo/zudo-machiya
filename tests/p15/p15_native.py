"""Run the native probe in the pinned KiCad image and judge its facts against the contract."""
import csv
import json
import runpy
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / 'hardware/p15/findings-review.json'
POSITION_TOLERANCE = 0.001
PAD_SIZE_TOLERANCE = 0.005
CHECKS = ('drc', 'drc_stored_fill', 'drc_strict', 'erc', 'erc_strict')


def probe(source, contract, mode):
    command = ['docker', 'run', '--rm', '--network', 'none',
               '-v', f'{Path(source).resolve()}:/src:ro', '-v', f'{ROOT / "tests/p15"}:/probe:ro',
               contract['kicad']['image'], 'python3', '/probe/native_probe.py', '/src', mode]
    run = subprocess.run(command, capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(f'native probe rc={run.returncode}\n{run.stderr[-3000:]}')
    return json.loads(run.stdout)


def close(a, b):
    return len(a) == len(b) and all(abs(x - y) <= POSITION_TOLERANCE for x, y in zip(a, b))


def key(finding):
    # ERC reports positions in sheet units that carry no board meaning, so only the item text is used.
    # DRC measurements stay in the description, which also catches a changed size or distance.
    return ' | '.join([finding['type'], finding['description'], *(i['description'] for i in finding['items'])])


def pad_nets(facts):
    """{'REF.PIN': net}, with one entry per unique pin number. Conflicting duplicates are errors."""
    nets, errors = {}, []
    for ref, footprint in facts['footprints'].items():
        for pad in footprint['pads']:
            if not pad['number']:
                continue
            pin = f'{ref}.{pad["number"]}'
            if nets.setdefault(pin, pad['net']) != pad['net']:
                errors.append(f'{pin}: pads with one number sit on different nets')
    return nets, errors


def check_connectivity(result, spec, contract):
    """Compare PCB pads, exported schematic nets and the spec pin by pin."""
    pcb, errors = pad_nets(result['board'])
    schematic = {pin: net for net, pins in result['schematic_nets'].items() for pin in pins}
    named = {pin: net for net, pins in spec['NETS'].items() for pin in pins}
    no_connect = set(spec['NO_CONNECT'])
    for pin in sorted(set(pcb) | set(schematic) | set(named) | no_connect):
        want = named.get(pin)
        got = pcb.get(pin), schematic.get(pin)
        if pin in no_connect:
            if want or not all(net and net.startswith('unconnected-') for net in got) or got[0] != got[1]:
                errors.append(f'{pin}: expected no-connect, PCB {got[0]!r}, schematic {got[1]!r}')
        elif want is None or got != (want, want):
            errors.append(f'{pin}: spec {want!r}, PCB {got[0]!r}, schematic {got[1]!r}')
    counts = {'nets_including_nc': len(set(pcb.values())), 'unique_ref_pins': len(pcb)}
    if counts != contract['board']['connectivity']:
        errors.append(f'connectivity counts {counts}')
    return errors


def pin_map(footprint):
    pins = {}
    for pad in footprint['pads']:
        net = 'NC' if pad['net'].startswith('unconnected-') else pad['net']
        if pins.setdefault(pad['number'], net) != net:
            pins[pad['number']] = 'CONFLICT'
    return pins


def check_board(facts, contract):
    errors, board = [], contract['board']
    outline = [{'shape': 'Rect', 'start': [0.0, 0.0], 'end': board['outline_mm']}]
    for name, got, want in (('outline', facts['outline'], outline),
                            ('thickness', facts['thickness'], board['thickness_mm']),
                            ('copper layers', facts['copper_layers'], board['copper_layers']),
                            ('back silk', facts['back_silk'], board['back_silk'])):
        if got != want:
            errors.append(f'{name}: {got} != {want}')
    footprints = facts['footprints']
    mounts = {ref for ref, f in footprints.items() if f['footprint'].startswith('MountingHole:')}
    if mounts != set(board['mounts']):
        errors.append(f'mounts: {sorted(mounts)}')
    for ref in sorted(mounts & set(board['mounts'])):
        want, got = board['mounts'][ref], footprints[ref]
        if not close(got['pos'], want['pos']) or got['pads'][0]['drill'] != [want['drill']] * 2:
            errors.append(f'{ref}: {got["pos"]} drill {got["pads"][0]["drill"]}')
    for ref, want in board['connectors'].items():
        got = footprints.get(ref)
        if got is None:
            errors.append(f'{ref}: missing')
            continue
        for field in ('footprint', 'layer', 'rotation'):
            if got[field] != want[field]:
                errors.append(f'{ref} {field}: {got[field]} != {want[field]}')
        if not close(got['pos'], want['pos']):
            errors.append(f'{ref} position: {got["pos"]} != {want["pos"]}')
        if pin_map(got) != want['pins']:
            errors.append(f'{ref} pins: {pin_map(got)}')
    for ref, delta in facts['library_delta'].items():
        if not delta['pads_equal_except_size'] or delta['max_pad_size_delta'] > PAD_SIZE_TOLERANCE:
            errors.append(f'{ref}: pads differ from the library footprint {delta}')
    return errors


def check_mate(facts, contract):
    """Nominal pin, net and XY agreement of P15 JOUT1 with the pinned Board L J2."""
    errors, mate = [], contract['mate']
    offset = mate['board_l_offset_mm']
    shift = lambda p: [p[0] + offset[0], p[1] + offset[1]]
    p15 = {p['number']: p for p in facts['footprints'][mate['p15']]['pads']}
    led = {p['number']: p for p in facts['board_l'][mate['board_l']]['pads']}
    for pin, nets in mate['pins'].items():
        a, b = p15.get(pin), led.get(pin)
        if a is None or b is None or [a['net'], b['net']] != nets:
            errors.append(f'mate pin {pin}: {a and a["net"]} to {b and b["net"]}, expected {nets}')
        elif not close(shift(a['pos']), b['pos']):
            errors.append(f'mate pin {pin}: contacts are not aligned')
    if set(p15) != set(mate['pins']) or set(led) != set(mate['pins']):
        errors.append('mate: pin sets differ')
    shared = {ref: any(close(shift(m['pos']), hole) for hole in facts['board_l']['mounts'])
              for ref, m in contract['board']['mounts'].items()}
    if sorted(ref for ref, hit in shared.items() if hit) != sorted(mate['shared_mounts']):
        errors.append(f'mate: shared mounts {shared}')
    return errors


def check_population(facts, spec, contract, bom_text, cpl_text):
    """Compare the released BOM and CPL with the spec and the PCB placement."""
    errors, footprints = [], facts['footprints']
    components = {ref: {'lcsc': row[2], 'footprint': row[3].split(':')[1], 'dnp': row[4]}
                  for ref, row in spec['COMPONENTS'].items()}
    dnp = sorted(ref for ref, c in components.items() if c['dnp'])
    if dnp != contract['board']['not_populated']:
        errors.append(f'not populated: {dnp}')
    if sorted(ref for ref, f in footprints.items() if f['dnp']) != dnp:
        errors.append('PCB and spec disagree on DNP parts')
    placed = {ref for ref, c in components.items() if not c['dnp']} - set(contract['board']['bare_pads'])
    bom = {ref: (row['JLCPCB Part #'], row['Footprint'])
           for row in csv.DictReader(bom_text.splitlines()) for ref in row['Designator'].split(',')}
    if bom != {ref: (components[ref]['lcsc'], components[ref]['footprint']) for ref in placed}:
        errors.append('BOM differs from the populated parts in the spec')
    cpl = {row['Designator']: row for row in csv.DictReader(cpl_text.splitlines())}
    if set(cpl) != placed:
        errors.append(f'CPL parts differ: {sorted(set(cpl) ^ placed)}')
    for ref in sorted(set(cpl) & set(footprints)):
        row, footprint = cpl[ref], footprints[ref]
        # The CPL uses +Y up while KiCad uses +Y down.
        position = [float(row['Mid X'].removesuffix('mm')), -float(row['Mid Y'].removesuffix('mm'))]
        if (not close(position, footprint['pos']) or float(row['Rotation']) % 360 != footprint['rotation']
                or row['Layer'] != 'Top' or footprint['layer'] != 'F.Cu'):
            errors.append(f'{ref}: CPL placement differs from the PCB')
    return errors


def reviewed_keys(review, source):
    keys = [item['finding'] for group in review['groups'] if source in group['reported_by'] for item in group['items']]
    return sorted(keys)


def check_findings(result, review):
    """Require zero errors and exclusions, and a one-to-one match with the reviewed findings."""
    errors = []
    for name in CHECKS:
        check = result[name]
        reports = {name: check['violations']}
        if 'parity' in check:
            reports[f'{name}.parity'] = check['parity']
            errors += [f'{name}: unconnected {key(f)}' for f in check['unconnected']]
        if check['ignored_rules'] != review['ignored_rules'][name]:
            errors.append(f'{name}: ignored rules changed: {check["ignored_rules"]}')
        for source, findings in reports.items():
            errors += [f'{source}: {f["severity"]} {key(f)}' for f in findings if f['severity'] != 'warning']
            errors += [f'{source}: excluded {key(f)}' for f in findings if f['excluded']]
            got, want = sorted(map(key, findings)), reviewed_keys(review, source)
            errors += [f'{source}: not reviewed: {k}' for k in sorted(set(got) - set(want))]
            errors += [f'{source}: reviewed but absent: {k}' for k in sorted(set(want) - set(got))]
            if len(got) != len(want):
                errors.append(f'{source}: {len(got)} findings, {len(want)} reviewed')
    overlaps = [f'{a}-{b}' for a, b in (o['pair'] for o in result['board']['library_courtyard_overlaps'])]
    if overlaps != review['library_courtyard_overlaps']['pairs']:
        errors.append(f'library courtyard overlaps changed: {overlaps}')
    return errors


def load_spec(source):
    return runpy.run_path(str(Path(source) / 'scripts/schgen/board_p15_spec.py'))


def judge(result, source, contract, review=None):
    """Return errors by area. Findings are judged only when a review is given (full probe)."""
    source, spec = Path(source), load_spec(source)
    release = source / 'manufacturing/releases/corner-support-review/board-p15'
    areas = {
        'version': [] if result['kicad_version'] == contract['kicad']['version'] else [result['kicad_version']],
        'connectivity': check_connectivity(result, spec, contract),
        'board': check_board(result['board'], contract),
        'mate': check_mate(result['board'], contract),
        'population': check_population(result['board'], spec, contract, (release / 'bom.csv').read_text(),
                                       (release / 'cpl.csv').read_text()),
    }
    if review is not None:
        areas['findings'] = check_findings(result, review)
    return areas
