# RAW2-J1 pre-freeze corrections

All items below were corrected before `plan-freeze.json` was written. No final
corpus input was compressed by the candidate before the freeze.

1. **Prototype decode-dispatch fix (before first prototype execution)**: the
   first draft applied the `freqmap` permutation-table validation to every
   non-`freqmap` stage in `stage_decode`; it was restructured so the table
   check and 256-byte prefix apply only to `freqmap`/`freqmap+rle2`. All
   known vectors were hand-checked before the run (freqmap
   `02 02 01` -> table `02 01 00 ...` + `00 00 01`; freqmap+rle2
   `02 02 02` -> `...03 00 03`; split8 `01..09` -> `09 01 09 02..08`;
   delta16+split2 `02 00 01 00` -> `04 02 ff 00 ff`; split2+ddelta
   `01 02 03` -> `03 01 01 02`; bitplane+delta eight zeros -> `08`+8 zeros).
   The prototype passed 95 vectors × 6 stages = 582 operations on its first
   execution after this pre-run fix. This file is hashed at freeze; any
   further pre-freeze correction will be appended here before
   `plan-freeze.json` is written.
2. **Plan typo note**: `RAW2J1-PLAN.md` selection paragraph contains a
   stray edit artifact ("all 2,946... 2,940 probes") — the operative count is
   **2,940** as stated everywhere else (35 × 7 × 12). No grid or contract
   change; recorded here because the plan file is hashed at freeze.
3. **Test operation count note**: the synthetic test operation count is
   computed by the test (never hard-coded). Both pre-freeze executions must
   report the same count; the freeze utility enforces equality.

4. **Freeze required-file list fix (before `plan-freeze.json` was written)**: the
   first freeze attempt aborted on a missing required file
   (`w-mcmx-raw2g1/freeze-console.log`) before any manifest was written — G1,
   H1 and I1 have no `freeze-console.log` sidecar (their freezes were logged
   through other channels). The three root lists were corrected and the pinned
   count fixed at **226 required files** (J1 core 7 + prior cycles 205 +
   corpus 13 + constraints 1). The freeze utility refuses to overwrite an
   existing `plan-freeze.json`, so the corrected freeze is the operative
   once-only freeze of this cycle.

Nothing else changed after the plan was written: the 35×7 grid, R2J1 header
layout, new-stage framing, no-LZ constraint, selection rule, gate, and corpus
remain exactly as pre-registered.
