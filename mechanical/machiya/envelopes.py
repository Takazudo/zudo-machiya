"""Keep-out bodies for the parts on both boards.

These are plain boxes and cylinders written for this fit check, sized from drawing and package
dimensions. They are not supplier CAD and carry none of its geometry. tests/fit compares them with
the pinned supplier models, which stay outside this repository.

Local frame: footprint axes as drawn in the PCB file (X right, Y down, unrotated), Z away from the
face the part sits on. Negative Z goes into the board.
"""
import cadquery as cq

from . import kicad

BOARD = 1.6
PIN = 0.64

# footprint: (x, y, height) of a box centred on the footprint origin.
CHIPS = {
    'C0603': (1.8, 1.0, 0.95),
    'C0805': (2.2, 1.45, 1.45),
    'C1206': (3.5, 1.8, 1.8),
    'R0603': (1.75, 0.95, 0.55),
    'R0805': (2.2, 1.4, 0.7),
    'R2512': (6.65, 3.45, 0.9),
    'F1206': (3.4, 1.8, 0.8),
    'LED-SMD_L3.3-W2.8-RD': (4.1, 2.9, 0.8),
    'IND-SMD_L7.0-W6.6_FXL0630': (7.3, 6.9, 3.0),
    'IND-SMD_L4.0-W4.0_FNR40XXS': (4.3, 4.3, 2.8),
    'SMA_L4.2-W2.6-LS5.3-RD': (5.5, 2.9, 2.5),
    'SMA_L4.3-W2.6-LS5.0-FD': (5.5, 2.9, 2.5),
    'SMA_Littelfuse_SMAJ16A_C74561': (5.5, 2.9, 2.5),
    'MSOP-8_L3.0-W3.0-P0.65-LS4.9-BL-EP1.8': (3.1, 5.1, 1.1),
    'TSOT-26_L2.9-W1.6-P0.95-LS2.8-BL': (3.1, 3.0, 1.1),
    'TSSOP-20_L6.5-W4.4-P0.65-LS6.4-BL': (6.6, 6.6, 1.2),
    'QFN-24_L4.0-W4.0-P0.50-BL-EP2.8': (4.1, 4.1, 1.0),
    'SOD-123_L2.8-W1.8-LS3.7-RD': (3.9, 1.9, 1.35),
    'SOD-523_L1.2-W0.8-LS1.6-RD': (1.7, 0.9, 0.8),
    'SOT-23_L2.9-W1.3-P1.90-LS2.4-BR': (2.6, 3.1, 1.15),
}
BARE = ('PogoPad', 'TestPad')

# XFCN PZ254V-11-05P / -06P and PM254V-11-06-H85 drawing dimensions.
HEADER_BODY, HEADER_PIN, HEADER_TAIL = 2.5, 6.1, 3.0
SOCKET_BODY, SOCKET_DEPTH, SOCKET_TAIL = 8.5, 7.0, 3.25
# ALPS RK10J11E0034: wheel 14 +/- 0.2, centre 2.5 below the origin, over a flat carrier.
WHEEL = {'y': 2.5, 'd': 14.2, 'carrier': 0.8, 'reach': 2.0}
# G-Switch SS-12D01-G020: 0.5 seating shoulder, 3.5 case, 2.0 actuator with 2.0 travel.
SLIDE = {'case': 4.0, 'reach': 6.0, 'travel': 2.0, 'knob': 1.5}
# USB-C receptacle TYPE-C-31-M-17: mouth position in the P15 footprint frame.
USB = {'width': 9.0, 'mouth': 4.65, 'back': -2.25, 'height': 3.2, 'centre': 1.58}


def box(x, y, w, d, z0, z1):
    return cq.Workplane('XY').box(w, d, z1 - z0, centered=(True, True, False)).translate((x, y, z0))


def cylinder(x, y, d, z0, z1):
    return cq.Workplane('XY').circle(d / 2).extrude(z1 - z0).translate((x, y, z0))


def join(shapes):
    result = shapes[0]
    for shape in shapes[1:]:
        result = result.union(shape)
    return result


def tails(part, reach, w, d):
    """One lead per through pad, in the unrotated footprint frame."""
    leads = []
    for pad in part.pads:
        if pad.through:
            x, y = kicad.turn(pad.x - part.x, pad.y - part.y, -part.rotation)
            leads.append(box(x, y, w, d, -reach, 0.05))
    return leads


def header(part, hollow):
    pins = [kicad.turn(p.x - part.x, p.y - part.y, -part.rotation) for p in part.pads]
    span = max(abs(x) for x, _ in pins) * 2 + 2.54
    if part.footprint.endswith('-F'):
        body = box(0, 0, span + 0.7, 2.6, 0, SOCKET_BODY)
        for x, y in pins if hollow else ():
            body = body.cut(box(x, y, 1.0, 1.0, SOCKET_BODY - SOCKET_DEPTH, SOCKET_BODY + 1))
        return join([body, *tails(part, SOCKET_TAIL, 0.8, PIN)])
    body = box(0, 0, span + 0.1, 2.6, 0, HEADER_BODY)
    return join([body, *tails(part, HEADER_TAIL, PIN, PIN),
                 *(box(x, y, PIN, PIN, HEADER_BODY - 0.05, HEADER_BODY + HEADER_PIN) for x, y in pins)])


def dial(part):
    return join([cylinder(0, WHEEL['y'], WHEEL['d'], WHEEL['carrier'], WHEEL['reach']),
                 box(0, 1.2, 12.2, 13.0, 0, WHEEL['carrier'] + 0.05), *tails(part, 2.1, 1.3, 1.5)])


def slide(part):
    return join([box(0, 0, 8.9, 4.0, 0, SLIDE['case']),
                 box(0, 0, SLIDE['knob'] + SLIDE['travel'], SLIDE['knob'], SLIDE['case'] - 0.05, SLIDE['reach']),
                 *tails(part, 4.3, 0.6, 0.6)])


def receptacle(part, hollow):
    middle = (USB['mouth'] + USB['back']) / 2
    shell = box(0, middle, USB['width'], USB['mouth'] - USB['back'], 0, USB['height'])
    if not hollow:
        return join([shell, *tails(part, 1.1, 1.0, 2.0)])
    cavity = box(0, USB['mouth'], 8.4, 9.0, USB['centre'] - 1.3, USB['centre'] + 1.3)
    return join([shell.cut(cavity), *tails(part, 1.1, 1.0, 2.0)])


def body(part, hollow=True):
    """The part as a local-frame solid, or None for bare copper.

    hollow=False fills the mating cavities, which is what the supplier comparison needs.
    """
    if part.footprint.startswith(BARE):
        return None
    if part.footprint in CHIPS:
        w, d, h = CHIPS[part.footprint]
        return box(0, 0, w, d, 0, h)
    if part.footprint.startswith('HDR-TH'):
        return header(part, hollow)
    if part.footprint.startswith('POT-TH'):
        return dial(part)
    if part.footprint.startswith('SW-TH'):
        return slide(part)
    if part.footprint.startswith('USB-C'):
        return receptacle(part, hollow)
    raise KeyError(f'no envelope for {part.ref} ({part.footprint})')


def seat(shape, part, origin, bottom):
    """Move a local-frame solid into the lamp frame, with the board underside at Z = bottom."""
    ox, oy = origin
    if part.top:
        shape, z = shape.mirror('XZ'), bottom + BOARD
    else:
        shape, z = shape.rotate((0, 0, 0), (1, 0, 0), 180), bottom
    return shape.rotate((0, 0, 0), (0, 0, 1), part.rotation).translate((part.x - ox, oy - part.y, z))
