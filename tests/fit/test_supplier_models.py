"""Compare the fit envelopes with the supplier 3D models at the pinned zudo-pd revision.

The models are read from the zudo-pd clone and never written here. The WRL files are used because the
PCBs name them: several STEP siblings have a different origin, RV1 by 2.5 mm in Y and 1 mm in Z.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mechanical'))

try:
    import numpy as np
    import trimesh

    from machiya import envelopes, fit, kicad
except ModuleNotFoundError as error:
    raise unittest.SkipTest(f'NOT RUN: {error}') from error

TOLERANCE = 0.05
LIBRARIES = {'zudo-led-lamp.3dshapes': 'products/led-lamp/footprints/kicad/zudo-led-lamp.3dshapes',
             'zudo-pd.3dshapes': 'footprints/kicad/zudo-pd.3dshapes'}


def model_points(path):
    folder, name = path.split('/')[-2:]
    text = kicad.upstream_blob(f'{LIBRARIES[folder]}/{name}').decode(errors='replace')
    points = []
    for block in re.findall(r'point\s*\[([^\]]*)\]', text):
        numbers = [float(v) for v in re.findall(r'-?\d+\.?\d*(?:[eE][-+]?\d+)?', block)]
        points.append(np.reshape(numbers, (-1, 3)))
    # KiCad reads WRL in units of 0.1 inch.
    return np.unique(np.concatenate(points).round(4), axis=0) * 2.54


def placed(points, model, top):
    """Model axes to the unrotated footprint frame: X right, Y down, Z away from the mounting face."""
    offset, turn = ([float(v) for v in kicad.nodes(kicad.nodes(model, key)[0], 'xyz')[0][1:]]
                    for key in ('offset', 'rotate'))
    a = np.radians(-turn[2])
    x = points[:, 0] * np.cos(a) - points[:, 1] * np.sin(a) + offset[0]
    y = points[:, 0] * np.sin(a) + points[:, 1] * np.cos(a) + offset[1]
    z = points[:, 2] + offset[2]
    # Some models sink a few hundredths into the board, where nothing else can be.
    z = np.where((z > -0.1) & (z < 0), 0, z)
    return np.stack([x, -y if top else y, z], axis=1)


def excess(points, solid):
    """How far the furthest point lies outside the solid."""
    mesh = fit.tessellate(solid)
    a, b, c = (mesh.triangles[None, :, i] - points[:, None] for i in range(3))
    la, lb, lc = (np.linalg.norm(v, axis=2) for v in (a, b, c))
    top = np.einsum('ijk,ijk->ij', a, np.cross(b, c))
    bottom = la * lb * lc + (a * b).sum(2) * lc + (b * c).sum(2) * la + (c * a).sum(2) * lb
    outside = points[abs(np.arctan2(top, bottom).sum(1)) < np.pi]
    if not len(outside):
        return 0.0
    near = [trimesh.triangles.closest_point(mesh.triangles, np.repeat(q[None], len(mesh.triangles), 0)) for q in outside]
    return float(max(np.linalg.norm(n - q, axis=1).min() for n, q in zip(near, outside)))


class SupplierModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            boards = [(kicad.board_l(), kicad.BOARD_L.read_text()),
                      (kicad.board_p15(), kicad.upstream_blob(kicad.contract()['artifacts']['pcb']['path']).decode())]
        except kicad.SourceError as error:
            raise unittest.SkipTest(f'NOT RUN: {error}') from error
        cls.cases = {}
        for board, text in boards:
            for node in kicad.nodes(kicad.parse(text), 'footprint'):
                part = board.parts.get(next((p[2] for p in kicad.nodes(node, 'property') if p[1] == 'Reference'), ''))
                for model in kicad.nodes(node, 'model') if part else ():
                    cls.cases.setdefault((part.footprint, model[1]), (part, model))

    def test_envelopes_contain_the_models(self):
        self.assertGreater(len(self.cases), 20)
        for (footprint, path), (part, model) in self.cases.items():
            with self.subTest(footprint):
                points = placed(model_points(path), model, part.top)
                self.assertLess(excess(points, envelopes.body(part, hollow=False).val()), TOLERANCE)

    def test_a_short_envelope_is_caught(self):
        part, model = next(v for (footprint, _), v in self.cases.items() if footprint.startswith('POT-TH'))
        points = placed(model_points(model[1]), model, part.top)
        self.assertGreater(excess(points, envelopes.box(0, 0, 12, 12, -3, 1.5).val()), 0.4)


if __name__ == '__main__':
    unittest.main()
