# Board L checks

| Command, from the repository root | Needs | Covers |
| --- | --- | --- |
| `python3 -B -W ignore::ResourceWarning -m unittest discover -s tests/board-l` | Python 3 | Port hashes, order codes, DNP, pads, nets, NC, copper, footprint graphics and placement against the ordered board, BOM/CPL, schematic regeneration, firmware pin map, CTRL ceiling, and a negative case for each kind of check |
| `tests/board-l/native/run.sh [report-dir]` | Docker | KiCad 10.0.6 ERC, DRC with refilled zones, schematic parity, netlist against the spec, and PCB pads against the schematic netlist |
| `tests/board-l/firmware.sh` | C compiler, `arm-none-eabi-gcc` 13.2.1 | Host tests, 12 injected faults, 33 cross-compiled units, incremental build, and a build-only image |

The two scripts exit 4 when a tool is missing. That means **not run**, never passed.

## KiCad

`run.sh` uses the container
`kicad/kicad@sha256:18693567392b80da435f9fa952ce3a3e534c66eb5a6033f5b9c80aa3b19dd3ec`
without network access, on a scratch copy. It checks the project twice: once as configured, and
once with every ignored rule turned into a warning.

[`fixtures/known-findings.json`](fixtures/known-findings.json) lists each warning with its review.
The check fails on any new or vanished finding, not on a changed count.

| Result on 2026-12-28 | Count |
| --- | --- |
| Errors, unrouted items, parity items | 0 |
| ERC: J2 symbol pins typed "Unspecified" | 6 |
| DRC: silkscreen overlap or silkscreen over a mask opening | 58 |
| Strict DRC only: J4 and TP1 have no courtyard; one BST track ends 0.096 mm off its via centre | 3 |

The silkscreen warnings are real: several reference texts will be hard to read on the board. They
were left alone to avoid changing artwork in a port. Footprint graphics equal the ordered board
except for one zero-length SW2 line, described in the
[hardware README](../../hardware/board-l/README.md#compared-with-the-boards-ordered-on-2026-09-19).

## Firmware

Both 13.2.1 distributions build, and give different images from the same sources.
[`fixtures/firmware-images.json`](fixtures/firmware-images.json) records each.

| Distribution | Image |
| --- | --- |
| Arm GNU Toolchain 13.2.rel1 from developer.arm.com | 10636 bytes, `63fdad06…` |
| Ubuntu 24.04 package `15:13.2.rel1-2` | 10908 bytes, `421e5b6d…`, equal to the upstream receipt |

Choose one before any image is flashed, because the receipt hash identifies the image.

`firmware_mutations.py` removes one protection at a time and requires a host test to fail. The
upstream tests missed one case, a lit lamp being initialized again, so `test_reinitialize_off.c`
covers it.

`make verify-regs` and `verify/check_vectors.py` also passed on 2026-12-28 against the ST and ARM
commits in [`SOURCES.md`](../../firmware/board-l/target/SOURCES.md). They need those repositories,
so no script here runs them.

## Not run

Power-up, flashing, option bytes, CTRL glitch at reset, LED current, heat, dimming, knob
direction, and the identity and population of received boards. Host tests use a simulated output
port and cannot show any of these.
