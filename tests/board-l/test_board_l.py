"""Offline Board L checks and their negative cases. Needs only Python 3."""
import copy
import importlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest

import board_l_checks as c

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
import check_native as native  # noqa: E402

spec = importlib.import_module('board_l_spec')
core = importlib.import_module('schgen_core')
power = importlib.import_module('verify_power_switch')
ORDER = json.loads((c.FIXTURES / 'as-ordered-2026-09-19.json').read_text())
MANIFEST = json.loads((c.HARDWARE / 'port-manifest.json').read_text())
TREE, FPS = c.read_board()


def altered_board(old, new, count=1):
    text = c.BOARD.read_text()
    assert old in text, old
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'board.kicad_pcb'
        path.write_text(text.replace(old, new, count))
        return c.read_board(path)


def altered_component(ref, **changes):
    names = ['symbol', 'value', 'code', 'footprint', 'dnp', 'xy']
    components = dict(spec.COMPONENTS)
    values = list(components[ref])
    for key, value in changes.items():
        values[names.index(key)] = value
    components[ref] = tuple(values)
    return types.SimpleNamespace(COMPONENTS=components, NETS=spec.NETS, NO_CONNECT=spec.NO_CONNECT)


class Holds(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(c.check_manifest(MANIFEST), [])

    def test_population_and_order_codes(self):
        self.assertEqual(c.check_population(spec, FPS), [])

    def test_pads_and_nets(self):
        self.assertEqual(c.check_nets(spec, FPS), [])
        self.assertEqual(c.check_nc_copper(spec, TREE), [])
        self.assertEqual(sum(map(len, spec.NETS.values())) + len(spec.NO_CONNECT), 180)

    def test_copper_and_placement_equal_the_ordered_board(self):
        self.assertEqual(c.check_against_order(TREE, FPS, ORDER), [])

    def test_ordered_bom_and_cpl(self):
        self.assertEqual(c.check_bom_cpl(spec, FPS, ORDER), [])

    def test_library_codes(self):
        self.assertEqual(c.check_library(spec), [])

    def test_schematic_regenerates_byte_identically(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'board-l.kicad_sch'
            view = types.SimpleNamespace(**{k: v for k, v in vars(spec).items() if k.isupper()})
            view.OUT = str(out)
            core.generate(view)
            self.assertEqual(out.read_bytes(), c.SCHEMATIC.read_bytes())

    def test_power_switch(self):
        power.check_topology(spec.NETS)
        power.check_schematic(c.SCHEMATIC)

    def test_firmware_pins_match_the_board(self):
        """TSSOP20 pads from ST open pin data: PA0 7, PA4 11, PA6 13."""
        nets = {pin: net for net, pins in spec.NETS.items() for pin in pins}
        self.assertEqual([nets[p] for p in ('U3.7', 'U3.11', 'U3.13')],
                         ['BRIGHT_ADC', 'NTC_SENSE', 'PWM_DIM'])
        target = c.FIRMWARE / 'target'
        self.assertIn('#define CTRL_PIN 6u', (target / 'board_ctrl.c').read_text())
        adc = (target / 'board_adc.c').read_text()
        self.assertRegex(adc, r'#define KNOB_PIN 0u')
        self.assertRegex(adc, r'#define NTC_PIN 4u')

    def test_ctrl_ceiling_follows_the_led_margin_calculation(self):
        margin = json.loads((c.HARDWARE / 'analysis/led-margin-52/led_margin.json').read_text())
        duty = margin['ctrl_ceiling_rs200_hys30_rb2']['duty_ceiling']
        self.assertEqual(int(duty * 3200), 2407)
        self.assertIn('#define CTRL_FULL_CCR 2407u',
                      (c.FIRMWARE / 'target/board_l_proposal.h').read_text())
        self.assertTrue(spec.COMPONENTS['RS1'][1].startswith('200mR'))


class Rejects(unittest.TestCase):
    def test_stale_order_code_on_the_board(self):
        for ref, code, stale in [('R30', 'C2934070', 'C459674'), ('RT1', 'C13564', 'C25803')]:
            node = copy.deepcopy(FPS[ref][0])
            for p in c.find_all(node, 'property'):
                if c.atom(p[1]) == 'LCSC Part':
                    self.assertEqual(c.atom(p[2]), code)
                    p[2] = ('str', stale)
            problems = c.check_population(spec, {**FPS, ref: [node]})
            self.assertEqual(problems, [f"{ref}: LCSC Part '{stale}' != spec '{code}'"])

    def test_wrong_value_population_and_footprint(self):
        self.assertTrue(c.check_population(altered_component('RS1', value='250mR'), FPS))
        self.assertTrue(c.check_population(altered_component('J3', dnp=False), FPS))
        self.assertTrue(c.check_population(altered_component('R20', footprint='zudo-led-lamp:R0603'), FPS))
        self.assertTrue(c.check_population(spec, {k: v for k, v in FPS.items() if k != 'C15'}))

    def test_swapped_and_shorted_pads(self):
        node = copy.deepcopy(FPS['D11'][0])
        numbers = [p for p in c.find_all(node, 'pad')]
        a, b = (c.find_all(p, 'net')[0] for p in numbers[:2])
        a[-1], b[-1] = b[-1], a[-1]
        self.assertEqual(len(c.check_nets(spec, {**FPS, 'D11': [node]})), 2)
        node = copy.deepcopy(FPS['SW2'][0])
        for p in c.find_all(node, 'pad'):
            if c.atom(p[1]) == '3':
                c.find_all(p, 'net')[0][-1] = ('str', 'V15')
        self.assertTrue(c.check_nets(spec, {**FPS, 'SW2': [node]}))

    def test_copper_on_a_no_connect(self):
        tree = [['segment', [('atom', 'net'), ('str', 'unconnected-(SW2-Pad3)')]]]
        self.assertTrue(c.check_nc_copper(spec, tree))

    def test_moved_part_and_changed_copper(self):
        x, y = (c.atom(v) for v in c.find_all(FPS['J2'][0], 'at')[0][1:3])
        tree, fps = altered_board(f'(at {x} {y}', f'(at {float(x) + 0.1:g} {y}')
        self.assertTrue(any(p.startswith('J2: placement') for p in c.check_against_order(tree, fps, ORDER)))
        tree, fps = altered_board('(drill 0.3)', '(drill 0.4)')
        self.assertIn('via: differs from the 2026-09-19 board', c.check_against_order(tree, fps, ORDER))

    def test_changed_footprint_graphics(self):
        for ref in ('SW2', 'R30'):
            node = copy.deepcopy(FPS[ref][0])
            line = next(i for i in c.find_all(node, 'fp_line') if not c.is_zero_length(i))
            c.find_all(line, 'end')[0][1] = ('atom', '9')
            self.assertEqual(c.check_against_order(TREE, {**FPS, ref: [node]}, ORDER),
                             [f'{ref}: footprint graphics changed'])
        self.assertEqual(sum(c.is_zero_length(i) for i in c.find_all(FPS['SW2'][0], 'fp_line')), 1)

    def test_wrong_bom_and_cpl(self):
        order = copy.deepcopy(ORDER)
        order['bom']['R30'] = 'C459674'
        self.assertTrue(c.check_bom_cpl(spec, FPS, order))
        order = copy.deepcopy(ORDER)
        order['cpl_rotation_offsets'] = {}
        self.assertEqual(len(c.check_bom_cpl(spec, FPS, order)), 1)
        self.assertTrue(c.check_bom_cpl(spec, FPS, ORDER, population_overrides=()))

    def test_library_code_on_a_shared_land(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / 'lib'
            shutil.copytree(c.FOOTPRINTS, lib)
            path = lib / 'R2512.kicad_mod'
            text = path.read_text()
            end = text.rindex(')')
            path.write_text(text[:end] + '(property "LCSC Part" "C459674"))\n')
            self.assertEqual(len(c.check_library(spec, lib)), 1)

    def test_manifest_drift(self):
        bad = copy.deepcopy(MANIFEST)
        entry = next(e for e in bad['files'] if e['status'] == 'identical')
        entry['upstream_sha256'] = '0' * 64
        self.assertEqual(len(c.check_manifest(bad)), 1)
        bad = copy.deepcopy(MANIFEST)
        next(e for e in bad['files'] if e['status'] == 'modified')['sha256'] = '0' * 64
        self.assertEqual(len(c.check_manifest(bad)), 1)
        bad = copy.deepcopy(MANIFEST)
        bad['files'].pop()
        self.assertEqual(len(c.check_manifest(bad)), 1)

    def test_generator_refuses_an_unassigned_pin(self):
        view = types.SimpleNamespace(COMPONENTS=spec.COMPONENTS, NETS=spec.NETS,
                                     NO_CONNECT=[p for p in spec.NO_CONNECT if p != 'SW2.3'])
        lib = core.Library()
        pins = {s: lib.pins_of(s) for s in {v[0] for v in spec.COMPONENTS.values()}}
        with self.assertRaises(AssertionError):
            core.check_coverage(view, pins)


class NativeJudge(unittest.TestCase):
    """The KiCad report judge itself; the KiCad run is native/run.sh."""

    def setUp(self):
        self.known = json.loads(native.KNOWN.read_text())
        self.report = {k: [f['signature'] for f in self.known[k]] for k in ('erc', 'drc')}
        self.report |= {'unconnected': [], 'parity': [], 'versions': ['10.0.6', '10.0.6']}

    def test_reviewed_findings_pass(self):
        self.assertEqual(native.judge(self.report, self.known, 'project'), [])
        self.assertTrue(all(f['review'] for k in self.known if k != 'note' for f in self.known[k]))

    def test_anything_else_fails(self):
        for key, value in [('drc', self.report['drc'] + ['clearance | error | x']),
                           ('drc', self.report['drc'][1:]),
                           ('drc', self.report['drc'][1:] + ['silk_overlap | warning | other']),
                           ('parity', ['x']), ('unconnected', ['x']), ('versions', ['9.0.2', '9.0.2'])]:
            self.assertTrue(native.judge({**self.report, key: value}, self.known, 'project'), key)

    def test_pad_comparison(self):
        schematic = {('D1', '1'): 'V15', ('D1', '2'): 'GND', ('D1', '3'): 'unconnected-(D1-Pad3)'}
        def compare(*nets):
            return native.compare_pads([{'ref': 'D1', 'pads': [[str(i + 1), n] for i, n in enumerate(nets)]}],
                                       schematic)[0]
        self.assertEqual(compare('V15', 'GND', 'unconnected-(D1-Pad3)'), [])
        self.assertEqual(len(compare('GND', 'V15', 'unconnected-(D1-Pad3)')), 2)
        self.assertEqual(len(compare('V15', 'GND', 'V15')), 1)
        self.assertEqual(len(compare('V15', 'GND')), 1)


if __name__ == '__main__':
    unittest.main()
