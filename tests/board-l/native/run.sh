#!/usr/bin/env bash
# Native KiCad 10.0.6 checks for Board L in the digest-pinned container, without network.
# Exit 0 passed, 1 failed, 4 NOT RUN (no Docker or image). Never read 4 as a pass.
# Usage: tests/board-l/native/run.sh [report-directory]
set -euo pipefail

image='kicad/kicad@sha256:18693567392b80da435f9fa952ce3a3e534c66eb5a6033f5b9c80aa3b19dd3ec'
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)

docker info >/dev/null 2>&1 || { echo 'NOT RUN: Docker is not available'; exit 4; }
docker image inspect "$image" >/dev/null 2>&1 || docker pull --platform linux/amd64 "$image" \
  || { echo 'NOT RUN: the pinned KiCad image could not be pulled'; exit 4; }

work=$(mktemp -d)
trap 'rm -rf -- "${work:?}"' EXIT
for variant in project strict; do
  mkdir -p "$work/$variant"
  cp -r "$root"/hardware/board-l/{boards,symbols,footprints} "$work/$variant/"
done
mkdir "$work/out"
cp "$here/dump_board.py" "$work/"
# The strict copy turns every rule the project ignores into a warning.
python3 -I - "$work/strict/boards/board-l/board-l.kicad_pro" <<'PYTHON'
import json, sys
path = sys.argv[1]
with open(path) as stream:
    project = json.load(stream)
for rules in (project['board']['design_settings']['rule_severities'], project['erc']['rule_severities']):
    rules.update({name: 'warning' for name, level in rules.items() if level == 'ignore'})
with open(path, 'w') as stream:
    json.dump(project, stream)
PYTHON
chmod -R a+rwX "$work"

docker run --rm --network none --platform linux/amd64 -v "$work:/w" "$image" sh -euc '
  kicad-cli version > /w/out/version.txt
  for v in project strict; do
    cd /w/$v/boards/board-l
    kicad-cli sch erc --format json -o /w/out/$v-erc.json board-l.kicad_sch
    kicad-cli pcb drc --refill-zones --schematic-parity --format json -o /w/out/$v-drc.json board-l.kicad_pcb
  done
  cd /w/project/boards/board-l
  kicad-cli sch export netlist --format kicadxml -o /w/out/board-l.xml board-l.kicad_sch
  kicad-cli sch export netlist --format kicadsexpr -o /w/out/board-l.net board-l.kicad_sch
  python3 /w/dump_board.py board-l.kicad_pcb /w/out/pcb.json
  chmod a+r /w/out/*
'
if [ $# -gt 0 ]; then mkdir -p "$1"; cp "$work"/out/* "$1/"; fi

schgen="$root/hardware/board-l/scripts/schgen"
python3 -B "$schgen/verify_netlist.py" board_l_spec "$work/out/board-l.net"
python3 -B "$schgen/verify_power_switch.py" --netlist "$work/out/board-l.net"
python3 -B "$here/check_native.py" "$work/out"
