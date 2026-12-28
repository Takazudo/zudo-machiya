"""Read the outline, holes, placements and pads of a KiCad PCB, without KiCad.

Positions stay in KiCad board axes: millimetres, +X right, +Y down, seen from the front.
"""
import hashlib
import json
import math
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOARD_L = ROOT / 'hardware/board-l/boards/board-l/board-l.kicad_pcb'
BOARD_L_MANIFEST = ROOT / 'hardware/board-l/port-manifest.json'
P15_CONTRACT = ROOT / 'hardware/p15/contract.json'
TOKEN = re.compile(r'"((?:\\.|[^"\\])*)"|([()])|([^\s()"]+)')


class SourceError(Exception):
    pass


@dataclass(frozen=True)
class Pad:
    number: str
    net: str
    x: float
    y: float
    through: bool


@dataclass(frozen=True)
class Part:
    ref: str
    footprint: str
    x: float
    y: float
    rotation: float
    top: bool
    dnp: bool
    pads: tuple = ()


@dataclass
class Board:
    name: str
    width: float
    height: float
    thickness: float
    holes: list = field(default_factory=list)
    parts: dict = field(default_factory=dict)


def parse(text):
    stack = [[]]
    for match in TOKEN.finditer(text):
        if match[2] == '(':
            stack.append([])
        elif match[2] == ')':
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(match[1] if match[1] is not None else match[3])
    if len(stack) != 1 or not stack[0]:
        raise SourceError('unbalanced KiCad file')
    return stack[0][0]


def nodes(node, key):
    return [n for n in node if isinstance(n, list) and n and n[0] == key]


def first(node, key):
    found = nodes(node, key)
    return found[0][1:] if found else []


def turn(x, y, degrees):
    """Rotate by a KiCad angle: counter-clockwise as seen on screen, with Y down."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return x * c + y * s, -x * s + y * c


def outline(tree):
    points = []
    for kind, keys in (('gr_line', ('start', 'end')), ('gr_rect', ('start', 'end')), ('gr_arc', ('start', 'mid', 'end'))):
        for item in nodes(tree, kind):
            if first(item, 'layer') == ['Edge.Cuts']:
                points += [tuple(map(float, first(item, key)[:2])) for key in keys]
    if not points:
        raise SourceError('no board outline')
    xs, ys = zip(*points)
    if abs(min(xs)) > 1e-6 or abs(min(ys)) > 1e-6:
        raise SourceError('board origin is not its top left corner')
    return max(xs), max(ys)


def read(name, text):
    tree = parse(text)
    width, height = outline(tree)
    board = Board(name, width, height, float(first(nodes(tree, 'general')[0], 'thickness')[0]))
    for footprint in nodes(tree, 'footprint'):
        at = [float(v) for v in first(footprint, 'at')]
        x, y, rotation = at[0], at[1], at[2] if len(at) > 2 else 0.0
        library = footprint[1].split(':')[-1]
        pads = []
        for pad in nodes(footprint, 'pad'):
            px, py = turn(*map(float, first(pad, 'at')[:2]), rotation)
            pads.append(Pad(pad[1], (first(pad, 'net') or [''])[-1], x + px, y + py, pad[2] != 'smd'))
        if library.startswith('MountingHole'):
            drill = [float(first(pad, 'drill')[0]) for pad in nodes(footprint, 'pad')]
            board.holes.append((x, y, drill[0]))
            continue
        ref = next(p[2] for p in nodes(footprint, 'property') if p[1] == 'Reference')
        if ref in board.parts:
            raise SourceError(f'{name}: duplicate reference {ref}')
        board.parts[ref] = Part(ref, library, x, y, rotation, first(footprint, 'layer') == ['F.Cu'],
                                'dnp' in first(footprint, 'attr'), tuple(pads))
    board.holes.sort()
    return board


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def check_hash(data, expected, name):
    actual = sha256(data)
    if actual != expected:
        raise SourceError(f'{name}: SHA-256 {actual} differs from the pinned {expected}')


def board_l():
    data = BOARD_L.read_bytes()
    row = next(f for f in json.loads(BOARD_L_MANIFEST.read_text())['files'] if f['path'].endswith('/board-l.kicad_pcb'))
    check_hash(data, row.get('sha256', row['upstream_sha256']), 'Board L')
    return read('Board L', data.decode())


def contract():
    return json.loads(P15_CONTRACT.read_text())


def upstream():
    return Path(os.environ.get('P15_UPSTREAM', ROOT / '.circuit-cache/upstream/zudo-pd'))


def upstream_blob(path):
    revision = contract()['upstream']['revision']
    run = subprocess.run(['git', '-C', str(upstream()), 'cat-file', 'blob', f'{revision}:{path}'], capture_output=True)
    if run.returncode:
        raise SourceError(f'cannot read {path} from {upstream()}: {run.stderr.decode().strip()}')
    return run.stdout


def board_p15():
    """The unchanged shared board, read from the pinned zudo-pd revision and never copied here."""
    pcb = contract()['artifacts']['pcb']
    data = upstream_blob(pcb['path'])
    check_hash(data, pcb['sha256'], 'P15')
    return read('P15', data.decode())
