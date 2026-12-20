# Validation — MCMX WASM 0.85.1-experimental.1

## Package checks on the release staging copy

The following checks were run against the staging copy used for this release. The native reference CLI was rebuilt in staging; `dist/mcmx.js` and `dist/mcmx.wasm` were not rebuilt.

| Check | Result |
|---|---|
| `npm run build:native` | PASS; native reference CLI built from the staged source |
| `npm run test:full` | PASS; native unit and parser security suites, **128 codec operations plus API/error checks**, and **56 native↔WASM cross cases plus archive validation** |
| `npm run test:native-unit:sanitize` | PASS; ASan/UBSan/LSan native utility/stream regressions |
| `npm run test:parser:sanitize` | PASS; ASan/UBSan/LSan hostile-parser regressions and valid controls |
| `npm run test:browser` | PASS; real **Chromium 153.0.8010.12** E2E |
| WASM/JS integrity before and after these checks | UNCHANGED; hashes below |

Chromium E2E covered WASM loading and MIME, browser compression equal to the Node archive, download and exact decompression, Unicode filename, malformed-input error and recovery, the public-file allowlist and GET/HEAD-only server, and absence of browser page/console/request errors.

Compiler diagnostics are preserved in `validation/package-test-full.log`; this is not a claim that the upstream-derived codebase is warning-free.

```text
dist/mcmx.wasm  f50dec0c459b67728ea3d91b6e5205351120efbe337ca3c855fb505ad29adf4f
dist/mcmx.js    a8f0a256503e3cf0abef311e5841e2f4deef0674f09c9ee3734b19f018153dcc
```

## NPM artifact acceptance checks

The canonical TGZ is packed with `npm pack --ignore-scripts` after the separate checks above, so the existing `prepack` build cannot replace the reviewed WASM. The release acceptance script checks the TGZ file list and internal hashes, installs that TGZ into an isolated temporary Node project, runs the packaged CLI and a JS API compress/decompress roundtrip, and compares every file in the convenience NPM ZIP with the TGZ payload. Machine-readable results and the final artifact hashes are stored outside the TGZ in `validation/package-validation.json` and `SHA256SUMS.txt` in the release directory.

No `npm publish`, GitHub release, tag, or other external publication is part of this local validation.

## Frozen holdout evidence (completed before packaging)

The release includes the already completed sealed comparison of this exact actual-main WASM against original baseline; it was not rerun during packaging.

- 48 cases, 77,594,624 input bytes; 3 warmups and 5 measured AB rounds with alternating order.
- Aggregate archive size: actual-main **34,405,436 bytes**, original baseline **27,020,562 bytes**; delta **+7,384,874 bytes (+27.33%)** relative to baseline archive bytes.
- Size counts: **2 smaller / 43 same and SHA-identical / 3 larger**.
- Timing: mixed and noisy; no universal speed verdict. Compression medians favored actual-main in 33/48 cases, decompression in 21/48; paired ranges and fixed A/A controls are reported in the evidence.
- Correctness: **192/192 exact directed decodes**, including **96/96 cross-producer checks**; **2,040/2,040 exact AB self-roundtrips**; production/timing archive-hash mismatches **0**.

See `validation/holdout-results.md` for the readable report, `validation/holdout-results.json` for aggregated per-case data, and `validation/holdout-protocol.md` for the frozen protocol. The full Release ZIP additionally preserves raw records in `validation/holdout-raw/`.

These results apply to the stated corpus and protocol, not to arbitrary inputs. The size regression and mixed timing are intentionally disclosed in the README and release notes; `Experimental` is not a performance claim.
