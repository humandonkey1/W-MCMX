# RAW2-J1 result — finite same-corpus native regression evidence

Status: `FINITE_RAW2J1_NONEMPTY_MIN2X_FAIL_UNIVERSAL_NOT_ESTABLISHED` — exact bytes/filename on all 12 cases; the
minimum-2× gate on the 11 non-empty cases passed 9/11 and failed
`tiny-text.txt`, `random.raw` (unchanged structural
ceiling: `tiny-text` cannot beat the 11-byte compact-header overhead and
`random.raw` is incompressible). `empty.bin` is reported separately as the
explicitly excluded control. This is **finite same-corpus native regression
evidence only**, not a universal, independent-validation, or canonical
WASM/JS claim.

## Frozen design (pre-registered in `RAW2J1-PLAN.md`)

- Domain/mechanism: user-selected `same_11` + `stdlib`; no-LZ standing
  constraint enforced (grid contains no LZ-family/dictionary stage; the audit
  checks the candidate source is free of `lz77`).
- Grid: the entire I1 grid kept verbatim (transforms 0..28, same IDs, same
  stage contracts) plus six new no-LZ stages (IDs 29..34): `freqmap`
  (deterministic order-0 frequency remap), `freqmap+rle2`, `split8`,
  `split2+ddelta`, `delta16+split2`, `bitplane+delta`. 35 transforms × 7
  codecs = 245 probes per case = **2,940 probes**.
- R2J1 header: `[u8 header_probe_id][ULEB128 filename_length][filename][payload]`,
  IDs 0..139 (`transform*4 + codec_group`), 140..255 reserved/rejected.
- Selection: strictly smallest complete archive including compact header and
  actual filename `input.bin`; earliest probe wins ties; re-verified on all
  2,940 probes by the runner and the independent audit.
- Gate: `N >= 2*C` on every non-empty case; `empty.bin` control excluded from
  the gate by explicit pre-run user selection and reported separately.

## Results (all 12 cases)

| case | category | N | C | ratio N/C | transform | codec | sel. probe | gate | 2× accepted |
|---|---|---|---|---|---|---|---|---|---|
| empty.bin | edge | 0 | 11 | 0.000000 (0) | identity | raw | 0 | CONTROL | FAIL |
| tiny-text.txt | text-edge | 28 | 39 | 0.717949 (28/39) | identity | raw | 0 | GATE | FAIL |
| text-en.txt | text | 16384 | 487 | 33.642710 (16384/487) | bwt+mtf+rle2 | zlib-9 | 92 | GATE | PASS |
| text-ru.txt | text | 16383 | 351 | 46.675214 (5461/117) | bwt+mtf+rle2 | zlib-9 | 92 | GATE | PASS |
| source.cpp | source | 16384 | 975 | 16.804103 (16384/975) | identity | xz-6 | 5 | GATE | PASS |
| table.csv | tabular | 16384 | 2243 | 7.304503 (16384/2243) | bwt+mtf+rle2 | xz-9e | 97 | GATE | PASS |
| records.json | structured-text | 16343 | 812 | 20.126847 (16343/812) | bwt+mtf+rle2 | zlib-9-filtered | 93 | GATE | PASS |
| audio-pcm.raw | audio-raw | 16384 | 1091 | 15.017415 (16384/1091) | delta16 | xz-6 | 47 | GATE | PASS |
| image.bmp | image-uncompressed | 15606 | 1415 | 11.028975 (15606/1415) | bitplane | xz-6 | 159 | GATE | PASS |
| structured.bin | binary-structured | 16384 | 1179 | 13.896522 (16384/1179) | identity | xz-6 | 5 | GATE | PASS |
| random.raw | raw-random-control | 16384 | 16395 | 0.999329 (16384/16395) | identity | raw | 0 | GATE | FAIL |
| mixed.raw | mixed-raw | 16384 | 6115 | 2.679313 (16384/6115) | split2+delta | xz-6 | 194 | GATE | PASS |

- Gate minimum (11 non-empty): `tiny-text.txt` at
  28/39 (C = 39, identity/raw) —
  size predicate FAIL, so the universal gate is **not** established.
- Overall minimum including the control: `empty.bin` at
  0 (control only).
- Exact roundtrip 12/12; filename `input.bin` preserved 12/12;
  probe roundtrips 2940/2940 OK
  (0 errors).
- Gate verdict: accepted 9/11 — the same 9/11
  structural ceiling measured in every prior cycle.
