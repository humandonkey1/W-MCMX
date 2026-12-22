# RAW2 campaign — standing user constraints

Recorded 2026-12-18 (Africa/Algiers). Applies to all future RAW2 cycles (F2/G1 and later), in addition to the standing scope `same_11` + `stdlib` + filename `input.bin` + fixed 11-case minimum-2× gate + empty control reported separately.

1. **No LZ family / no dictionary transforms.** Future pre-registered grids must not include LZ77/LZSS/LZP-style dictionary stages or any sliding-window matcher. Rationale (user, 2026-12-18): such stages are considered foreign to the project ("чужой"), even though implemented from scratch. The completed F1 run (which included `lz77` under a user-approved scope) remains frozen recorded evidence and is not to be rewritten; the constraint is forward-looking only.
2. Permitted mechanism families for future cycles: deltas (byte/word/stride), RLE variants, BWT/MTF family, predictor recodings, and general entropy coders (range/Huffman family), all pure stdlib, general, and without case conditionals.
3. Evidence discipline unchanged: pre-registered plan → freeze → once-only runner → independent audit → predecessor comparison → report → final integrity. No post-result tuning.

Frozen completed cycles (read-only evidence): RAW2, A1, B1, C1, D1, E1, F1.
