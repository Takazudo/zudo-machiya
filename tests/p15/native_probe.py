"""Collect native KiCad facts about one board inside the pinned KiCad container.

usage (inside the container): python3 native_probe.py <read-only source tree> <full|nets>

The source tree is copied to a scratch directory first, so KiCad never writes next to the inputs.
Prints one JSON document on stdout. This file only observes; verify_native.py judges.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BOARD_DIR = 'boards/board-p15'
PCB = 'board-p15-draft'
SCH = 'board-p15'
LED_PCB = 'products/led-lamp/boards/board-l/board-l.kicad_pcb'
FOOTPRINT_LIBS = {
    'zudo-pd': 'footprints/kicad/zudo-power.pretty',
    'MountingHole': '/usr/share/kicad/footprints/MountingHole.pretty',
}


def kicad(cwd, *args):
    run = subprocess.run(['kicad-cli', *args], cwd=cwd, capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(f'kicad-cli {" ".join(args)}: rc={run.returncode}\n{run.stdout}{run.stderr}')


def workspace(source, strict):
    """Copy the tree, pairing the PCB with its schematic basename so native parity can run."""
    root = Path(tempfile.mkdtemp())
    shutil.copytree(source, root, dirs_exist_ok=True)
    board = root / BOARD_DIR
    for suffix in ('kicad_pcb', 'kicad_pro'):
        shutil.copyfile(board / f'{PCB}.{suffix}', board / f'{SCH}.{suffix}')
    if strict:
        project = board / f'{SCH}.kicad_pro'
        data = json.loads(project.read_text())
        for severities in (data['board']['design_settings']['rule_severities'], data['erc']['rule_severities']):
            for rule, severity in severities.items():
                if severity == 'ignore':
                    severities[rule] = 'warning'
        project.write_text(json.dumps(data))
    return board


def finding(raw):
    items = [{'description': i['description'], 'pos': [round(i['pos']['x'], 3), round(i['pos']['y'], 3)]}
             for i in raw.get('items', [])]
    return {'type': raw['type'], 'severity': raw['severity'], 'description': raw['description'],
            'excluded': bool(raw.get('excluded')), 'items': sorted(items, key=lambda i: i['description'])}


def drc(source, *, strict, refill):
    board = workspace(source, strict)
    refill_args = ['--refill-zones'] if refill else []
    kicad(board, 'pcb', 'drc', *refill_args, '--schematic-parity', '--severity-all', '--format', 'json',
          '-o', 'drc.json', f'{SCH}.kicad_pcb')
    report = json.loads((board / 'drc.json').read_text())
    return {'version': report['kicad_version'],
            'violations': [finding(v) for v in report['violations']],
            'unconnected': [finding(v) for v in report['unconnected_items']],
            'parity': [finding(v) for v in report['schematic_parity']],
            'ignored_rules': sorted(r['key'] for r in report['ignored_checks'])}


def erc(source, *, strict):
    board = workspace(source, strict)
    kicad(board, 'sch', 'erc', '--severity-all', '--format', 'json', '-o', 'erc.json', f'{SCH}.kicad_sch')
    report = json.loads((board / 'erc.json').read_text())
    return {'version': report['kicad_version'],
            'violations': [finding(v) for sheet in report['sheets'] for v in sheet['violations']],
            'ignored_rules': sorted(r['key'] for r in report['ignored_checks'])}


def schematic_nets(source):
    board = workspace(source, False)
    kicad(board, 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', 'nets.xml', f'{SCH}.kicad_sch')
    nets = {}
    for net in ET.parse(board / 'nets.xml').getroot().iter('net'):
        # KiCad escapes a literal slash in a label as {slash} in exported netlists.
        name = net.get('name').replace('{slash}', '/')
        nets[name] = sorted(f'{n.get("ref")}.{n.get("pin")}' for n in net.iter('node'))
    return nets


def board_facts(source):
    import pcbnew
    mm = lambda v: round(pcbnew.ToMM(v), 4)
    xy = lambda p: [mm(p.x), mm(p.y)]
    source = Path(source)

    def pads(footprint, relative=False):
        rows = []
        for pad in footprint.Pads():
            size, drill = pad.GetSize(pcbnew.F_Cu), pad.GetDrillSize()
            rows.append({'number': pad.GetNumber(),
                         'net': pad.GetNetname(),
                         'pos': xy(pad.GetFPRelativePosition() if relative else pad.GetPosition()),
                         'size': [mm(size.x), mm(size.y)], 'drill': [mm(drill.x), mm(drill.y)],
                         'shape': int(pad.GetShape(pcbnew.F_Cu)), 'attribute': int(pad.GetAttribute()),
                         'layers': [name for name in map(pcbnew.LayerName, pad.GetLayerSet().Seq())
                                    if not name.startswith('In')]})
        return sorted(rows, key=lambda r: (r['number'], r['pos']))

    def footprint_row(footprint):
        return {'footprint': str(footprint.GetFPID().GetUniStringLibId()), 'pos': xy(footprint.GetPosition()),
                'rotation': round(footprint.GetOrientationDegrees() % 360, 3),
                'layer': pcbnew.LayerName(footprint.GetLayer()), 'dnp': footprint.IsDNP(),
                'pads': pads(footprint)}

    def library_copy(footprint):
        lib = str(footprint.GetFPID().GetLibNickname())
        path = FOOTPRINT_LIBS[lib]
        path = path if path.startswith('/') else str(source / path)
        return pcbnew.FootprintLoad(path, str(footprint.GetFPID().GetLibItemName()))

    def library_delta(footprint):
        """Pad differences against the library copy; graphics are compared by layer only."""
        own, lib = pads(footprint, True), pads(library_copy(footprint), True)
        fixed = lambda rows: [[r[k] for k in ('number', 'pos', 'drill', 'shape', 'attribute', 'layers')] for r in rows]
        size = [abs(a - b) for x, y in zip(own, lib) for a, b in zip(x['size'], y['size'])]
        return {'pads_equal_except_size': fixed(own) == fixed(lib), 'max_pad_size_delta': round(max(size, default=0), 4)}

    board = pcbnew.LoadBoard(str(source / BOARD_DIR / f'{PCB}.kicad_pcb'))
    footprints = {f.GetReference(): f for f in board.GetFootprints()}
    edges = [d for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]

    # The library courtyards are larger than the copies stored in the board, so native DRC checks
    # courtyard overlap against the smaller ones. Repeat the overlap test with the library sizes.
    courtyards = {}
    for ref, footprint in footprints.items():
        lib = library_copy(footprint)
        lib.SetPosition(footprint.GetPosition())
        lib.SetOrientation(footprint.GetOrientation())
        lib.BuildCourtyardCaches()
        courtyards[ref] = lib.GetCourtyard(pcbnew.F_CrtYd)
    overlaps = []
    refs = sorted(courtyards)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            common = pcbnew.SHAPE_POLY_SET(courtyards[a])
            common.BooleanIntersection(courtyards[b])
            area = common.Area() / 1e12
            if area > 1e-4:
                overlaps.append({'pair': [a, b], 'area_mm2': round(area, 3)})

    led = pcbnew.LoadBoard(str(source / LED_PCB))
    led_footprints = {f.GetReference(): f for f in led.GetFootprints()}
    return {
        'outline': [{'shape': e.ShowShape(), 'start': xy(e.GetStart()), 'end': xy(e.GetEnd())} for e in edges],
        'thickness': mm(board.GetDesignSettings().GetBoardThickness()),
        'copper_layers': board.GetCopperLayerCount(),
        'back_silk': sorted(d.GetText() for d in board.GetDrawings()
                            if d.GetClass() == 'PCB_TEXT' and d.GetLayer() == pcbnew.B_SilkS),
        'footprints': {ref: footprint_row(f) for ref, f in sorted(footprints.items())},
        'library_delta': {ref: library_delta(f) for ref, f in sorted(footprints.items())},
        'library_courtyard_overlaps': overlaps,
        'board_l': {'J2': footprint_row(led_footprints['J2']),
                    'mounts': sorted(xy(p.GetPosition()) for f in led.GetFootprints() for p in f.Pads()
                                     if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and mm(p.GetDrillSize().x) == 3.2)},
    }


def main(source, mode):
    jobs = {'schematic_nets': lambda: schematic_nets(source)}
    if mode == 'full':
        jobs |= {
            'drc': lambda: drc(source, strict=False, refill=True),
            'drc_stored_fill': lambda: drc(source, strict=False, refill=False),
            'drc_strict': lambda: drc(source, strict=True, refill=True),
            'erc': lambda: erc(source, strict=False),
            'erc_strict': lambda: erc(source, strict=True),
        }
    with ThreadPoolExecutor(4) as pool:
        pending = {name: pool.submit(job) for name, job in jobs.items()}
        result = {name: future.result() for name, future in pending.items()}
    result['kicad_version'] = subprocess.run(['kicad-cli', 'version'], capture_output=True, text=True,
                                             check=True).stdout.strip()
    result['board'] = board_facts(source)
    json.dump(result, sys.stdout, ensure_ascii=False)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
