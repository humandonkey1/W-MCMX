# RAW2-J1 pre-registered plan — symbol-remap and deeper plane pipelines, no LZ

Status: pre-registered before candidate testing and freeze. Cycle root
`/home/user/w-mcmx-raw2j1/`. Scope: same finite 12-case corpus as
RAW2/F1/G1/H1/I1 (`/home/user/w-mcmx-raw2-best-effort/corpus`, `input.bin`),
stdlib only, **no LZ-family stages** (standing user constraint recorded in
`/home/user/RAW2-CAMPAIGN-CONSTRAINTS.md`). Claims are limited to finite
same-corpus native regression evidence; no universal, independent-validation,
or canonical WASM/JS claims.

## Why these mechanisms (measured motivation from RAW2-G1/H1/I1)

Measured wins so far: `bwt+mtf+rle2` (text/table/records), `bitplane`
(image 4475→3511→1415), `split2+delta` (mixed 6235→6115). Stubborn cases:
`audio-pcm.raw` (1091, `delta16/xz-6`), `source.cpp` (975) and
`structured.bin` (1179) at `identity/xz-6`. J1 adds six no-LZ stages
(transform IDs 29..34) aimed exactly there:

29. `freqmap` — deterministic order-0 frequency remapping. Count the byte
    histogram; order symbols by (count descending, symbol ascending); emit
    the 256-byte permutation `table` (`table[new] = old`) followed by the
    remapped data (`forward[old] = new`). Decoder validates `table` is a
    permutation of 0..255 and maps back. Mechanism: concentrates the dominant
    symbol near 0x00 for downstream coders.
30. `freqmap+rle2` — remap then zero-run coding: `table[256] + ULEB128(N) +
    rle2(forward-mapped x)`; decoder expands exactly N symbols and unmaps.
    Mechanism: dominant-symbol runs become cheap zero runs.
31. `split8` — deinterleave by index mod 8; framing `ULEB128(N) + x[0::8] +
    ... + x[7::8]`; per-stream lengths derivable from N.
32. `split2+ddelta` — deinterleave mod 2, then G1 `ddelta` (double-delta,
    length-preserving) on each stream: `ULEB128(N) + ddelta(s0) + ddelta(s1)`.
    Mechanism candidate: second differences of smooth 8-bit planes.
33. `delta16+split2` — H1 `delta16` (length-preserving) then deinterleave the
    delta stream mod 2: `ULEB128(N) + delta16(x)[0::2] + delta16(x)[1::2]`.
    Mechanism candidate: separates low/high bytes of16-bit deltas for
    `audio-pcm.raw`/`mixed.raw`.
34. `bitplane+delta` — H1 `bitplane` then G1 byte-wise `delta` over the plane
    bytes: `ULEB128(N) + delta(bitplane(x))`; planes expand to `8*ceil(N/8)`
    bytes (derivable from N).

All stages 0..28 keep their F1/G1/H1/I1 contracts bit-for-bit (shared stage
code kept verbatim); the range-coder contract is unchanged.

## Grid, header, probes

- Transforms 0..34 (35 total) × codecs 0..6 = 245 probes per case =
  **2,940 probes** over 12 cases. Probe index `transform*7 + codec` = 0..244.
- R2J1 header: `[u8 header_probe_id][ULEB128 filename_length][filename][payload]`;
  header probe id = `transform*4 + codec_group` = 0..139 (140 valid),
  140..255 reserved and rejected. Format `R2J1`, encoder `RAW2-J1`,
  extension `.r2j1`.
- Selection: strictly smallest complete archive including compact header and
  actual filename `input.bin`; earliest probe wins ties; runner re-verifies
  the minimum/earliest-tie rule on all 2,946... 2,940 probes.
- Gate and criterion unchanged (12/12 exact bytes+`input.bin`; `N >= 2*C` on
  the 11 non-empty cases; `empty.bin` control excluded by explicit user
  selection). Exit 0/1/2/3 contract as in prior cycles.

## Expected operation counts

12 candidate compress calls; 2,940 probe encodes; 2,940 candidate
self-decodes; 2,940 runner decodes; independent audit decodes 2,940 probes
(420 raw + 2,520 compressed). Evidence: 2,940×2 + 48 = 5,928 case files.
Synthetic prototype (before plan freeze): 95 vectors × 6 new stages = 582
operations under `attempts/synthetic-j1-prototype/` (stream sha256
`f082c253ecf8051930021ace1f37a19dd53e8f9b704fb8182c2017bd7804d1b2`).

## Comparison expectations vs RAW2-I1 (previous cycle)

- 2,436 probes byte-identical to I1 (transforms 0..28, same IDs, same
  payloads), 504 new probes (6 × 7 × 12).
- Per-case `ΔC` of J1 selection vs I1 selection, plus which (if any) new stage
  wins selections. Historical disclosure retained: F1's out-of-scope `lz77`
  text-en 447 result exists in frozen F1 evidence and is not a target.
- Measured question: do symbol-remap and deeper plane pipelines beat I1's
  per-case best (notably `audio-pcm.raw`, `source.cpp`, `structured.bin`)?
  Gate is expected to remain 9/11 (structural ceiling); the measured outcome
  governs.

## Prohibitions (unchanged)

No post-result tuning, seed shopping, subset selection, selective reporting or
evidence rewriting; no case/category/filename/seed/opponent conditionals; no
PAQ/external codecs/external per-input state/lossy routes; no LZ77/LZSS/LZP
dictionary or sliding-window stages. All prior cycles (RAW2/A1..I1) remain
frozen read-only. Reports must show all 12 cases, gate and overall minimums,
the empty control, and the complete I1 comparison; final integrity must PASS.
