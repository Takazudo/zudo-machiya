"""Judge the native KiCad reports. Usage: check_native.py REPORT_DIR

A finding passes only if it is listed, item by item, in fixtures/known-findings.json.
A new finding, a vanished one, any error, any unrouted item and any parity item fail.
"""
from collections import Counter
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

KNOWN = Path(__file__).resolve().parent.parent / 'fixtures/known-findings.json'


def signature(v):
    items = sorted('%s @%g,%g' % (i['description'], i['pos']['x'], i['pos']['y']) for i in v['items'])
    return ' | '.join([v['type'], v['severity'], *items])


def findings(directory, variant):
    erc = json.loads((directory / f'{variant}-erc.json').read_text())
    drc = json.loads((directory / f'{variant}-drc.json').read_text())
    return {'erc': [signature(v) for s in erc['sheets'] for v in s['violations']],
            'drc': [signature(v) for v in drc['violations']],
            'unconnected': [signature(v) for v in drc['unconnected_items']],
            'parity': [signature(v) for v in drc['schematic_parity']],
            'versions': [erc['kicad_version'], drc['kicad_version']]}


def judge(actual, known, variant):
    problems = []
    if actual['versions'] != ['10.0.6', '10.0.6']:
        problems.append(f'{variant}: KiCad {actual["versions"]}, expected 10.0.6')
    for kind in ('unconnected', 'parity'):
        problems += [f'{variant} {kind}: {s}' for s in actual[kind]]
    for kind in ('erc', 'drc'):
        listed = [f['signature'] for f in known[kind]]
        if variant == 'strict':
            listed += [f['signature'] for f in known[f'strict_{kind}']]
        problems += [f'{variant} {kind} NEW: {s}' for s in (Counter(actual[kind]) - Counter(listed)).elements()]
        problems += [f'{variant} {kind} GONE: {s}' for s in (Counter(listed) - Counter(actual[kind])).elements()]
        problems += [f'{variant} {kind} ERROR: {s}' for s in actual[kind] if s.split(' | ')[1] == 'error']
    return problems


def netlist_pins(path):
    """{(ref, pin): net} from KiCad's schematic netlist export."""
    pins = {}
    for net in ET.parse(path).getroot().iter('net'):
        for node in net.iter('node'):
            pins[node.get('ref'), node.get('pin')] = net.get('name')
    return pins


def compare_pads(footprints, schematic):
    """The schematic netlist against pads as KiCad's own PCB parser reads them."""
    problems, board = [], {}
    for fp in footprints:
        for number, net in fp['pads']:
            if fp['ref'] == 'REF**':  # board-only mounting holes
                if net:
                    problems.append(f'mounting hole pad on net {net}')
                continue
            net = net.replace('{slash}', '/')
            if board.setdefault((fp['ref'], number), net) != net:
                problems.append(f'{fp["ref"]}.{number}: same pad number on two nets')
    schematic = {pin: net.replace('{slash}', '/') for pin, net in schematic.items()}
    for pin in sorted(set(board) | set(schematic)):
        a, b = board.get(pin), schematic.get(pin)
        # An NC net is named after the pin; it must be isolated on both sides.
        if a != b and not (a and b and a.startswith('unconnected-') and b.startswith('unconnected-')):
            problems.append(f'{".".join(pin)}: PCB {a!r}, schematic {b!r}')
    for side, pins in (('PCB', board), ('schematic', schematic)):
        shared = [n for n, k in Counter(pins.values()).items() if n.startswith('unconnected-') and k > 1]
        problems += [f'{side}: NC net {n} joins several pins' for n in shared]
    return problems, len(board), len(set(board.values()))


def main():
    directory = Path(sys.argv[1])
    known = json.loads(KNOWN.read_text())
    problems = []
    for variant in ('project', 'strict'):
        actual = findings(directory, variant)
        problems += judge(actual, known, variant)
        print(f'{variant}: ERC {len(actual["erc"])}, DRC {len(actual["drc"])}, '
              f'unrouted {len(actual["unconnected"])}, parity {len(actual["parity"])}')
    pad_problems, pins, nets = compare_pads(json.loads((directory / 'pcb.json').read_text()),
                                            netlist_pins(directory / 'board-l.xml'))
    problems += pad_problems
    print(f'PCB pads against schematic netlist: {pins} pins, {nets} nets including NC')
    for problem in problems:
        print('FAIL', problem)
    print('FAIL' if problems else 'PASS: only the individually reviewed warnings remain')
    return bool(problems)


if __name__ == '__main__':
    sys.exit(main())
