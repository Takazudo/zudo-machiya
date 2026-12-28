"""Build the lamp, run the fit checks and write review files.

usage: python mechanical/build.py [--check] [--out DIR]

--check compares the result with mechanical/fit-report.json and writes nothing. Without it the
report is refreshed and STEP, STL, GLB and section drawings go to DIR (default mechanical/out).
Exit 0 = every nominal check passed, 1 = a check failed or the report is stale, 4 = zudo-pd is missing.
"""
import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cadquery as cq
import trimesh

from machiya import fit, kicad
from machiya.chassis import Params, base_plate
from machiya.lamp import PRINTED, Lamp

REPORT = HERE / 'fit-report.json'
NOT_RUN = ['実機への組込み', '印刷公差と反り', 'ヘッダーの実際の挿入深さ', 'USB プラグの実挿抜', '指での操作感', '熱', '光学', '耐久性']
COLOURS = {'frame': '#39393a', 'plate': '#212121', 'diffuser': '#f5ddb355', 'hardware': '#8b8880',
           'spacer': '#c9c4b8', 'board': '#23504c', 'part': '#b98a4a', 'led': '#ffd27a'}
# Millimetres each group moves up in the exploded view.
EXPLODE = {'F4': -45, 'N4': -70, 'H4': -90, 'H5': -20, 'S1': -34, 'H2': -60, 'S2': -8, 'S3': -20, 'H1': 25,
           'N3': 60, 'K2': 45, 'A2': 85, 'K3': 100, 'F2': 115}


# Not applied. A longer knob window in the base plate, recorded so the choice can be made on numbers.
LONGER_WINDOW = Params(knob_window=(14.0, 44.0, -6.0, 40.0, 6.0))


def case(j3):
    lamp = Lamp(j3=j3)
    checked, result = fit.report(lamp)
    mounts = lamp.mounts()
    plate = base_plate(LONGER_WINDOW, mounts['board_l'] + mounts['shared'] + mounts['p15'])
    checked.bodies['F4'] = fit.manifold(plate.val())
    result['if_knob_window_reached_y40'] = {'free_arc_deg': checked.wheel()['free_arc_deg']}
    return result


def colour(piece):
    if piece.group == 'board' and not piece.name.endswith('.pcb'):
        return COLOURS['led' if '.LED' in piece.name else 'part']
    return COLOURS[piece.group]


def rgba(text):
    return [int((text + 'ff')[i:i + 2], 16) for i in (1, 3, 5, 7)]


def shift(piece):
    if piece.name.startswith('L.'):
        return 0, 0, 5
    if piece.name.startswith('P.'):
        return 0, 0, -20
    if piece.name[:2] in ('F1', 'A1'):
        quarter, far = int(piece.name[2]) - 1, 45 if piece.kind == 'F1' else 22
        angle = math.radians(quarter * 90 - 90)
        return far * math.cos(angle), far * math.sin(angle), 0
    if piece.name.startswith('H3'):
        return 0, 0, -20 if piece.solid.BoundingBox().zmin > 0 else -75
    return 0, 0, EXPLODE.get(piece.kind, 0)


def scene(lamp, exploded):
    result = trimesh.Scene()
    for piece in lamp.pieces.values():
        mesh = fit.tessellate(piece.solid)
        mesh.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
            baseColorFactor=rgba(colour(piece)), roughnessFactor=0.8, metallicFactor=0.0,
            alphaMode='BLEND' if piece.group == 'diffuser' else 'OPAQUE'))
        if exploded:
            mesh.apply_translation(shift(piece))
        # glTF is Y up and in metres.
        mesh.apply_scale(0.001)
        mesh.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, (1, 0, 0)))
        result.add_geometry(mesh, node_name=piece.name, geom_name=piece.name)
    return result