- Selected codecs: {'raw': 3, 'zlib-9': 2, 'xz-6': 5, 'xz-9e': 1, 'zlib-9-filtered': 1}; selected transforms:
  {'identity': 5, 'bwt+mtf+rle2': 4, 'delta16': 1, 'bitplane': 1, 'split2+delta': 1}.

## Measured question — do symbol-remap and deeper plane pipelines beat I1?

**No.** All twelve selections are byte-for-byte the I1 selections (ΔC = 0 on
every case). None of the six new stages beat the I1 selection on any case
(`casesWhereAnyNewStageBeatsI1Selection = []`). This is a clean measured
negative:

- `freqmap` (order-0 remap) and `freqmap+rle2` never won: on this corpus the
  stdlib entropy coders (zlib/xz) already model the marginals, so re-ranking
  symbols adds a 256-byte table without payoff; on the incompressible cases
  the table only adds overhead.
- `split8`, `split2+ddelta`, `delta16+split2`, `bitplane+delta` never won:
  second-order/deeper plane pipelines did not improve on the first-order
  winners (`split2+delta` on `mixed.raw`, `delta16` on `audio-pcm.raw`,
  `bitplane` on `image.bmp`, identity on `source.cpp`/`structured.bin`).
  In particular the pre-registered PCM candidates did NOT beat
  `delta16/xz-6` = 1091 on `audio-pcm.raw`.
- All 504 new probes round-tripped exactly (2,940/2,940 OK overall), so the
  mechanisms are implemented and measured, not skipped.

Minimum new-stage probe archives across all cases (whole archive incl. header):

| new stage | min archive bytes |
|---|---|
| `freqmap` | 267 |
| `freqmap+rle2` | 268 |
| `split8` | 12 |
| `split2+ddelta` | 12 |
| `delta16+split2` | 12 |
| `bitplane+delta` | 12 |

## Complete comparison to RAW2-I1 (previous cycle)

- Common configurations: 2,436 of 2,436 byte-identical (transforms 0..28 with
  unchanged header IDs and payloads; shared stage code kept verbatim). Zero
  recoded probes.
- 504 J1 probes are new (6 new stages × 7 codecs × 12 cases).
- Improvements 0, equal 12,
  regressions 0, 2×-pass changes
  0.
- Historical disclosure retained: frozen F1 evidence contains an out-of-scope
  `lz77` text-en result (447 bytes) measured before the no-LZ constraint; it
  is not a target here and no LZ-family stage appears in this grid.

| case | I1 selection | J1 selection | ΔC (I1−J1) | verdict |
|---|---|---|---|---|
| empty.bin | 11 (identity/raw) | 11 (identity/raw) | +0 | J1 Equal To I1 |
| tiny-text.txt | 39 (identity/raw) | 39 (identity/raw) | +0 | J1 Equal To I1 |
| text-en.txt | 487 (bwt+mtf+rle2/zlib-9) | 487 (bwt+mtf+rle2/zlib-9) | +0 | J1 Equal To I1 |
| text-ru.txt | 351 (bwt+mtf+rle2/zlib-9) | 351 (bwt+mtf+rle2/zlib-9) | +0 | J1 Equal To I1 |
| source.cpp | 975 (identity/xz-6) | 975 (identity/xz-6) | +0 | J1 Equal To I1 |
| table.csv | 2243 (bwt+mtf+rle2/xz-9e) | 2243 (bwt+mtf+rle2/xz-9e) | +0 | J1 Equal To I1 |
| records.json | 812 (bwt+mtf+rle2/zlib-9-filtered) | 812 (bwt+mtf+rle2/zlib-9-filtered) | +0 | J1 Equal To I1 |
| audio-pcm.raw | 1091 (delta16/xz-6) | 1091 (delta16/xz-6) | +0 | J1 Equal To I1 |
| image.bmp | 1415 (bitplane/xz-6) | 1415 (bitplane/xz-6) | +0 | J1 Equal To I1 |
| structured.bin | 1179 (identity/xz-6) | 1179 (identity/xz-6) | +0 | J1 Equal To I1 |
| random.raw | 16395 (identity/raw) | 16395 (identity/raw) | +0 | J1 Equal To I1 |
| mixed.raw | 6115 (split2+delta/xz-6) | 6115 (split2+delta/xz-6) | +0 | J1 Equal To I1 |

## Evidence and integrity

