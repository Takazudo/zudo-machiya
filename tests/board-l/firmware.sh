#!/usr/bin/env bash
# Board L firmware: host tests, fault mutations, and a build-only target image.
# There is no flash step and none may be added here.
# Exit 0 passed, 1 failed, 4 NOT RUN (arm-none-eabi-gcc 13.2.1 missing; host part still ran).
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "${work:?}"' EXIT
cp -r "$root/firmware/board-l" "$work/"
target="$work/board-l/target"

make -s -C "$target" host-test
cp "$here/test_reinitialize_off.c" "$target/test/"
make -s -C "$target" target-host-test \
  TARGET_TESTS='test_lamp_target test_board_policy test_board_samples test_reinitialize_off'
python3 -B "$here/firmware_mutations.py" "$work/board-l"

if [ "$(arm-none-eabi-gcc -dumpversion 2>/dev/null)" != 13.2.1 ]; then
  echo 'NOT RUN: target build needs arm-none-eabi-gcc 13.2.1 on PATH'; exit 4
fi
make -s -C "$target" clean
make -s -C "$target" >"$work/build.log" 2>&1 || { cat "$work/build.log"; exit 1; }
make -s -C "$target" v72-objects
echo "PASS: $(find "$target/build/v72" -name '*.o' | wc -l) V72 units cross-compile"
# Without -s: the check counts the compile lines that make prints.
make -C "$target" check-incremental | grep "^check-incremental:"
python3 -B - "$target/build" "$here/fixtures/firmware-images.json" <<'PYTHON'
import hashlib, json, subprocess, sys
build, known = sys.argv[1], json.load(open(sys.argv[2]))
receipt = json.load(open(build + '/board-l-skeleton.receipt.json'))
subprocess.run(['arm-none-eabi-objcopy', '-O', 'binary', build + '/board-l-skeleton.elf', build + '/check.bin'], check=True)
image = open(build + '/check.bin', 'rb').read()
got = {'bytes': len(image), 'sha256': hashlib.sha256(image).hexdigest()}
compiler = receipt['toolchain']['version_line']
want = known['images'].get(compiler)
if got != want or receipt['artifacts']['loadable_image_sha256'] != got['sha256'] \
        or receipt['ctrl_ceiling']['CTRL_FULL_CCR'] != 2407:
    sys.exit(f'FAIL: {compiler} built {got}, recorded {want}')
print(f'PASS: build only, never flashed: {got["bytes"]} bytes, SHA-256 {got["sha256"]}, {compiler}')
PYTHON
