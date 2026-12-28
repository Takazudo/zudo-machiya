"""Fit checks on the real boards, with a negative case for every kind of check.

usage: python -m unittest discover -s tests/fit   (packages from mechanical/requirements.txt)
"""
import copy
import dataclasses
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mechanical'))

try:
    from machiya import chassis, fit, kicad
    from machiya.lamp import Lamp
except ModuleNotFoundError as error:
    raise unittest.SkipTest(f'NOT RUN: {error}') from error

try:
    P15 = kicad.board_p15()
except kicad.SourceError as error:
    raise unittest.SkipTest(f'NOT RUN: {error}') from error


def setUpModule():
    global LAMP, FIT
    LAMP = Lamp(p15=P15)
    FIT = fit.Fit(LAMP)


def with_bodies(**bodies):
    """The checked lamp with some solids swapped."""
    changed = copy.copy(FIT)
    changed.bodies = FIT.bodies | {name.replace('_', '.'): body for name, body in bodies.items()}
    return changed


def moved(prefix, x=0.0, y=0.0, z=0.0):
    return with_bodies(**{n: b.translate((x, y, z)) for n, b in FIT.bodies.items() if n.startswith(prefix)})


def mate_with(p15=None, params=None, origin=None):
    probe = object.__new__(fit.Fit)
    probe.lamp = SimpleNamespace(board_l=LAMP.board_l, p15=p15 or P15, p15_origin=origin or LAMP.p15_origin)
    probe.p = params or LAMP.params
    return probe.mate()


def with_jout1(change):
    board = copy.copy(P15)
    part = P15.parts['JOUT1']
    board.parts = P15.parts | {'JOUT1': dataclasses.replace(part, pads=tuple(change(p) for p in part.pads))}
    return board


def rail_probes():
    """A block inside each of the eight rails, between two pilots. Quarter 0 is the front."""
    p = LAMP.params
    for quarter in range(4):
        for z in p.rows:
            probe = fit.block(-0.3, 0.3, -p.rail_face + 1, -p.rail_face + 3, z - 0.3, z + 0.3)
            yield quarter, z, probe.rotate((0, 0, 90 * quarter))


def missing_rails(frame):
    return [(quarter, z) for quarter, z, probe in rail_probes()
            if fit.shared(probe, frame) < probe.volume() - 0.005]


class Accepted(unittest.TestCase):
    def test_nothing_overlaps(self):
        self.assertEqual(FIT.collisions(), {})

    def test_every_service_move_is_free(self):
        self.assertEqual([k for k, v in FIT.service().items() if not v['pass']], [])

    def test_outer_envelope_is_unchanged(self):
        self.assertEqual(FIT.bounds(), [[-59.65, -59.65, -7.0], [59.65, 59.65, 155.7]])

    def test_rails_are_part_of_the_frame(self):
        self.assertEqual(len(LAMP.pieces['N2'].solid.Solids()), 1)
        self.assertEqual(missing_rails(FIT.bodies['N2']), [])

    def test_each_missing_rail_is_caught(self):
        for quarter, z, probe in rail_probes():
            with self.subTest(side=quarter, z=z):
                self.assertEqual(missing_rails(FIT.bodies['N2'] - probe), [(quarter, z)])

    def test_report_matches_the_boards(self):
        report = json.loads((ROOT / 'mechanical/fit-report.json').read_text())
        self.assertEqual(report['inputs']['board_l_pcb_sha256'], kicad.sha256(kicad.BOARD_L.read_bytes()))
        self.assertEqual(report['inputs']['p15_pcb_sha256'], kicad.contract()['artifacts']['pcb']['sha256'])
        for case in ('j3_fitted', 'j3_open'):
            self.assertTrue(all(report[case]['pass'].values()), case)
        self.assertTrue(report['j3_fitted']['j3_fitted'] and not report['j3_open']['j3_fitted'])

    def test_board_mounts_come_from_the_pcb(self):
        mounts = LAMP.mounts()
        self.assertEqual(mounts['shared'], [(-9.5, 26.0), (9.5, 26.0)])
        self.assertEqual(mounts['p15'], [(-0.7, -2.6)])
        self.assertEqual(sorted(mounts['board_l']), [(-26.0, -26.0), (-26.0, 26.0), (26.0, -26.0)])