def sections(lamp, path):
    """Cuts through the USB axis, the wheel and the board gap."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as Outline
    from shapely.geometry import Polygon
    cuts = [('X = 0 (USB)', 0, 0.0, (1, 2)), ('X = 21.9 (RV1)', 0, 21.9, (1, 2)),
            ('Z = 10 (P15 and USB opening)', 2, 10.0, (0, 1)), ('Z = 18 (Board L controls)', 2, 18.0, (0, 1))]
    figure, axes = plt.subplots(2, 2, figsize=(15, 12), height_ratios=(1, 2))
    for axis, (title, normal, at, (u, v)) in zip(axes.flat, cuts):
        for piece in lamp.pieces.values():
            box = piece.solid.BoundingBox()
            low, high = (box.xmin, box.ymin, box.zmin)[normal], (box.xmax, box.ymax, box.zmax)[normal]
            if not low < at < high:
                continue
            origin, direction = [0, 0, 0], [0, 0, 0]
            origin[normal], direction[normal] = at, 1
            cut = fit.tessellate(piece.solid).section(plane_origin=origin, plane_normal=direction)
            if cut is None:
                continue
            area = Polygon()
            for loop in cut.discrete:
                area = area.symmetric_difference(Polygon(loop[:, (u, v)]))
            for shape in getattr(area, 'geoms', [area]):
                rings = [shape.exterior, *shape.interiors]
                outline = Outline.make_compound_path(*(Outline(list(r.coords), closed=True) for r in rings))
                axis.add_patch(PathPatch(outline, facecolor=colour(piece)[:7], edgecolor='#000', linewidth=0.4, alpha=0.65))
        axis.set_title(title)
        axis.set_aspect('equal')
        axis.set_xlim(-64, 64)
        axis.set_ylim(*((-10, 45) if v == 2 else (-64, 64)))
        axis.grid(alpha=0.25)
        axis.set_xlabel('XYZ'[u] + ' mm')
        axis.set_ylabel('XYZ'[v] + ' mm')
    figure.tight_layout()
    figure.savefig(path, dpi=130)


def export(lamp, out):
    out.mkdir(parents=True, exist_ok=True)
    assembly = cq.Assembly(name='machiya-r05')
    for piece in lamp.pieces.values():
        assembly.add(piece.solid, name=piece.name, color=cq.Color(*(v / 255 for v in rgba(colour(piece)[:7]))))
    assembly.export(str(out / 'machiya-r05.step'))
    back = cq.importers.importStep(str(out / 'machiya-r05.step')).val()
    if len(back.Solids()) != len(lamp.pieces) or not back.isValid():
        raise SystemExit('the exported STEP does not read back as the same solids')
    for kind in PRINTED:
        piece = next(p for p in lamp.pieces.values() if p.kind == kind)
        mesh = fit.tessellate(piece.solid)
        mesh.apply_translation(-mesh.bounds[0])
        mesh.export(out / f'{kind}-review.stl')
    scene(lamp, False).export(out / 'machiya-r05.glb')
    scene(lamp, True).export(out / 'machiya-r05-exploded.glb')
    sections(lamp, out / 'machiya-r05-sections.png')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--out', type=Path, default=HERE / 'out')
    args = parser.parse_args()
    try:
        kicad.board_p15()
    except kicad.SourceError as error:
        print(f'NOT RUN: {error}\nFetch zudo-pd first; see mechanical/README.md', file=sys.stderr)
        return 4
    with ProcessPoolExecutor(2) as pool:
        cases = pool.map(case, (True, False))
        lamp = Lamp()
        fitted, bare = cases
    contract = kicad.contract()
    report = {
        'schema': 'zudo-machiya/fit-report/1',
        'scope': '名目寸法の CAD だけの検査。接触は許し、0.001 mm³ を超える重なりを干渉とする。実機の適合や製造承認ではない。',
        'inputs': {'board_l_pcb_sha256': kicad.sha256(kicad.BOARD_L.read_bytes()),
                   'p15_pcb_sha256': contract['artifacts']['pcb']['sha256'],
                   'zudo_pd_revision': contract['upstream']['revision']},
        'assumptions_mm': {'finger': fit.FINGER, 'usb_plug': fit.PLUG, 'swd_plug': fit.SWD_PLUG},
        'j3_fitted': fitted, 'j3_open': bare, 'volumes': fit.volumes(lamp), 'not_run': NOT_RUN}
    text = json.dumps(report, ensure_ascii=False, indent=1) + '\n'
    failed = [f'{name}: {key}' for name in ('j3_fitted', 'j3_open') for key, ok in report[name]['pass'].items() if not ok]
    for line in failed:
        print(f'FAIL {line}', file=sys.stderr)
    if args.check:
        if not REPORT.exists() or REPORT.read_text() != text:
            print('FAIL fit-report.json is stale; run mechanical/build.py', file=sys.stderr)
            return 1
    else:
        REPORT.write_text(text)
        export(lamp, args.out)
    print(f'{"FAIL" if failed else "PASS"} nominal fit, J3 fitted and open. Physical checks: NOT RUN')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
