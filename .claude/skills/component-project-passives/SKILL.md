---
name: component-project-passives
description: Audit the exact resistors and capacitors shared by the P15 and Board L. Use for value, tolerance, voltage, power, DC bias or placement questions about C13585, C14663, C15849, C25803, C17414, C4216, C22775, C22807, C23179, C21189, C21190 or C23186.
---

# Shared resistors and capacitors

Capacitance under DC bias is typical data. Do not use the nominal value as a guaranteed minimum.

Run `pnpm circuit:check` and read every JSON file in this bundle first. Resolve parts by exact MPN or LCSC code. Never fill a gap from a family sheet, a same-name part or memory, and keep `NEEDS BENCH` and `UNSOURCED` as they are.

The evidence was imported from [zudo-pd](https://github.com/Takazudo/zudo-pd) at `f700caa21759c2ef99a6296e100664f996eb4b43`. Facts about other boards were left out, and the net facts were rebuilt from the Board L and P15 r1 schematic specifications. No source document was downloaded again for the import, so retrieval dates are those of the original audit.
