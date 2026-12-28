"""Runs inside the KiCad container: dump placement and pad nets with KiCad's own parser."""
import json
import sys

import pcbnew

board = pcbnew.LoadBoard(sys.argv[1])
result = []
for fp in board.GetFootprints():
    result.append({'ref': fp.GetReference(), 'dnp': fp.IsDNP(),
                   'pads': [[p.GetNumber(), p.GetNetname()] for p in fp.Pads()]})
with open(sys.argv[2], 'w') as stream:
    json.dump(result, stream)
