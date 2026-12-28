"""Native KiCad checks on the pinned board and on deliberately damaged copies.

run: python3 -m unittest discover -s tests/p15 -p 'test_native.py'
Needs Docker and the image pinned in hardware/p15/contract.json. Missing tools fail, never skip.
"""
import copy
import json
import re
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import p15_native
import p15_source

PCB = 'boards/board-p15/board-p15-draft.kicad_pcb'
PROJECT = 'boards/board-p15/board-p15-draft.kicad_pro'
SCHEMATIC = 'boards/board-p15/board-p15.kicad_sch'
HISTORICAL = 'boards/board-p/board-p.kicad_pcb'


def block(text, anchor):
    """Return the span of the s-expression that starts at `anchor`."""
    start, depth = text.index(anchor), 0
    for token in re.finditer(r'"(?:\\.|[^"\\])*"|[()]', text[start:]):
        depth += {'(': 1, ')': -1}.get(token.group(), 0)
        if depth == 0:
            return start, start + token.end()
    raise ValueError(anchor)


def edit(path, anchor, change):
    text = path.read_text()
    start, end = block(text, anchor)
    changed = change(text[start:end])
    assert changed != text[start:end], anchor
    path.write_text(text[:start] + changed + text[end:])


def swap(a, b):
    return lambda text: text.replace(a, '\0').replace(b, a).replace('\0', b)


def swap_output_signals(root):
    edit(root / PCB, '(footprint "zudo-pd:HDR-TH_6P-P2.54-V-M"', swap('(net "ATT")', '(net "PDOK")'))


def turn_output_header(root):
    edit(root / PCB, '(footprint "zudo-pd:HDR-TH_6P-P2.54-V-M"', lambda t: t.replace('(at 12.9 37.7)', '(at 12.9 37.7 180)', 1))


def move_mount(root):
    edit(root / PCB, '(footprint "MountingHole:MountingHole_3.2mm_M3"',
         lambda t: re.sub(r'\(at ([\d.]+) ([\d.]+)\)', lambda m: f'(at {float(m[1]) + 0.5} {m[2]})', t, count=1))


def rename_schematic_label(root):
    edit(root / SCHEMATIC, '(global_label "ATT"', lambda t: t.replace('"ATT"', '"PDOK"', 1))


def remove_track(root):
    path = root / PCB
    text, count = re.subn(r'\t\(segment\n(?:\t\t.*\n)*?\t\t\(net "VDD_MID"\)\n(?:\t\t.*\n)*?\t\)\n', '', path.read_text())
    assert count, 'no VDD_MID track'
    path.write_text(text)


def silence_rule(root):
    path = root / PROJECT
    data = json.loads(path.read_text())
    data['board']['design_settings']['rule_severities']['silk_over_copper'] = 'ignore'
    path.write_text(json.dumps(data))


def replace_with_historical_board(root):
    shutil.copyfile(root / HISTORICAL, root / PCB)


