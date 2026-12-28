"""Assemble the lamp: chassis parts plus both populated boards at their PCB coordinates."""
from dataclasses import dataclass

import cadquery as cq

from . import chassis, envelopes, kicad
from .chassis import Params, turned

BOARD_L_ORIGIN = (30.0, 30.0)

# Printed in PA12. Everything else is bought, cut or a board.
PRINTED = ('N2', 'N3', 'N4', 'S1', 'S2', 'S3')


@dataclass
class Piece:
    name: str        # instance, such as F11 or L.RV1
    kind: str        # drawing number shared by identical pieces, or the board
    group: str       # frame, plate, diffuser, hardware, spacer, board
    solid: cq.Shape


class Lamp:
    def __init__(self, params=None, j3=True, board_l=None, p15=None, offset=None):
        self.params = p = params or Params()
        self.j3 = j3
        self.board_l = board_l or kicad.board_l()
        self.p15 = p15 or kicad.board_p15()
        self.p15_origin = self._p15_origin(offset)
        self.pieces = {}
        self._chassis(p)
        self._boards(p)

    def _p15_origin(self, offset):
        """Board L X = P15 X + 16.5, from the P15 contract."""
        dx, dy = offset or kicad.contract()['mate']['board_l_offset_mm']
        return BOARD_L_ORIGIN[0] - dx, BOARD_L_ORIGIN[1] - dy

    def holes(self, board):
        ox, oy = BOARD_L_ORIGIN if board is self.board_l else self.p15_origin
        return [(round(x - ox, 4), round(oy - y, 4)) for x, y, _ in board.holes]

    def mounts(self):
        """Hole positions split by what each fastener passes through."""
        upper, lower = self.holes(self.board_l), self.holes(self.p15)
        shared = [h for h in upper if any(abs(h[0] - q[0]) + abs(h[1] - q[1]) < 0.05 for q in lower)]
        return {'shared': shared, 'board_l': [h for h in upper if h not in shared],
                'p15': [h for h in lower if not any(abs(h[0] - s[0]) + abs(h[1] - s[1]) < 0.05 for s in shared)]}

    def add(self, name, kind, group, shape):
        solid = shape.val() if isinstance(shape, cq.Workplane) else shape
        if name in self.pieces:
            raise ValueError(f'duplicate piece {name}')
        if not solid.isValid() or len(solid.Solids()) != 1:
            raise ValueError(f'{name} is not one valid solid')
        self.pieces[name] = Piece(name, kind, group, solid)

    def around(self, kind, group, shape):
        for i in range(4):
            self.add(f'{kind}{i + 1}', kind, group, turned(shape, i))

    def _chassis(self, p):
        c = chassis
        mounts = self.mounts()
        every_hole = mounts['board_l'] + mounts['shared'] + mounts['p15']
        self.around('F1', 'plate', c.side_panel(p))
        self.add('F2', 'F2', 'plate', c.roof_plate(p))
        self.add('F3', 'F3', 'plate', c.plaque(p))
        self.add('F4', 'F4', 'plate', c.base_plate(p, every_hole))
        w, h, t = p.diffuser
        self.around('A1', 'diffuser', c.box(0, -p.diffuser_plane, w, t, p.panel_low, h))
        self.add('A2', 'A2', 'diffuser', c.box(0, 0, p.roof_diffuser, p.roof_diffuser, p.top + 4.4, 3))
        self.add('N2', 'N2', 'frame', c.frame(p))
        self.add('N3', 'N3', 'frame', c.lid(p))
        self.around('N4', 'frame', c.foot(p))
        self.around('H4', 'hardware', c.foot_screw(p))
        self.around('H5', 'hardware', c.tube(p.foot_at, -p.foot_at, 4.7, 3.05, 1.8, 5.8))
        self.around('K1', 'hardware', c.cyl(p.magnet_at, -p.magnet_at, 5, p.top - 2.1, 2))
        self.around('K2', 'hardware', c.cyl(p.magnet_at, -p.magnet_at, 5, p.top + 0.1, 2))
        self.add('K3', 'K3', 'hardware', c.trim_frame(p))
        low, middle = p.p15_bottom, p.p15_bottom + 1.6
        for kind, base, height, where in (('S1', p.base, low - p.base, mounts['shared'] + mounts['p15']),
                                          ('S2', middle, p.board_gap, mounts['shared']),
                                          ('S3', p.base, p.board_l_bottom - p.base, mounts['board_l'])):
            for i, (x, y) in enumerate(where):
                self.add(f'{kind}{i + 1}', kind, 'spacer', c.tube(x, y, 6, 3.6, base, height))
        # Heads go on the LED side: a round head clears LED10, a turning hex nut does not.
        top = p.board_l_bottom + 1.6
        for i, (x, y) in enumerate(mounts['board_l'] + mounts['shared']):
            self.add(f'H1{i + 1}', 'H1', 'hardware', c.hanging_screw(25).translate((x, y, top)))
        for i, (x, y) in enumerate(mounts['p15']):
            self.add(f'H2{i + 1}', 'H2', 'hardware', c.board_screw(14).translate((x, y, 0)))
        nuts = [(x, y, -2.4) for x, y in mounts['board_l'] + mounts['shared']] + [(x, y, middle) for x, y in mounts['p15']]
        for i, (x, y, z) in enumerate(nuts):
            nut = c.hexagon(x, y, 5.5, z, 2.4).cut(c.cyl(x, y, 3.05, z - 1, 5))
            self.add(f'H3{i + 1}', 'H3', 'hardware', nut)

    def _boards(self, p):
        for tag, board, origin, bottom in (('L', self.board_l, BOARD_L_ORIGIN, p.board_l_bottom),
                                           ('P', self.p15, self.p15_origin, p.p15_bottom)):
            plate = chassis.box(board.width / 2 - origin[0], origin[1] - board.height / 2,
                                board.width, board.height, bottom, board.thickness)
            drills = [chassis.cyl(x - origin[0], origin[1] - y, d, bottom - 1, 4) for x, y, d in board.holes]
            # Leads sit in their holes, so clear the hole that each one uses.
            leads = [chassis.box(q.x - origin[0], origin[1] - q.y, 2.0, 2.0, bottom - 1, 4)
                     for part in board.parts.values() if self.fitted(part) for q in part.pads if q.through]
            self.add(f'{tag}.pcb', f'{tag}.pcb', 'board', chassis.cut_all(plate, drills + leads))
            for ref, part in board.parts.items():
                shape = envelopes.body(part) if self.fitted(part) else None
                if shape is not None:
                    self.add(f'{tag}.{ref}', f'{tag}.{ref}', 'board', envelopes.seat(shape, part, origin, bottom))

    def fitted(self, part):
        """Board L J3 is undecided, so the caller chooses. Other DNP parts stay off."""
        return self.j3 if part.ref == 'J3' and part.footprint.startswith('HDR') else not part.dnp

    def select(self, *groups):
        return {n: q for n, q in self.pieces.items() if q.group in groups}