class HeaderMate(unittest.TestCase):
    def test_accepted(self):
        self.assertTrue(mate_with()['pass'])

    def test_reversed_header_is_rejected(self):
        numbers = {str(n): str(7 - n) for n in range(1, 7)}
        self.assertFalse(mate_with(with_jout1(lambda p: dataclasses.replace(p, number=numbers[p.number])))['pass'])

    def test_header_shifted_by_one_pin_is_rejected(self):
        self.assertFalse(mate_with(with_jout1(lambda p: dataclasses.replace(p, x=p.x + 2.54)))['pass'])

    def test_swapped_net_is_rejected(self):
        swap = {'ATT': 'PDOK', 'PDOK': 'ATT'}
        self.assertFalse(mate_with(with_jout1(lambda p: dataclasses.replace(p, net=swap.get(p.net, p.net))))['pass'])

    def test_wrong_board_offset_is_rejected(self):
        self.assertFalse(mate_with(origin=(13.0, 30.0))['pass'])

    def test_wrong_spacer_height_is_rejected(self):
        self.assertFalse(mate_with(params=chassis.Params(board_gap=10.0))['pass'])


class Collisions(unittest.TestCase):
    def test_low_board_l_hits_the_header(self):
        self.assertIn('P.JOUT1 x L.J2', {' x '.join(sorted(k.split(' x '), reverse=True)) for k in moved('L.', z=-1).collisions()})

    def test_shifted_p15_is_caught(self):
        self.assertTrue(moved('P.', x=2.54).collisions())

    def test_grown_part_is_caught(self):
        body = FIT.bodies['L.RV1']
        x0, y0, _, x1, y1, z1 = body.bounding_box()
        self.assertTrue(with_bodies(L_RV1=fit.block(x0, x1, y0, y1, 1.0, z1)).collisions())

    def test_shifted_screw_is_caught(self):
        self.assertTrue(moved('H13', x=0.6).collisions())


class Openings(unittest.TestCase):
    def test_narrow_usb_window_is_caught(self):
        frame = chassis.lower_frame(chassis.Params(usb_window=(15.0, 14.0)))
        self.assertIn('N2', with_bodies(N2=fit.manifold(frame.val())).usb()['blocked']['overmold'])

    def test_low_usb_window_is_caught(self):
        frame = chassis.lower_frame(chassis.Params(usb_window=(19.0, 12.0)))
        self.assertFalse(with_bodies(N2=fit.manifold(frame.val())).usb()['pass'])

    def test_closed_base_plate_blocks_both_controls_and_swd(self):
        closed = with_bodies(F4=fit.block(-59, 59, -59, 59, 0, 1.6))
        self.assertFalse(closed.wheel()['pass'])
        self.assertFalse(closed.switch()['pass'])
        self.assertFalse(closed.swd()['pass'])

    def test_j3_reduces_wheel_access(self):
        bare = copy.copy(FIT)
        bare.bodies = {n: b for n, b in FIT.bodies.items() if n != 'L.J3'}
        self.assertLess(FIT.wheel()['free_arc_deg'], bare.wheel()['free_arc_deg'])

    def test_hex_nut_beside_led10_cannot_turn(self):
        """Why the board screws hang head up: R04 put this nut on the LED side."""
        z = LAMP.params.board_l_bottom + 1.6
        nut = fit.manifold(chassis.hexagon(-26, 26, 5.5, z, 2.4).val())
        result = with_bodies(H31=nut).fasteners()
        self.assertEqual(list(result['nuts_blocked']['H31']), ['L.LED10'])


class Service(unittest.TestCase):
    def test_board_stack_that_cannot_drop_out_is_caught(self):
        x0, y0, z0, x1, y1, z1 = FIT.bodies['L.pcb'].bounding_box()
        wide = with_bodies(L_pcb=fit.block(-47, 47, y0, y1, z0, z1))
        self.assertFalse(wide.service()['base_with_boards_down']['pass'])

    def test_blocked_lid_and_panel_are_caught(self):
        bar = fit.block(-50, 50, -58, -54, 130, 156)
        blocked = with_bodies(H11=bar).service()
        self.assertFalse(blocked['lid_up']['pass'])
        self.assertFalse(blocked['F11_up']['pass'])


class Sources(unittest.TestCase):
    def test_changed_board_is_rejected(self):
        with self.assertRaises(kicad.SourceError):
            kicad.check_hash(b'(kicad_pcb)', kicad.contract()['artifacts']['pcb']['sha256'], 'P15')

    def test_unknown_footprint_is_rejected(self):
        from machiya import envelopes
        with self.assertRaises(KeyError):
            envelopes.body(dataclasses.replace(LAMP.board_l.parts['C10'], footprint='C9999'))

    def test_missing_upstream_is_an_error(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, P15_UPSTREAM='/nonexistent'), self.assertRaises(kicad.SourceError):
            kicad.board_p15()


if __name__ == '__main__':
    unittest.main()