def truncate(root):
    data = (root / PCB).read_bytes()
    (root / PCB).write_bytes(data[:len(data) // 2])


SCENARIOS = {
    'pinned': (None, 'full'),
    'removed track': (remove_track, 'full'),
    'silenced rule': (silence_rule, 'full'),
    'swapped output signals': (swap_output_signals, 'nets'),
    'turned output header': (turn_output_header, 'nets'),
    'moved mount': (move_mount, 'nets'),
    'renamed schematic label': (rename_schematic_label, 'nets'),
    'historical board': (replace_with_historical_board, 'nets'),
    'truncated board': (truncate, 'nets'),
}


class NativeBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = p15_source.load_contract()
        cls.review = json.loads(p15_native.REVIEW.read_text())
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        base = Path(temporary.name)
        base.chmod(0o755)
        cls.pinned = base / 'pinned'
        cls.pinned.mkdir()
        p15_source.export_tree(p15_source.upstream_path(), cls.contract['upstream']['revision'],
                               (*p15_source.NATIVE_INPUTS, HISTORICAL), cls.pinned)

        def run(name):
            mutate, mode = SCENARIOS[name]
            root = cls.pinned
            if mutate:
                root = base / name.replace(' ', '-')
                shutil.copytree(cls.pinned, root)
                mutate(root)
            try:
                return p15_native.probe(root, cls.contract, mode)
            except RuntimeError as error:
                return error

        with ThreadPoolExecutor(3) as pool:
            cls.results = dict(zip(SCENARIOS, pool.map(run, SCENARIOS)))

    def judge(self, name, contract=None):
        result = self.results[name]
        if isinstance(result, Exception):
            raise result
        review = self.review if SCENARIOS[name][1] == 'full' else None
        return p15_native.judge(result, self.pinned, contract or self.contract, review)

    def assertFails(self, areas, area, needle=''):
        self.assertTrue(any(needle in e for e in areas[area]), f'{needle!r} not in {area}: {areas[area]}')

    def test_pinned_board_passes(self):
        self.assertEqual({k: v for k, v in self.judge('pinned').items() if v}, {})

    def test_swapped_output_signals(self):
        areas = self.judge('swapped output signals')
        for area in ('connectivity', 'board', 'mate'):
            self.assertFails(areas, area)

    def test_turned_output_header(self):
        areas = self.judge('turned output header')
        self.assertFails(areas, 'board', 'JOUT1 rotation')
        self.assertFails(areas, 'mate', 'not aligned')
        self.assertFails(areas, 'population', 'JOUT1')

    def test_moved_mount(self):
        self.assertFails(self.judge('moved mount'), 'board', 'MH')

    def test_renamed_schematic_label(self):
        self.assertFails(self.judge('renamed schematic label'), 'connectivity')

    def test_removed_track(self):
        self.assertFails(self.judge('removed track'), 'findings', 'unconnected')

    def test_silenced_rule(self):
        areas = self.judge('silenced rule')
        self.assertFails(areas, 'findings', 'ignored rules changed')
        self.assertFails(areas, 'findings', 'reviewed but absent')

    def test_historical_board_is_not_p15(self):
        areas = self.judge('historical board')
        self.assertFails(areas, 'connectivity')
        self.assertFails(areas, 'board', 'back silk')

    def test_truncated_board(self):
        self.assertIsInstance(self.results['truncated board'], RuntimeError)

    def test_wrong_kicad_version(self):
        contract = copy.deepcopy(self.contract)
        contract['kicad']['version'] = '9.0.2'
        self.assertFails(self.judge('pinned', contract), 'version')

    def findings_with(self, change):
        result = copy.deepcopy(self.results['pinned'])
        change(result)
        return {'findings': p15_native.check_findings(result, self.review)}

    def test_finding_changes_need_review(self):
        def add(result):
            extra = copy.deepcopy(result['drc']['violations'][0])
            extra['items'][0]['description'] = 'Footprint X1'
            result['drc']['violations'].append(extra)

        def duplicate(result):
            result['drc']['violations'].append(result['drc']['violations'][0])

        def escalate(result):
            result['erc']['violations'][0]['severity'] = 'error'

        def exclude(result):
            result['drc']['violations'][0]['excluded'] = True

        for change, needle in ((add, 'not reviewed'), (duplicate, '49 findings'), (escalate, 'error'),
                               (exclude, 'excluded'), (lambda r: r['erc']['violations'].pop(), 'reviewed but absent')):
            with self.subTest(needle=needle):
                self.assertFails(self.findings_with(change), 'findings', needle)

    def test_population_changes(self):
        release = self.pinned / 'manufacturing/releases/corner-support-review/board-p15'
        spec, facts = p15_native.load_spec(self.pinned), self.results['pinned']['board']
        bom, cpl = (release / 'bom.csv').read_text(), (release / 'cpl.csv').read_text()
        for name, changed_bom, changed_cpl, needle in (
                ('substituted part', bom.replace('C74561', 'C89653'), cpl, 'BOM'),
                ('turned diode', bom, cpl.replace('D5,22.2500mm,-10.0800mm,Top,0', 'D5,22.2500mm,-10.0800mm,Top,180'), 'D5'),
                ('missing part', bom, '\n'.join(l for l in cpl.splitlines() if not l.startswith('D9,')), 'D9')):
            with self.subTest(name):
                self.assertNotEqual((changed_bom, changed_cpl), (bom, cpl))
                errors = p15_native.check_population(facts, spec, self.contract, changed_bom, changed_cpl)
                self.assertFails({'population': errors}, 'population', needle)


if __name__ == '__main__':
    unittest.main()
