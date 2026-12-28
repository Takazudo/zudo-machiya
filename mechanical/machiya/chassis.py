"""C Panorama chassis R05: the R04 envelope, with the boards placed from their PCB files.

Lamp frame: millimetres, Z up, front toward -Y, Z = 0 on the underside of the base plate.
Side parts are modelled on the front and turned 0/90/180/270 degrees about Z.
"""
import math
from dataclasses import dataclass
from functools import lru_cache

import cadquery as cq

from .envelopes import box as plain_box

# 3U hardware pilot from Takazudo/zudo-rail (68e354c), centred on the hole. The thread-forming bore
# is not round, so it must not be replaced with a drill.
PILOT = (
    (-1.3406, -0.5534), (-1.0451, -0.7386), (-0.7761, -0.9768), (-0.6527, -1.2855), (-0.5281, -1.3935),
    (-0.3175, -1.4354), (0.0970, -1.4574), (0.4586, -1.4001), (0.6394, -1.2325), (0.7409, -1.0120),
    (0.8952, -0.8004), (1.1289, -0.6945), (1.3671, -0.5093), (1.4464, -0.1654), (1.4464, 0.2359),
    (1.3406, 0.6108), (1.0187, 0.7519), (0.7761, 0.9988), (0.7100, 1.2017), (0.5644, 1.3516),
    (0.0088, 1.4574), (-0.4939, 1.3516), (-0.7409, 0.9283), (-1.0098, 0.7034), (-1.3053, 0.5049),
    (-1.3406, 0.5049), (-1.4464, -0.0507))


@dataclass(frozen=True)
class Params:
    outer: float = 119.3          # square footprint
    corner: float = 4.5
    wall: float = 1.9
    post: float = 12.4
    panel: tuple = (101.3, 128.5, 1.6)     # 3U 20HP side panel
    panel_slots: tuple = ((10.17, 2.87), (91.13, 2.86), (10.16, 125.64), (91.14, 125.65))
    slot: tuple = (10.28, 3.2)
    panel_low: float = 16.2       # bottom edge of panels and diffusers
    diffuser: tuple = (90.0, 128.5, 3.0)
    roof_diffuser: float = 97.3
    panel_plane: float = 56.25    # panel centre plane from the lamp axis
    diffuser_plane: float = 48.05
    panel_groove: float = 2.2
    diffuser_groove: float = 3.7
    groove_play: float = 1.2      # added to the panel and diffuser widths
    post_base: float = 19.0
    lower_ledge: float = 1.6
    base: float = 1.6             # base plate thickness
    pitch: float = 5.08
    columns: int = 20
    row_inset: float = 3.0        # pilot rows from the panel edges
    rail: tuple = (101.6, 4.5, 5.5034332275390625)
    flute: float = 3.1
    vents: int = 4
    lid_pocket: float = 4.4
    usb_window: tuple = (19.0, 14.0)
    usb_window_low: float = 0.6
    knob_window: tuple = (14.0, 44.0, -6.0, 32.0, 6.0)      # x0, x1, y0, y1, corner
    switch_window: tuple = (-30.9, -10.9, -9.75, 14.25, 2.0)
    foot: tuple = (10.4, 7.0)
    p15_bottom: float = 6.6
    board_gap: float = 11.0       # facing surfaces, P15 top to Board L underside

    @property
    def half(self):
        return self.outer / 2

    @property
    def top(self):
        return self.panel_low + self.panel[1] + 1

    @property
    def foot_at(self):
        return self.half - 5.30

    @property
    def magnet_at(self):
        return self.half - 4.75

    @property
    def rail_face(self):
        return self.panel_plane - self.panel[2] / 2

    @property
    def rows(self):
        return self.panel_low + self.row_inset, self.panel_low + self.panel[1] - self.row_inset

    @property
    def board_l_bottom(self):
        return self.p15_bottom + 1.6 + self.board_gap


def box(x, y, w, d, z, h, r=0):
    shape = plain_box(x, y, w, d, z, z + h)
    return shape.edges('|Z').fillet(r) if r else shape


def cyl(x, y, d, z, h):
    return cq.Workplane('XY').circle(d / 2).extrude(h).translate((x, y, z))


def hexagon(x, y, flats, z, h):
    return cq.Workplane('XY').polygon(6, flats * 2 / math.sqrt(3)).extrude(h).translate((x, y, z))


def tube(x, y, od, bore, z, h):
    return cyl(x, y, od, z, h).cut(cyl(x, y, bore, z - 1, h + 2))


def turned(shape, quarter):
    return shape.rotate((0, 0, 0), (0, 0, 1), quarter * 90) if quarter else shape


def upright(shape, plane, z):
    """Stand an XY sheet up on the front side."""
    return shape.rotate((0, 0, 0), (1, 0, 0), 90).translate((0, -plane, z))


def cut_all(shape, tools, **options):
    return shape.cut(cq.Compound.makeCompound([t.val() for t in tools]), **options)


