"""Positive and drift tests for the P15 source identity.

run: python3 -m unittest discover -s tests/p15 -p 'test_source.py'
"""
import copy
import json
import unittest

import p15_source


class SourceIdentity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract, cls.repo = p15_source.load_contract(), p15_source.upstream_path()
        cls.upstream = p15_source.load_upstream_verifier(cls.repo, cls.contract)
        cls.cache = {}
        cls.record_path = cls.contract['upstream']['record']['path']

    def source(self, overlay=None, revision=None):
        cache = self.cache

        class Overlay(self.upstream.Source):
            def read(self, path):
                if overlay and path in overlay:
                    return overlay[path]
                if (self.commit, path) not in cache:
                    cache[self.commit, path] = super().read(path)
                return cache[self.commit, path]

        return Overlay(self.repo, revision or self.contract['upstream']['revision'])

    def errors(self, overlay=None, revision=None, contract=None):
        return p15_source.verify_source(self.repo, contract or self.contract, self.source(overlay, revision))[0]

    def original(self, path):
        return self.source().read(path)

    def assertRejected(self, errors, needle):
        self.assertTrue(any(needle in e for e in errors), f'{needle!r} not in {errors}')

    def test_pinned_source_matches(self):
        errors, report = p15_source.verify_source(self.repo, self.contract, self.source())
        self.assertEqual(errors, [])
        self.assertEqual({r['role'] for r in report['artifacts']}, set(self.contract['artifacts']))
        self.assertEqual({r['result'] for r in report['artifacts']}, {'MATCH'})

    def test_corrupt_missing_or_truncated_artifact(self):
        for role, artifact in self.contract['artifacts'].items():
            path, data = artifact['path'], self.original(artifact['path'])
            flipped = bytes([data[0] ^ 1]) + data[1:]
            for name, changed, needle in (('flipped', flipped, f'{path}: sha256'),
                                          ('truncated', data[:-1], f'{path}: sha256'),
                                          ('missing', None, f'{path}: missing')):
                with self.subTest(role=role, change=name):
                    self.assertRejected(self.errors({path: changed}), needle)

    def test_replaced_with_another_board(self):
        path = self.contract['artifacts']['pcb']['path']
        other = self.original('boards/board-p/board-p.kicad_pcb')
        self.assertRejected(self.errors({path: other}), f'{path}: sha256')

    def test_record_and_artifact_changed_together(self):
        for role in ('population-cpl', 'schematic-generated', 'nvm-image'):
            with self.subTest(role=role):
                path = self.contract['artifacts'][role]['path']
                data = self.original(path) + b'\n'
                record = json.loads(self.original(self.record_path))
                next(a for a in record['artifacts'] if a['role'] == role)['sha256'] = p15_source.sha256(data)
                errors = self.errors({path: data, self.record_path: json.dumps(record).encode()})
                self.assertRejected(errors, 'not the pinned shared reference')
                self.assertRejected(errors, f'{role}: contract and shared reference name different artifacts')

    def test_stale_revision(self):
        record = json.loads(self.original(self.record_path))
        self.assertRejected(self.errors(revision=record['reviewed_commit']['sha']), 'pinned')

    def test_stale_artifact_bytes(self):
        record = json.loads(self.original(self.record_path))
        path = self.contract['artifacts']['schematic-generated']['path']
        old = self.source(revision=record['frozen_package']['manifest_git_base']).read(path)
        self.assertIsNotNone(old)
        self.assertRejected(self.errors({path: old}), f'{path}: sha256')

    def test_unknown_revision(self):
        contract = copy.deepcopy(self.contract)
        contract['upstream']['revision'] = '0' * 40
        with self.assertRaises(p15_source.SourceError):
            p15_source.verify_source(self.repo, contract)

    def test_replaced_upstream_tools(self):
        for tool in self.contract['upstream']['tools']:
            contract = copy.deepcopy(self.contract)
            contract['upstream']['tools'][tool] = '0' * 64
            with self.subTest(tool=tool):
                if tool == p15_source.VERIFIER:
                    with self.assertRaises(p15_source.SourceError):
                        p15_source.verify_source(self.repo, contract)
                else:
                    self.assertRejected(p15_source.check_nvm(self.repo, contract), 'not the pinned tool')

    def test_physical_claim_needs_evidence(self):
        for group in (lambda c: c['service']['unit_tests'], lambda c: c['physical']):
            contract = copy.deepcopy(self.contract)
            name = next(iter(group(contract)))
            group(contract)[name] = 'PASS'
            with self.subTest(name=name):
                self.assertRejected(self.errors(contract=contract), 'needs recorded evidence')

    def test_nvm_image(self):
        self.assertEqual(p15_source.check_nvm(self.repo, self.contract), [])

    def test_nvm_voltage_policy_change(self):
        contract = copy.deepcopy(self.contract)
        contract['nvm']['decoded']['PDO2']['V'] = 20.0
        self.assertRejected(p15_source.check_nvm(self.repo, contract), 'nvm PDO2')


if __name__ == '__main__':
    unittest.main()
