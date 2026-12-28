"""Verify the pinned, unchanged P15 r1 board for Machiya.

usage: python3 tests/p15/verify.py [--native] [--report PATH]

Reads zudo-pd at the revision pinned in hardware/p15/contract.json from P15_UPSTREAM, or from
.circuit-cache/upstream/zudo-pd. --native also runs KiCad in the pinned container on isolated copies.
Exit 0 = every requested check passed, 1 = failed, 4 = Docker or the pinned image is unavailable.
A pass covers source identity and CAD data only, never a programmed or physical board.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import p15_native
import p15_source


def image_ready(image):
    return shutil.which('docker') and not subprocess.run(['docker', 'image', 'inspect', image],
                                                         capture_output=True).returncode


def summary(result):
    counts = {}
    for name in p15_native.CHECKS:
        check = result[name]
        counts[name] = {'warnings': dict(sorted(Counter(f['type'] for f in check['violations']).items())),
                        'errors': sum(f['severity'] == 'error' for f in check['violations']),
                        'ignored_rules': check['ignored_rules']}
        if 'parity' in check:
            counts[name] |= {'unconnected': len(check['unconnected']),
                             'schematic_parity': dict(Counter(f['type'] for f in check['parity']))}
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--native', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    contract, repo = p15_source.load_contract(), p15_source.upstream_path()

    try:
        identity, upstream_report = p15_source.verify_source(repo, contract)
        areas = {'source_identity': identity, 'nvm_image': p15_source.check_nvm(repo, contract)}
    except p15_source.SourceError as error:
        print(f'FAIL source: {error}\nFetch zudo-pd first; see hardware/p15/README.md', file=sys.stderr)
        return 1
    report = {'schema': 'zudo-machiya/p15-verification/1',
              'scope': 'source identity and CAD data only; no programmed or physical acceptance',
              'upstream_revision': contract['upstream']['revision'],
              'artifacts': {row['role']: {'sha256': row['actual'], 'result': row['result']}
                            for row in upstream_report.get('artifacts', []) if 'actual' in row}}

    if args.native:
        if not image_ready(contract['kicad']['image']):
            print(f'NOT RUN native: docker or {contract["kicad"]["image"]} is unavailable', file=sys.stderr)
            return 4
        with tempfile.TemporaryDirectory() as directory:
            Path(directory).chmod(0o755)
            p15_source.export_tree(repo, contract['upstream']['revision'], p15_source.NATIVE_INPUTS, directory)
            result = p15_native.probe(directory, contract, 'full')
            areas |= p15_native.judge(result, directory, contract, json.loads(p15_native.REVIEW.read_text()))
        report['kicad'] = {'image': contract['kicad']['image'], 'version': result['kicad_version'],
                           'checks': summary(result)}
    else:
        print('NOT RUN native: pass --native to run KiCad')

    report['results'] = {area: 'FAIL' if errors else 'PASS' for area, errors in areas.items()}
    report['physical'] = contract['physical'] | contract['service']['unit_tests']
    for area, errors in areas.items():
        print(f'{report["results"][area]} {area}')
        for error in errors:
            print(f'     {error}', file=sys.stderr)
    print('NOT RUN physical: unit identity, P15-NVM-1 to P15-NVM-7, seating and power')
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 1 if any(areas.values()) else 0


if __name__ == '__main__':
    sys.exit(main())
