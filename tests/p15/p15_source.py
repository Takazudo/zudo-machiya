"""Read the pinned P15 inputs from a zudo-pd checkout and verify their identity.

Every byte comes from the Git object store at the pinned revision, never from the checkout's
working files. The upstream verifier does the record checks; this module adds the Machiya pins.
"""
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / 'hardware/p15/contract.json'
VERIFIER = 'scripts/pcb/board-p15/verify-shared-reference.py'
NVM_TOOL = 'scripts/pcb/board-p15/nvm-image.py'
LED_PCB = 'products/led-lamp/boards/board-l/board-l.kicad_pcb'
NATIVE_INPUTS = ('boards/board-p15', 'footprints/kicad/zudo-power.pretty', 'symbols/zudo-pd.kicad_sym',
                 'scripts/schgen/board_p15_spec.py', LED_PCB,
                 'manufacturing/releases/corner-support-review/board-p15')


class SourceError(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_contract():
    return json.loads(CONTRACT.read_text())


def upstream_path():
    return Path(os.environ.get('P15_UPSTREAM', ROOT / '.circuit-cache/upstream/zudo-pd'))


def git(repo, *args):
    run = subprocess.run(['git', '-C', str(repo), *args], capture_output=True)
    if run.returncode:
        raise SourceError(f'git {" ".join(args)} in {repo}: {run.stderr.decode().strip()}')
    return run.stdout


def blob(repo, revision, path):
    return git(repo, 'cat-file', 'blob', f'{revision}:{path}')


def export_tree(repo, revision, paths, destination):
    """Extract tracked files at the revision into an existing directory."""
    with tarfile.open(fileobj=io.BytesIO(git(repo, 'archive', '--format=tar', revision, *paths))) as tar:
        tar.extractall(destination, filter='data')


def load_upstream_verifier(repo, contract):
    """Import the upstream verifier from its pinned bytes."""
    revision = contract['upstream']['revision']
    data = blob(repo, revision, VERIFIER)
    if sha256(data) != contract['upstream']['tools'][VERIFIER]:
        raise SourceError(f'{VERIFIER}: not the pinned verifier')
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'a/b/c/verify_shared_reference.py'
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        spec = importlib.util.spec_from_file_location('verify_shared_reference', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def check_pins(contract, record_bytes, record):
    """Compare the upstream record with the Machiya pins, so both moving together still fails."""
    errors = []
    pinned = contract['upstream']['record']
    if sha256(record_bytes) != pinned['sha256']:
        errors.append(f'{pinned["path"]}: not the pinned shared reference')
    upstream = {a['role']: {'path': a['path'], 'sha256': a['sha256']} for a in record.get('artifacts', [])}
    for role in sorted(set(upstream) | set(contract['artifacts'])):
        if upstream.get(role) != contract['artifacts'].get(role):
            errors.append(f'{role}: contract and shared reference name different artifacts')
    if record.get('module') != contract['board']['name']:
        errors.append(f'record module {record.get("module")!r} is not {contract["board"]["name"]!r}')
    for group in (contract['service']['unit_tests'], contract['physical']):
        errors += [f'{name}: {state!r} needs recorded evidence, expected NOT RUN'
                   for name, state in group.items() if state != 'NOT RUN']
    return errors


def check_nvm(repo, contract):
    """Rebuild the desk image with the upstream tool, then compare the decoded fields. Never writes."""
    revision, errors = contract['upstream']['revision'], []
    if sha256(blob(repo, revision, NVM_TOOL)) != contract['upstream']['tools'][NVM_TOOL]:
        return [f'{NVM_TOOL}: not the pinned tool']
    with tempfile.TemporaryDirectory() as directory:
        export_tree(repo, revision, (NVM_TOOL, 'boards/board-p15/nvm'), directory)
        run = subprocess.run([sys.executable, str(Path(directory) / NVM_TOOL), '--check'],
                             capture_output=True, text=True)
        if run.returncode:
            errors.append(f'nvm-image --check: {run.stdout}{run.stderr}'.strip())
    artifact = contract['artifacts'][contract['nvm']['image_role']]
    if len(blob(repo, revision, artifact['path'])) != contract['nvm']['bytes']:
        errors.append('nvm image length differs')
    decoded = json.loads(blob(repo, revision, contract['artifacts']['nvm-decode']['path']))['decoded']
    for name, want in contract['nvm']['decoded'].items():
        got = decoded.get(name)
        if isinstance(want, dict):
            got = {key: got.get(key) for key in want}
        if got != want:
            errors.append(f'nvm {name}: {got} != {want}')
    return errors


def verify_source(repo, contract, source=None):
    """Return every identity error. `source` lets tests overlay bytes on the pinned revision."""
    revision = contract['upstream']['revision']
    upstream = load_upstream_verifier(repo, contract)
    source = source or upstream.Source(repo, revision)
    if source.commit != revision:
        return [f'selected {source.commit}, pinned {revision}'], {}
    record_bytes = source.read(contract['upstream']['record']['path'])
    if record_bytes is None:
        return ['shared reference missing'], {}
    record = json.loads(record_bytes)
    errors, report = upstream.verify(source, record)
    return errors + check_pins(contract, record_bytes, record), report
