"""Bind the published inventory, drawings and 3D definition to the board specs."""
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DRAWINGS = ROOT / 'circuit/drawings'
sys.path.insert(0, str(DRAWINGS))

from draw import P15, board_l  # noqa: E402

BUNDLES = ROOT / '.claude/skills'
INVENTORY = json.loads((BUNDLES / 'component-spec-audit/references/inventory.json').read_text())


def placed(board):
    return {p['refdes']: line for line in INVENTORY['lines'] for p in line['placements'] if p['board'] == board}


def pin_numbers():
    """Published pin numbers by manufacturer part number."""
    result = {}
    for path in BUNDLES.glob('component-*/pin-map.json'):
        for pin_map in json.loads(path.read_text())['pin_maps']:
            result[pin_map['record_id']] = {pin['footprint_pad'] for pin in pin_map['pins']}
    return result


def record_ids():
    return {record['line_id']: record['record_id'] for path in BUNDLES.glob('component-*/manifest.json')
            for record in json.loads(path.read_text())['records']}


class Inventory(unittest.TestCase):
    def test_board_l_placements_match_the_spec(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('spec', ROOT / 'hardware/board-l/scripts/schgen/board_l_spec.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        wanted = {ref: (part[2], part[4]) for ref, part in module.COMPONENTS.items() if part[2]}
        found = {ref: (line['lcsc'], line['dnp']) for ref, line in placed('board-l').items()}
        self.assertEqual(found, wanted)

    def test_p15_placements_match_the_pinned_parts(self):
        bare = {'J2', 'J3'}
        self.assertEqual(set(placed('board-p15')), set(P15['parts']) - bare)
        contract = json.loads((ROOT / 'hardware/p15/contract.json').read_text())
        self.assertEqual(P15['sha256'], contract['artifacts']['schematic-spec']['sha256'])
        self.assertEqual(sorted(P15['not_fitted']), contract['board']['not_populated'])
        for ref, connector in contract['board']['connectors'].items():
            for pin, net in connector['pins'].items():
                if net != 'NC':
                    self.assertIn(f'{ref}.{pin}', P15['nets'][net])

    def test_published_pins_cover_every_connected_pin(self):
        pads, records, checked = pin_numbers(), record_ids(), 0
        for board, nets in (('board-l', board_l()[1]), ('board-p15', P15['nets'])):
            lines = placed(board)
            for pin in (pin for pins in nets.values() for pin in pins):
                ref, number = pin.split('.')
                if ref in lines:
                    self.assertIn(number, pads[records[lines[ref]['line_id']]], pin)
                    checked += 1
        self.assertGreater(checked, 200)


class Generated(unittest.TestCase):
    def check(self, script):
        run = subprocess.run([sys.executable, '-B', str(DRAWINGS / script), '--check'], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_drawings_are_current(self):
        self.check('draw.py')

    def test_stage_definition_is_current(self):
        self.check('stage.py')

    def test_drawing_refuses_pins_on_different_nets(self):
        from draw import Drawing
        drawing = Drawing('', '', 1, 1, *board_l())
        with self.assertRaises(SystemExit):
            drawing.joins('U2.8', 'U4.1')


if __name__ == '__main__':
    unittest.main()