def grooves(shape, p, z, h):
    tracks = [(p.panel_plane, p.panel[0] + p.groove_play, p.panel_groove),
              (p.diffuser_plane, p.diffuser[0] + p.groove_play, p.diffuser_groove)]
    return cut_all(shape, [turned(box(0, -at, length, width, z, h), i)
                           for i in range(4) for at, length, width in tracks])


def four(at):
    return [(x, y) for x in (-at, at) for y in (-at, at)]


@lru_cache(maxsize=8)
def side_panel(p):
    """A blank 20HP panel. Decorative cuts are not part of the chassis."""
    w, h, t = p.panel
    length, height = p.slot
    slots = [cq.Workplane('XY').slot2D(length, height).extrude(t + 2)
             .translate((x - w / 2, h / 2 - y, -t / 2 - 1)) for x, y in p.panel_slots]
    return upright(cut_all(box(0, 0, w, h, -t / 2, t), slots), p.panel_plane, p.panel_low + h / 2)


def plaque_size(p):
    return p.outer - 28, p.post_base - 8


def plaque(p):
    w, h = plaque_size(p)
    return upright(box(0, 0, w, h, -0.8, 1.6, 0.6), p.half - 2.25, 1.6 + h / 2)


def window(bounds, z, h):
    x0, x1, y0, y1, r = bounds
    return box((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, z, h, r)


def base_plate(p, holes):
    shape = box(0, 0, p.outer, p.outer, 0, p.base, p.corner)
    shape = cut_all(shape, [cyl(x, y, 3.6, -1, p.base + 2) for x, y in four(p.foot_at)])
    shape = cut_all(shape, [cyl(x, y, 3.6, -1, 28) for x, y in holes])
    shape = shape.cut(window(p.knob_window, -1, 4)).cut(window(p.switch_window, -1, 4))
    return cut_all(shape, [box(x, -min(39, p.half - 12), 3, 12, -1, 4, 1.49) for x in (-16, -8, 0, 8, 16)])


def post(p):
    """One corner post on the front right, with its panel and diffuser tracks."""
    height = p.top - p.post_base
    off = p.half - 0.5 - p.post / 2
    shape = box(off, -off, p.post, p.post, p.post_base, height)
    shape = shape.edges('|Z and >X and <Y').fillet(4.0).edges('|Z and <X and >Y').fillet(1.0)
    shape = shape.edges('|Z and <X and <Y').fillet(0.6).edges('|Z and >X and >Y').fillet(0.6)
    if p.flute:
        slot = cq.Workplane('XZ').center(0, (p.post_base + p.top) / 2).slot2D(height - 9, p.flute, 90).extrude(15)
        shape = shape.cut(slot.translate((0, -(49.25 + p.half - 56) * math.sqrt(2), 0))
                          .rotate((0, 0, 0), (0, 0, 1), 45))
    shape = shape.union(box(47.25, -48.05, 8.30, 6.7, p.post_base, height, 0.55))
    shape = shape.union(box(48.05, -47.25, 6.7, 8.30, p.post_base, height, 0.55))
    shape = grooves(shape, p, p.post_base - 1, height + 2)
    relief = [(47.1, 47.1), (49.75, 47.1), (50.95, 48.3), (53.55, 48.3), (53.55, 49.65), (49.6, 53.6),
              (42.1, 53.6), (42.1, 51.4), (47.1, 51.4)]
    shape = shape.cut(cq.Workplane('XY').polyline([(x, -y) for x, y in relief]).close()
                      .extrude(108.5).translate((0, 0, 26)))
    return shape.cut(cyl(p.magnet_at, -p.magnet_at, 5.4, p.top - 2.2, 3.2))


def lower_frame(p):
    inner = 40.35 + p.half - 56
    pw, ph = plaque_size(p)
    shape = box(0, 0, p.outer, p.outer, 1.6, p.post_base - 1.6, p.corner).edges('>Z').chamfer(0.45)
    shape = shape.cut(box(0, 0, p.outer - 2 * p.wall, p.outer - 2 * p.wall, 0, p.panel_low - p.lower_ledge, 7.5))
    shape = shape.union(box(0, -(p.half - 3.2), pw + 5, 3.45, 1.6, p.panel_low - p.lower_ledge - 1.4, 0.7))
    for i in range(4):
        shape = shape.union(turned(cyl(p.foot_at, -p.foot_at, 9.6, 1.6, p.panel_low - p.lower_ledge - 1.35), i))
    shape = grooves(shape.cut(box(0, 0, 2 * inner, 2 * inner, 0, p.post_base + 2, 8.0)), p, p.panel_low, 4)
    w, h = p.usb_window
    shape = shape.cut(box(0.006, p.half - 4, w, 20, p.usb_window_low, h, 1))
    shape = shape.cut(box(0, -(p.half - 2.25), pw + 1.2, p.panel_groove, 0.5, ph + 2.1))
    return shape.cut(upright(box(0, 0, pw - 5, ph - 4, -4, 8, 1.2), p.half, 1.8 + ph / 2))


def pilots(p, turn):
    """All pilots of one side: both rows, one bore per HP."""
    depth = p.rail[1]
    bores = []
    for z, sign in zip(p.rows, (1, -1)):
        for column in range(p.columns):
            x = (column - (p.columns - 1) / 2) * p.pitch
            wire = cq.Workplane('XY').polyline([(x + dx, z + sign * dy) for dx, dy in PILOT]).close()
            bores.append(turned(upright(wire.extrude(depth + 0.5), p.rail_face - depth - 0.25, 0), turn))
    return bores


@lru_cache(maxsize=8)
def frame(p):
    """One-piece frame. The 3U rails and their pilots are integral; there is no separate bar or rod."""
    shape = lower_frame(p)
    column = post(p)
    foot, pin = p.foot_at, 49.05
    for i in range(4):
        shape = shape.union(turned(column, i))
        shape = shape.cut(turned(cyl(foot, -foot, 4.9, 0.5, 7.3), i)).cut(turned(cyl(foot, -foot, 3.8, 6, 6.5), i))
    for i in (0, 2):
        shape = shape.union(turned(cyl(pin, -pin, 3, p.top, 2.4).edges('>Z').chamfer(0.45), i))
    length, depth, width = p.rail
    for i in range(4):
        for low, high in ((p.panel_low, 25.0), (p.top - 10, p.top + 1)):
            shape = shape.cut(turned(box(0, -p.rail_face - 3.4, 102.5, 6.8, low, high - low), i))
        for z in p.rows:
            shape = shape.cut(turned(box(0, -(p.rail_face - depth - 0.5), 100.1, 1.0, z - width / 2, width), i))
    for z in p.rows:
        beam = box(0, -p.rail_face + depth / 2, length, depth, z - width / 2, width)
        for i in range(4):
            shape = shape.union(turned(beam, i))
    for i in range(4):
        shape = cut_all(shape, pilots(p, i), clean=False)
    return shape


@lru_cache(maxsize=8)
def lid(p):
    shape = box(0, 0, p.outer, p.outer, p.top, 8.2, p.corner).edges('<Z').chamfer(0.45)
    roof = p.roof_diffuser + 1.4
    shape = shape.cut(box(0, 0, 86.0, 86.0, p.top - 1, 20, 8.8)).cut(box(0, 0, roof, roof, p.top + 4.4, 6))
    shape = cut_all(shape, [cyl(x, y, 5.4, p.top - 1.4, 3.6) for x, y in four(p.magnet_at)])
    for i in (0, 2):
        shape = shape.cut(turned(cyl(49.05, -49.05, 3.8, p.top - 1, 4), i))
    span = p.outer - 44
    pitch = span / p.vents
    for i in range(4):
        for j in range(p.vents):
            slot = cq.Workplane('XY').slot2D(pitch - 4.6, 2).extrude(21)
            shape = shape.cut(turned(upright(slot, p.half - 18, p.top + 2.4)
                                     .translate(((j - (p.vents - 1) / 2) * pitch, 0, 0)), i))
        shape = shape.cut(turned(box(0, -(p.half - 10), span, 16.4, p.top + 1.4, 2, 1.5), i))
        for sign in (-1, 1):
            shape = shape.cut(turned(box(sign * (span / 4 + 1), -(p.half - 5.25), span / 2 - 1, p.lid_pocket,
                                         p.top + 4.5, 5, 1.6), i))
    return shape


def foot(p):
    at = p.foot_at
    d, h = p.foot
    shape = cyl(at, -at, d, -h, h).edges('<Z').chamfer(0.4)
    return shape.cut(cyl(at, -at, 6.4, -h - 1, 4)).cut(cyl(at, -at, 3.6, -h, h + 1))


def foot_screw(p):
    at = p.foot_at
    head = cyl(at, -at, 5.6, -5.8, 1.8).edges('<Z').fillet(0.65)
    return cyl(at, -at, 3, -4, 12).union(head).cut(hexagon(at, -at, 2, -6, 1.25))


def hanging_screw(length):
    """Head up at Z = 0, shank down."""
    return board_screw(length).rotate((0, 0, 0), (1, 0, 0), 180)


def board_screw(length):
    head = cyl(0, 0, 5.7, -2.2, 2.2).edges('<Z').chamfer(0.4)
    return cyl(0, 0, 3, 0, length).union(head)


def trim_frame(p):
    outer, inner = p.outer - 1.2, p.outer - 5.1
    return box(0, 0, outer, outer, p.top + 8.2, 0.2, 4).cut(box(0, 0, inner, inner, p.top + 7.8, 1, 2.5))


def roof_plate(p):
    opening = p.outer - 30
    return box(0, 0, p.outer, p.outer, p.top + 8.4, 1.6, p.corner).cut(box(0, 0, opening, opening, p.top + 7, 4, 2.0))