- Freeze: `results/plan-freeze.json` sha256
  `fc801072bd0d3ca9c0f8f984d88c8df5d31a1f3dd8f64d0b6370fae9e5227ffc` — 226 required
  files hashed before the run (plan, candidate, tests, scripts, prototype
  evidence, campaign constraints file, corpus + manifest, and all prior frozen
  cycles I1/H1/G1/F1/E1/D1/C1/B1/A1/RAW2 identities). Freeze disclosure: two
  aborted attempts occurred before any manifest was written (a missing
  `freeze-console.log` pin for G1/H1/I1, then unprefixed corpus filenames);
  both were configuration fixes of the freeze utility itself, recorded in
  `PRE-FREEZE-CORRECTIONS.md`, and the corrected freeze is the operative
  once-only freeze.
- Candidate: `raw2j1.py` sha256 `c65ff5a25b515023a4719d65cd8aea1950195ea01d723214a01ae93dc164e8fa`.
- Pre-freeze: synthetic prototype 95 vectors × 6 new stages = 582 operations
  PASS (`attempts/synthetic-j1-prototype/`, stream sha256
  `f082c253ecf8051930021ace1f37a19dd53e8f9b704fb8182c2017bd7804d1b2`);
  synthetic tests passed twice with identical counts
  (`operations=3054`, `prefreeze-tests.log`).
- Once-only run: `results/run-1/` — 12 candidate compress calls, 2,940 probe
  encodes, 2,940 candidate self-decodes, 2,940 runner decodes; 5,880 probe
  files + 48 case files = 5,928 evidence files, all hashed in
  `evidence-hashes.json` (sha `5003ef70d81025f5dcdc7300f9a004a42ebdc6152d871f0707cb78b7d943883d`). The
  runner was executed with its log redirected to `run-console.log`, so its
  observed process exit code (1) is the contract exit code for a gate FAIL;
  the authoritative outcome is `run-1/summary.json` status
  `FINITE_RAW2J1_NONEMPTY_MIN2X_FAIL_UNIVERSAL_NOT_ESTABLISHED`. Summary sha `f555f494d707a7d2c7fa79adc2b21516b5dbbfab27a9b977f80c27c99875f3a5`;
  rows sha `375a1493fe6a6e5bdbc910a9221181f9d22c39b87f01a6579a822a2ee0944aee`.
- Independent audit (from-scratch reimplementation, never imports the
  candidate): `results/independent-audit.json` — **INDEPENDENT_RAW2J1_AUDIT_PASS**,
  26935 checks, 2940 independent probe decodes
  (420 raw + 2520
  compressed), sha `a86bb909dd6baac5cb6ac156ebbbe20799fb028ad7020d2db51ce99d13e4c5de`. Audit
  invocation disclosure (checker-assembly defects only, no evidence mutation):
  the first invocation aborted before writing output on a KeyError against
  leftover previous-cycle pin keys; the second invocation wrote
  `results/independent-audit-run1.json` (preserved, sha
  `dfbbc1d74615a7a94131287fe750c90a1e24c5fbe31842545162842703efc577`) failing only on two
  checker bugs (a corrupted I1 workspace constant and a stale required-file
  count literal ['required file count 226', 'i1 evidence unchanged 5928']); the third invocation, after those
  two mechanical fixes, is the operative audit above. All three decoded the
  same immutable evidence; no check outcome was tuned to pass.
- I1 comparison: `results/i1-comparison.json` sha
  `f02ec7ee61e666ee9e4a69fc5e5892acaf20b2793dd03d84f89c9088aae0fb49` —
  2436 byte-identical +
  0 recoded + 504 new;
  improvements 0, equal
  12, regressions 0,
  pass-changes 0. The comparison reads
  I1 probes only as `.r2i1` from the I1 tree and J1 probes only as `.r2j1`
  from the J1 tree (explicitly distinct read lines, the failure mode recorded
  in the I1 corrections could not recur).
- Timing disclosure: compress-call elapsed times sum to 93.1 s
  (`elapsedMs` per case in rows). RAW2-J1 was defined after I1/H1/G1/F1/E1/D1/
  C1/B1/A1 and the same corpus has been measured repeatedly; this is a
  regression comparison, not independent validation, and no timing or speed
  claim is made.

## Claim boundary

Finite same-corpus native regression evidence only. No universal, independent
validation, canonical WASM/JS, or timing claim. All prior evidence (RAW2,
A1..I1) remains frozen read-only; the runner was executed once; comparisons
were executed once each (audit disclosed above).
