---
name: component-stusb4500qtr
description: Audit the exact STUSB4500QTR USB PD sink controller on the P15. Use for PD contract, NVM image, VBEN, ATT/PDOK, CC termination, absolute maximum or first-power questions involving U1 or C2678061.
---

# STUSB4500QTR USB PD controller

Board L must stay disconnected until the unit passes P15-NVM-1 to P15-NVM-7. The pinned NVM image is not evidence that a received unit carries it.

Run `pnpm circuit:check` and read every JSON file in this bundle first. Resolve parts by exact MPN or LCSC code. Never fill a gap from a family sheet, a same-name part or memory, and keep `NEEDS BENCH` and `UNSOURCED` as they are.

The evidence was imported from [zudo-pd](https://github.com/Takazudo/zudo-pd) at `f700caa21759c2ef99a6296e100664f996eb4b43`. Facts about other boards were left out, and the net facts were rebuilt from the Board L and P15 r1 schematic specifications. No source document was downloaded again for the import, so retrieval dates are those of the original audit.
