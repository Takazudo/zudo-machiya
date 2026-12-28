"""Break one protection at a time in a scratch copy; the host tests must notice each one.

Usage: firmware_mutations.py SCRATCH_COPY_OF_FIRMWARE_BOARD_L
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys

TESTS = 'test_lamp_target test_board_policy test_board_samples test_reinitialize_off'
MUTATIONS = [
    ('reset latch ignored', 'board_policy.c', 'd.refusals |= BOOT_REFUSE_RESET_LATCH;', 'd.refusals |= 0u;'),
    ('abnormal resets not counted', 'board_policy.c', 'bool counts = kind == RESET_ABNORMAL;', 'bool counts = false;'),
    ('disabled brown-out reset accepted', 'board_policy.c', 'refusals |= BOOT_REFUSE_BOR_DISABLED;', 'refusals |= 0u;'),
    ('clock failure accepted', 'board_policy.c', 'd.refusals |= BOOT_REFUSE_CLOCK;', 'd.refusals |= 0u;'),
    ('critical temperature lit', 'board_samples.c', 'out->allows_light = raw > NTC_CRITICAL_CODE;', 'out->allows_light = true;'),
    ('open thermistor treated as cold', 'board_samples.c', 'if (raw >= NTC_OPEN_CODE || raw > KNOB_ADC_MAX)', 'if (raw > KNOB_ADC_MAX)'),
    ('no thermal derating', 'board_samples.c', 'raw >= NTC_DERATE_CODE ? LAMP_FULL', 'raw > 0u ? LAMP_FULL'),
    ('failed ADC conversion used', 'board_samples.c', ' || !p.ok)', ')'),
    ('output before initialization', 'lamp_target.c', 'if (!t->initialized) {', 'if (false) {'),
    ('start without forcing OFF', 'lamp_target.c', 't->port.force_off();\n    t->output_enabled = false;\n    t->initialized = false;',
     't->output_enabled = false;\n    t->initialized = false;'),
    ('CTRL ceiling raised', 'board_l_proposal.h', '#define CTRL_FULL_CCR 2407u', '#define CTRL_FULL_CCR 3200u'),
    ('register write above the ceiling', 'board_l_proposal.h', 'return ccr <= CTRL_FULL_CCR;', 'return ccr <= CTRL_PERIOD_TICKS;'),
]


def run(source, index):
    name, file, old, new = MUTATIONS[index]
    copy = source.parent / f'mutation-{index}' / 'board-l'
    shutil.copytree(source, copy, ignore=shutil.ignore_patterns('build'))
    path = copy / 'target' / file
    text = path.read_text()
    if text.count(old) != 1:
        return name, f'INVALID: pattern occurs {text.count(old)} times'
    path.write_text(text.replace(old, new))
    result = subprocess.run(['make', '-s', '-C', str(copy / 'target'), 'target-host-test',
                             f'TARGET_TESTS={TESTS}'], capture_output=True, text=True)
    if result.returncode == 0:
        return name, 'SURVIVED'
    # A compile error would prove nothing: the test binary itself must have reported failures.
    return name, 'caught' if 'FAIL' in result.stdout and 'error:' not in result.stderr else \
        'INVALID: ' + (result.stderr or result.stdout)[-400:]


def main():
    source = Path(sys.argv[1]).resolve()
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(lambda i: run(source, i), range(len(MUTATIONS))))
    bad = [r for r in results if r[1] != 'caught']
    for name, outcome in bad:
        print(f'FAIL {name}: {outcome}')
    print(f'{"FAIL" if bad else "PASS"}: {len(results) - len(bad)} of {len(results)} firmware faults caught')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
