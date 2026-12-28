---
name: component-al8860mp-13
description: Audit the exact AL8860MP-13 LED driver stage with RLP25FEER200, FXL0630-330-M and the R+O SS26. Use for LED current, CTRL dimming, duty, ripple, inductor, sense resistor or catch diode questions involving U2, RS1, L1 or D11.
---

# AL8860MP-13 LED power stage

Keep the 40 V recommended input apart from the 42 V absolute maximum. The CTRL transfer curve and the hysteresis are typical data, so no firmware ceiling guarantees LED current.

Run `pnpm circuit:check` and read every JSON file in this bundle first. Resolve parts by exact MPN or LCSC code. Never fill a gap from a family sheet, a same-name part or memory, and keep `NEEDS BENCH` and `UNSOURCED` as they are.

The evidence was imported from [zudo-pd](https://github.com/Takazudo/zudo-pd) at `f700caa21759c2ef99a6296e100664f996eb4b43`. Facts about other boards were left out, and the net facts were rebuilt from the Board L and P15 r1 schematic specifications. No source document was downloaded again for the import, so retrieval dates are those of the original audit.
