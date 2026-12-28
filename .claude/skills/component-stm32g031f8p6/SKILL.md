---
name: component-stm32g031f8p6
description: Audit the exact STM32G031F8P6 on Board L and its PZ254V-11-05P SWD header. Use for pin mux, ADC, timer, reset, boot option bytes, debug or header population questions involving U3, J3, C529334 or C492404.
---

# STM32G031F8P6 controller

No board has been programmed. Read the option bytes before writing them, and inspect whether J3 is fitted.

Run `pnpm circuit:check` and read every JSON file in this bundle first. Resolve parts by exact MPN or LCSC code. Never fill a gap from a family sheet, a same-name part or memory, and keep `NEEDS BENCH` and `UNSOURCED` as they are.

The evidence was imported from [zudo-pd](https://github.com/Takazudo/zudo-pd) at `f700caa21759c2ef99a6296e100664f996eb4b43`. Facts about other boards were left out, and the net facts were rebuilt from the Board L and P15 r1 schematic specifications. No source document was downloaded again for the import, so retrieval dates are those of the original audit.
