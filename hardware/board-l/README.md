# Board L: LED driver, control and LED array

This is the editable source of Board L, ported from
[`Takazudo/zudo-pd`](https://github.com/Takazudo/zudo-pd) at
`f700caa21759c2ef99a6296e100664f996eb4b43` (`products/led-lamp`). The firmware is in
[`firmware/board-l`](../../firmware/board-l/README.md) and the checks are in
[`tests/board-l`](../../tests/board-l/README.md).

Everything here is desk evidence. No Board L has been powered, programmed, measured or
accepted for Machiya, and nothing here approves an order.

## Layout

| Path | Content |
| --- | --- |
| `scripts/schgen/board_l_spec.py` | Source of truth for parts, order codes, nets, NC and DNP |
| `scripts/schgen/gen_schematic.py` | Regenerates the schematic from the spec |
| `boards/board-l/` | KiCad 10 project, generated schematic, hand-routed PCB |
| `symbols/`, `footprints/` | Project library, limited to the 21 footprints Board L uses |
| `analysis/led-margin-52/` | LED peak-current calculation behind the firmware CTRL ceiling |
| `port-manifest.json` | Upstream path and SHA-256 of all 144 ported files, plus the current SHA-256 and reason for each change |

The directory keeps the upstream relative layout, so 134 files are byte-identical and stay
comparable. Edit the spec, never the generated schematic:

```sh
python3 -B hardware/board-l/scripts/schgen/gen_schematic.py board_l_spec
```

## Ten files changed

- **`board-l.kicad_pcb`:** the `LCSC Part` field of 20 footprints named the wrong part.
  Affected: C13, C15–C18, C20–C22, C24, R21, R27, R30–R37 and RT1. The `LCSC` field, the
  spec and the 2026-09-19 BOM already agreed with each other, so the field now matches them.
  No copper, pad, position or population changed.
- **Six shared footprints** (C0603, C0805, C1206, R0603, R0805, R2512): this is where the
  wrong codes came from. Each land was imported with the code of one arbitrary part, which
  every other part placed on it inherited. The field is gone, so the spec supplies the code.
- **`verify_power_switch.py`:** no longer compares a second footprint copy that was not ported.
- **Two firmware READMEs:** a note at the top says which upstream statements, such as CI coverage,
  do not apply here.

## Compared with the boards ordered on 2026-09-19

Tracks, vias, the zone, board-level rectangles, mounting holes, placement, rotation, side and pad
nets are identical. BOM codes match the spec, and CPL positions match the PCB. The CPL turns RV1 by
180° as an assembler-side correction; it is not a footprint rotation.

Two differences remain, apart from the file paths of the 3D models:

- **J3 (SWD header) was ordered fitted, but the current source marks it DNP, "hand-fit".** This is
  a decision, not an error. Whether received boards carry it is unknown until someone looks.
- **SW2 has one zero-length back-silkscreen line at (4.4, −0.98) that the ordered file lacks.**
  Upstream removed it from the release copy because KiCad 10.0.0 exported it as an invalid Gerber
  aperture. The source keeps it, as upstream does. Handle it again before any new Gerber export.

## Electrical limits to keep in view

Figures come from the upstream component records and `analysis/led-margin-52`. Machiya's own
component evidence is not built yet.

| Limit | Status |
| --- | --- |
| LED forward current, 90 mA absolute maximum | At full CTRL with RS1 = 200 mΩ, the calculated worst branch peaks at 88.6–96.9 mA. The hardware alone does not guarantee the limit |
| CTRL ceiling, 2407/3200 (75.2 %) | Holds that branch to 81 mA using the AL8860's *typical* CTRL curve. Defence in depth, not a guarantee |
| AL8860 duty, 25–75 % recommended | About 77 % calculated at the design point |
| V15 rail | AL8860 40 V and AP63203 32 V recommended maximum. The clamp waveform is unmeasured |
| CTRL held low in reset by R21 | No guaranteed maximum CTRL source current is published. Needs a TP1 measurement |
| NTC to LED temperature | The correlation is unmeasured |

## Not ported

- **3D models.** They come from suppliers or derive from supplier files, and their
  redistribution terms are not established. The PCB still names them, so KiCad's 3D view shows
  bare lands. The fit work in issue #8 can read them from the pinned upstream revision.
- **Gerbers, BOM and CPL files.** `tests/board-l/fixtures` keeps only the facts needed to compare.
- **The 2026-10-06 bring-up firmware.** It has no CTRL ceiling and must not run at full knob
  on 200 mΩ boards.
- **Board P and SWD adapter files.** Machiya uses the shared P15 board instead. Its mating with
  Board L is checked in issue #8.

Links inside the firmware documents still point to upstream paths.

## Licence

The upstream repository has no licence file. Both repositories have the same owner, and this
directory adds no licence grant. Several symbols and footprints were imported with `easyeda2kicad`.
