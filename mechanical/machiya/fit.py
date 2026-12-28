"""Nominal fit checks. Contact is allowed; shared volume above LIMIT is a collision.

Nothing here models tolerance, bending, threads, heat, light or a real print.
"""
import itertools
import math

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh

from . import kicad
from .envelopes import HEADER_BODY, HEADER_PIN, SOCKET_BODY, SOCKET_DEPTH, USB, WHEEL
from .lamp import BOARD_L_ORIGIN, PRINTED

LIMIT = 0.001          # mm3
SEARCH = 60.0
FINGER = 14.0          # assumed fingertip, not a measurement
PLUG = (16.0, 8.0)     # assumed USB-C overmold envelope, kept from R04
TONGUE = (8.4, 2.6)
NUT_SWING = 6.36       # across the corners of a 5.5 mm nut
SWD_PLUG = 2.8         # single-row 2.54 mm crimp housing, assumed


def tessellate(solid):
    vertices, faces = solid.tessellate(0.024, 0.13)
    return trimesh.Trimesh([v.toTuple() for v in vertices], faces)


def manifold(solid):
    mesh = tessellate(solid)
    return Manifold(Mesh(np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.uint32)))


def block(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def rod(x, y, d, z0, z1):
    return Manifold.cylinder(z1 - z0, d / 2, d / 2, 48).translate((x, y, z0))


def shared(a, b):
    p, q = a.bounding_box(), b.bounding_box()
    if any(min(p[i + 3], q[i + 3]) - max(p[i], q[i]) < 1e-4 for i in range(3)):
        return 0.0
    return float((a ^ b).volume())


class Fit:
    def __init__(self, lamp):
        self.lamp = lamp
        self.p = lamp.params
        self.bodies = {name: manifold(piece.solid) for name, piece in lamp.pieces.items()}

    def hits(self, probe, skip=(), among=None):
        """Every piece the probe cuts into, with the shared volume."""
        found = {}
        for name in among or self.bodies:
            if name not in skip:
                volume = shared(probe, self.bodies[name])
                if volume > LIMIT:
                    found[name] = round(volume, 3)
        return found

    def gap(self, a, b):
        return round(float(self.bodies[a].min_gap(self.bodies[b], SEARCH)), 3)

    def group(self, *groups):
        return list(self.lamp.select(*groups))

    def collisions(self):
        found = {}
        for a, b in itertools.combinations(self.bodies, 2):
            volume = shared(self.bodies[a], self.bodies[b])
            if volume > LIMIT:
                found[f'{a} x {b}'] = round(volume, 3)
        return found

    def bounds(self):
        every = np.array([m.bounding_box() for m in self.bodies.values()])
        return [np.round(every[:, :3].min(axis=0), 3).tolist(), np.round(every[:, 3:].max(axis=0), 3).tolist()]

    def nearest(self, tag, others, limit=3):
        """The tightest pairs between one board's parts and the given pieces."""
        rows = []
        for name in (n for n in self.bodies if n.startswith(tag + '.')):
            for other in others:
                a, b = self.bodies[name].bounding_box(), self.bodies[other].bounding_box()
                apart = math.dist((0, 0, 0), [max(a[i] - b[i + 3], b[i] - a[i + 3], 0) for i in range(3)])
                rows.append((apart, name, other))
        rows.sort()
        best = []
        for apart, name, other in rows:
            if len(best) >= limit and apart > best[limit - 1][0]:
                break
            best = sorted(best + [(self.gap(name, other), name, other)])
        return [{'pair': [a, b], 'gap_mm': g} for g, a, b in best[:limit]]

    # Board to board

    def mate(self):
        lamp = self.lamp
        upper, lower = lamp.board_l.parts['J2'], lamp.p15.parts['JOUT1']
        rule = kicad.contract()['mate']['pins']
        problems, worst = [], 0.0
        sockets = {pad.number: pad for pad in upper.pads}
        for pad in lower.pads:
            other = sockets.get(pad.number)
            if other is None:
                problems.append(f'pin {pad.number} has no socket')
                continue
            a = (pad.x - lamp.p15_origin[0], lamp.p15_origin[1] - pad.y)
            b = (other.x - BOARD_L_ORIGIN[0], BOARD_L_ORIGIN[1] - other.y)
            miss = math.dist(a, b)
            worst = max(worst, miss)
            if miss > 0.05:
                problems.append(f'pin {pad.number} misses its socket by {miss:.2f} mm')
            if [pad.net, other.net] != rule[pad.number]:
                problems.append(f'pin {pad.number} joins {pad.net} to {other.net}')
        stack = HEADER_BODY + SOCKET_BODY
        gap = self.p.board_gap
        if abs(gap - stack) > 1e-6:
            problems.append(f'board gap {gap} differs from the seated header stack {stack}')
        return {'pass': not problems, 'problems': problems, 'pin_offset_max_mm': round(worst, 4),
                'board_gap_mm': gap, 'seated_header_stack_mm': stack,
                'pin_engagement_mm': round(HEADER_BODY + HEADER_PIN - (gap - SOCKET_BODY), 3),
                'socket_depth_assumed_mm': SOCKET_DEPTH}

    def fasteners(self):
        """Room for each nut to turn, and from each screw head and spacer to the nearest board part."""
        parts = [n for n in self.bodies if n[:2] in ('L.', 'P.') and not n.endswith('.pcb')]
        nuts, heads, spacers = {}, {}, {}
        for name, solid in self.bodies.items():
            a = solid.bounding_box()
            x, y = (a[0] + a[3]) / 2, (a[1] + a[4]) / 2
            if name.startswith('H3'):
                hits = self.hits(rod(x, y, NUT_SWING, a[2], a[5]), among=parts)
                if hits:
                    nuts[name] = hits
            elif name.startswith('H1'):
                heads[name] = min((self.gap(name, other), other) for other in parts)
            elif name[0] == 'S':
                spacers[name] = min((self.gap(name, other), other) for other in parts)
        gap, other = min(heads.values())
        room, beside = min(spacers.values())
        return {'pass': not nuts, 'nuts_blocked': nuts, 'head_to_part_min_mm': gap, 'head_nearest': other,
                'spacer_to_part_min_mm': room, 'spacer_nearest': beside}

    # Openings and controls

    def usb(self):
        p = self.p
        part = self.lamp.p15.parts['J1']
        ox, oy = self.lamp.p15_origin
        x, mouth = part.x - ox, oy - part.y + USB['mouth']
        edge, outside = oy, p.half
        z = p.p15_bottom + 1.6 + USB['centre']
        w, h = PLUG
        plug = block(x - w / 2, x + w / 2, edge, outside + 25, z - h / 2, z + h / 2)
        tw, th = TONGUE
        # The tongue stops at the receptacle face; the mating depth inside it is not modelled.
        tongue = block(x - tw / 2, x + tw / 2, mouth, outside, z - th / 2, z + th / 2)
        blocked = {'overmold': self.hits(plug), 'tongue': self.hits(tongue)}
        ww, wh = p.usb_window
        low = max(p.usb_window_low, p.base)
        return {'pass': not any(blocked.values()), 'blocked': blocked, 'plug_envelope_mm': list(PLUG),
                'centre_z_mm': round(z, 3), 'mouth_behind_p15_edge_mm': round(edge - mouth, 3),
                'mouth_behind_outer_face_mm': round(outside - mouth, 3),
                'side_margin_mm': round((ww - w) / 2, 3), 'below_margin_mm': round(z - h / 2 - low, 3),
                'above_margin_mm': round(p.usb_window_low + wh - z - h / 2, 3)}

    def wheel(self, finger=FINGER):
        """Directions, as seen from above, from which a straight fingertip can press the wheel rim."""
        part = self.lamp.board_l.parts['RV1']
        x, y = part.x - BOARD_L_ORIGIN[0], BOARD_L_ORIGIN[1] - part.y - WHEEL['y']
        reach = self.p.board_l_bottom - WHEEL['carrier'] - 0.1
        radius = WHEEL['d'] / 2 + finger / 2 + 0.05
        free, blockers = [], {}
        for angle in range(0, 360, 5):
            a = math.radians(angle)
            hits = self.hits(rod(x + radius * math.cos(a), y + radius * math.sin(a), finger, -40, reach))
            if hits:
                blockers.update(hits)
            else:
                free.append(angle)
        x0, x1, y0, y1, _ = self.p.knob_window
        depth = self.p.board_l_bottom - WHEEL['reach']
        return {'pass': bool(free), 'finger_mm': finger, 'free_directions_deg': free,
                'free_arc_deg': len(free) * 5, 'blocked_by': sorted(blockers),
                'centre_mm': [round(x, 3), round(y, 3)], 'rim_low_z_mm': round(depth, 3),
                'from_table_mm': round(depth + self.p.foot[1], 3),
                'rim_to_window_mm': round(min(x - x0, x1 - x, y - y0, y1 - y) - WHEEL['d'] / 2, 3),
                'rim_to_p15_in_plan_mm': round(x - WHEEL['d'] / 2 - self.bodies['P.pcb'].bounding_box()[3], 3)}

    def switch(self, finger=FINGER):
        """A straight fingertip pushing the slide from either end of its travel."""
        part = self.lamp.board_l.parts['SW2']
        x, y = part.x - BOARD_L_ORIGIN[0], BOARD_L_ORIGIN[1] - part.y
        tip = self.p.board_l_bottom - 6.0
        # The finger rests on the actuator face, so it stops at the tip and covers its whole travel.
        blocked = {}
        for shift in (-1.0, 0.0, 1.0):
            blocked.update(self.hits(rod(x, y + shift, finger, -40, tip)))
        x0, x1, y0, y1, _ = self.p.switch_window
        return {'pass': not blocked, 'finger_mm': finger, 'blocked': blocked, 'tip_z_mm': round(tip, 3),
                'from_table_mm': round(tip + self.p.foot[1], 3),
                'centre_to_window_mm': round(min(x - x0, x1 - x, y - y0, y1 - y), 3)}

    def swd(self):
        """A debug plug pushed onto J3 from below, through the knob window."""
        part = self.lamp.board_l.parts['J3']
        points = [(q.x - BOARD_L_ORIGIN[0], BOARD_L_ORIGIN[1] - q.y) for q in part.pads]
        xs, ys = zip(*points)
        half = SWD_PLUG / 2
        top = self.p.board_l_bottom - HEADER_BODY
        probe = block(min(xs) - half, max(xs) + half, min(ys) - half, max(ys) + half, -40, top)
        x0, x1, y0, y1, _ = self.p.knob_window
        # Without a fitted header the corridor is still what a hand-fitted one would need.
        blocked = self.hits(probe, skip=('L.J3',))
        return {'pass': not blocked, 'j3_fitted': 'L.J3' in self.bodies, 'blocked': blocked,
                'plug_to_window_mm': round(min(min(xs) - x0, x1 - max(xs), min(ys) - y0, y1 - max(ys)) - half, 3)}

    # Service moves

    def _lift(self, moving, fixed, offsets):
        for z in offsets:
            for name in moving:
                hits = self.hits(self.bodies[name].translate((0, 0, float(z))), among=fixed)
                if hits:
                    return {'pass': False, 'at_mm': round(float(z), 3), 'piece': name, 'hits': hits}
        return {'pass': True, 'travel_mm': round(float(max(offsets, key=abs)), 3)}

    def service(self):
        lid = ['N3', 'A2', 'F2', 'K3', 'K21', 'K22', 'K23', 'K24']
        base = ['F4', *self.group('spacer', 'board'), *(n for n in self.bodies if n[:2] in ('H1', 'H2', 'H3', 'N4', 'H4'))]
        body = [n for n in self.bodies if n not in lid]
        shell = [n for n in body if n not in base]
        fine, coarse = np.arange(0, 3.05, 0.05), [5, 15, 30, 60, 110, 160]
        result = {'lid_up': self._lift(lid, body, [*fine, *coarse]),
                  'base_with_boards_down': self._lift(base, shell, [-z for z in np.arange(0, 40, 0.5)])}
        for name in [n for n in self.bodies if n[:2] in ('F1', 'A1')]:
            result[f'{name}_up'] = self._prism(name, body, 310)
        result['A2_up'] = self._prism('A2', ['N3'], 310)
        result['F3_down'] = self._prism('F3', ['N2'], -55)
        return result

    def _prism(self, name, fixed, z):
        """Sweep the bounding box of a sheet straight up or down to z."""
        a = list(self.bodies[name].bounding_box())
        a[5 if z > a[5] else 2] = z
        hits = self.hits(block(a[0], a[3], a[1], a[4], a[2], a[5]), among=[n for n in fixed if n != name])
        return {'pass': not hits, 'to_z_mm': z, 'hits': hits}

    # Records

    def clearances(self):
        p = self.p
        chassis = self.group('frame', 'plate', 'diffuser')
        lead_low = min(self.bodies[n].bounding_box()[2] for n in self.bodies if n.startswith('P.'))
        led_top = max(self.bodies[n].bounding_box()[5] for n in self.bodies if n.startswith('L.LED'))
        part_top = max(self.bodies[n].bounding_box()[5] for n in self.bodies if n.startswith('P.') and n != 'P.JOUT1')
        return {'panel_track_play_mm': round(p.panel_groove - p.panel[2], 3),
                'diffuser_track_play_mm': round(p.diffuser_groove - p.diffuser[2], 3),
                'board_l_to_chassis': self.nearest('L', chassis), 'p15_to_chassis': self.nearest('P', chassis),
                'p15_leads_to_base_plate_mm': round(lead_low - p.base, 3),
                'p15_parts_to_board_l_mm': round(p.board_l_bottom - part_top, 3),
                'led_top_to_roof_diffuser_mm': round(p.top + 4.4 - led_top, 3),
                'board_l_edge_to_side_diffuser_mm': round(p.diffuser_plane - p.diffuser[2] / 2 - 30, 3)}

def volumes(lamp):
    rows = {}
    for piece in lamp.pieces.values():
        if piece.group == 'board':
            continue
        row = rows.setdefault(piece.kind, {'count': 0, 'cm3_each': round(piece.solid.Volume() / 1000, 4)})
        row['count'] += 1
    total = sum(rows[k]['cm3_each'] * rows[k]['count'] for k in PRINTED)
    return {'parts': rows, 'pa12_total_cm3': round(total, 3)}


def report(lamp):
    fit = Fit(lamp)
    checks = {'collisions': fit.collisions(), 'mate': fit.mate(),
              'fasteners': fit.fasteners(), 'usb': fit.usb(), 'wheel': fit.wheel(),
              'switch': fit.switch(), 'swd': fit.swd(), 'service': fit.service()}
    passed = {'collisions': not checks['collisions'], 'service': all(c['pass'] for c in checks['service'].values())}
    passed |= {k: checks[k]['pass'] for k in ('mate', 'fasteners', 'usb', 'wheel', 'switch', 'swd')}
    return fit, {'j3_fitted': lamp.j3, 'pieces': len(lamp.pieces), 'bounds_mm': fit.bounds(), 'pass': passed,
                 'checks': checks, 'clearances': fit.clearances()}
