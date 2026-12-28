"""Write the ModelStage definition for the lamp from the board specs and the published records.

usage: python3 circuit/drawings/stage.py [--check]

The GLB is mechanical/out/machiya-r05.glb, copied unchanged. Exit 1 = the definition is stale.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

from draw import P15, board_l

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / 'doc/public/models'
GLB = MODELS / 'machiya-r05.glb'
STAGE = MODELS / 'machiya-r05.stage.json'
RECORDS = ROOT / 'doc/src/content/docs/components/records'
INVENTORY = ROOT / '.claude/skills/component-spec-audit/references/inventory.json'

CHASSIS = {
    'F11': ('正面パネル', '無地の 3U 20HP。装飾は未採用'), 'F12': ('右パネル', '無地の 3U 20HP'),
    'F13': ('背面パネル', '無地の 3U 20HP'), 'F14': ('左パネル', '無地の 3U 20HP'),
    'F2': ('天板', '厚さ 1.6 mm'), 'F3': ('銘板', '下へ抜く'), 'F4': ('底板', '厚さ 1.6 mm。操作窓と通気口がある'),
    'A2': ('天面の拡散板', '蓋の上から載せる'), 'N2': ('フレーム', 'PA12。3U レールとパイロット穴 160 個が一体'),
    'N3': ('蓋', 'PA12。磁石で留まる'), 'K3': ('トリム', '天板の下の薄い枠'),
}
KINDS = {'A1': '側面の拡散板', 'N4': '脚', 'H4': '脚のねじ', 'H5': 'ねじ込みナット', 'K1': 'フレーム側の磁石', 'K2': '蓋側の磁石',
         'S1': 'P15 の下のスペーサー', 'S2': '基板間のスペーサー (11.0 mm)', 'S3': 'Board L だけのスペーサー',
         'H1': '基板ねじ M3 × 25', 'H2': '基板ねじ M3 × 14', 'H3': 'M3 ナット'}


def layer(id, label, match, explode=(0, 0, 0), **rest):
    return {'id': id, 'label': label, 'match': match, 'explode': list(explode), **rest}


def nodes():
    data = GLB.read_bytes()
    size = struct.unpack('<I', data[12:16])[0]
    return [n['name'] for n in json.loads(data[20:20 + size])['nodes'] if 'mesh' in n]


def record_pages():
    result = {}
    for line in json.loads(INVENTORY.read_text())['lines']:
        for placed in line['placements']:
            result[placed['board'], placed['refdes']] = line
    return result


def slug(line):
    names = [p.name for p in RECORDS.iterdir() if p.is_dir() and f'`{line["line_id"]}`' in (p / 'index.mdx').read_text()]
    if len(names) != 1:
        raise SystemExit(f'{line["line_id"]} has {len(names)} record pages')
    return names[0]


def parts(names):
    values, _ = board_l()
    lines = record_pages()
    result = {}
    for name in names:
        if name in ('L.pcb', 'P.pcb'):
            size = '60 × 60 mm' if name[0] == 'L' else '27 × 40 mm'
            result[name] = {'label': 'Board L の基板' if name[0] == 'L' else 'P15 の基板', 'facts': [['外形', size]]}
        elif name[1] == '.':
            board, ref = ('board-l', name[2:]) if name[0] == 'L' else ('board-p15', name[2:])
            line = lines[board, ref]
            value = (values if name[0] == 'L' else P15['parts'])[ref]
            result[name] = {'label': f'{"Board L" if name[0] == "L" else "P15"} {ref}',
                            'facts': [['値', value], ['型番', line['mpn']], ['形状', '図面から起こした簡略形']],
                            'href': f'/docs/components/records/{slug(line)}/', 'linkLabel': '部品の根拠を見る'}
            if name == 'L.J3':
                result[name]['facts'].append(['実装', '届いた基板での有無は未確認'])
        elif name in CHASSIS:
            label, text = CHASSIS[name]
            result[name] = {'label': label, 'facts': [['説明', text]]}
        else:
            result[name] = {'label': KINDS[name[:2]]}
    return result


def definition():
    side = {'1': (0, 0, 1), '2': (1, 0, 0), '3': (0, 0, -1), '4': (-1, 0, 0)}
    names = nodes()
    around = lambda kind, label, far: [layer(f'{kind.lower()}{q}', f'{label} {name}', f'{kind}{q}', [far * v for v in side[q]])
                                       for q, name in (('1', '正面'), ('2', '右'), ('3', '背面'), ('4', '左'))]
    layers = [
        layer('top', '蓋と天板', [], layers=[
            layer('roof', '天板', 'F2', (0, 115, 0)), layer('trim', 'トリム', 'K3', (0, 100, 0)),
            layer('roof-diffuser', '天面の拡散板', 'A2', (0, 85, 0)), layer('lid', '蓋', 'N3', (0, 60, 0)),
            layer('lid-magnets', '蓋側の磁石', 'K2*', (0, 45, 0))]),
        layer('panels', '側面パネル (無地)', [], layers=around('F1', 'パネル', 60)),
        layer('diffusers', '側面の拡散板', [], layers=around('A1', '拡散板', 30)),
        layer('frame', 'フレーム', ['N2', 'K1*']),
        layer('plaque', '銘板', 'F3', (0, -20, 25)),
        layer('board-l', 'Board L', [], (0, 12, 0), layers=[
            layer('l-j3', 'J3 (有無は要確認)', 'L.J3'),
            layer('l-controls', 'つまみとスイッチ', ['L.RV1', 'L.SW2']),
            layer('l-leds', 'LED 24 個', 'L.LED*'),
            layer('l-parts', 'そのほかの部品', '/^L\\.(?!pcb$|LED|J3$|RV1$|SW2$)/'), layer('l-pcb', '基板', 'L.pcb')]),
        layer('p15', 'P15', [], (0, -20, 0), layers=[
            layer('p-parts', '部品', '/^P\\.(?!pcb$)/'), layer('p-pcb', '基板', 'P.pcb')]),
        layer('fasteners', '基板の固定', [], uncut=True, layers=[
            layer('screws-top', 'M3 × 25 ねじ', 'H1*', (0, 32, 0)), layer('spacers-between', '基板間スペーサー', 'S2*', (0, -4, 0)),
            layer('spacers-l', 'Board L のスペーサー', 'S3*', (0, -26, 0)), layer('spacers-p', 'P15 のスペーサー', 'S1*', (0, -34, 0)),
            layer('nut-p15', 'P15 のナット', 'H36', (0, -10, 0)), layer('nuts-base', '底板の下のナット', '/^H3[1-5]$/', (0, -75, 0)),
            layer('screw-p15', 'M3 × 14 ねじ', 'H2*', (0, -60, 0))]),
        layer('base', '底板', 'F4', (0, -45, 0)),
        layer('feet', '脚', [], layers=[
            layer('inserts', 'ねじ込みナット', 'H5*', (0, -20, 0)), layer('feet-bodies', '脚', 'N4*', (0, -70, 0)),
            layer('foot-screws', '脚のねじ', 'H4*', (0, -90, 0))]),
    ]
    def tidy(entry):
        if not entry['match']:
            del entry['match']
        if not any(entry['explode']):
            del entry['explode']
        for child in entry.get('layers', []):
            tidy(child)
    for entry in layers:
        tidy(entry)
    shell = {'top': 'hide', 'panels': 'hide', 'diffusers': 'hide', 'frame': 'ghost', 'plaque': 'hide', 'feet': 'hide', 'base': 'ghost'}
    return {
        'version': 1, 'title': 'C Panorama 筐体と基板 (名目形状)',
        'sources': [{'id': 'lamp', 'url': GLB.name, 'sha256': hashlib.sha256(GLB.read_bytes()).hexdigest()}],
        'layers': layers, 'parts': parts(names),
        'views': [{'id': 'rear-low', 'label': '背面の下', 'direction': [0.25, 0.04, -1]},
                  {'id': 'under', 'label': '斜め下', 'direction': [0.35, -1, -0.6]},
                  {'id': 'above', 'label': '斜め上', 'direction': [0.6, 0.3, 1]}],
        'notes': [{'label': 'USB-C', 'part': 'P.J1'}, {'label': '調光つまみ', 'part': 'L.RV1'}, {'label': '電源スイッチ', 'part': 'L.SW2'},
                  {'label': 'J3 (SWD)', 'part': 'L.J3'}],
        'scenes': [
            {'id': 'assembled', 'label': '組立', 'view': 'iso', 'dimensions': False},
            {'id': 'exploded', 'label': '分解', 'view': 'iso', 'explode': 1},
            {'id': 'boards', 'label': '基板', 'view': 'above', 'layers': {**shell, 'frame': 'hide', 'base': 'hide'}},
            {'id': 'boards-below', 'label': '基板の下側', 'view': 'under', 'layers': {**shell, 'frame': 'hide', 'base': 'hide'}, 'notes': True},
            {'id': 'section', 'label': '断面', 'view': 'right', 'section': {'axis': 'x', 'at': 0.5}},
            {'id': 'usb', 'label': 'USB 側', 'view': 'rear-low', 'layers': {'top': 'hide', 'panels': 'hide', 'diffusers': 'hide'}},
            {'id': 'under', 'label': '底の操作部', 'view': 'under', 'notes': True},
            {'id': 'size', 'label': '寸法', 'view': 'front', 'dimensions': True, 'projection': 'orthographic'},
        ],
    }


def main():
    text = json.dumps(definition(), ensure_ascii=False, indent=1) + '\n'
    if '--check' in sys.argv:
        if not STAGE.exists() or STAGE.read_text() != text:
            print('FAIL the stage definition is stale; run circuit/drawings/stage.py', file=sys.stderr)
            return 1
    else:
        STAGE.write_text(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
