# WMCX (W-MCMX) — wmcx-wasm 0.86.0-j1

**WebAssembly port of the WMCX J1 R2J1 compact lossless codec.**

Naming: the project is **WMCX** (workspace prefix `w-mcmx-*`); the name
«MCMX-WASM» is not used for this line. This package is the WASM build of the
current (J1) version, released in the established mcmx-release format.

## What this is

A byte-compatible C++17 port of the `raw2j1.py` reference candidate, compiled
to WebAssembly with Emscripten. It implements the full R2J1 codec:

- 35 reversible transforms (identity … `bwt+mtf+rle2`, `delta16`, `bitplane`,
  `split2+delta`, `freqmap`, `split8`, `bitplane+delta`, …);
- 7 payload coders (`raw`, `zlib-9`, `zlib-9-filtered`, `zlib-9-rle`,
  `bz2-9`, `xz-6`, `xz-9e`) built from vendored **zlib 1.3.1, bzip2 1.0.8,
  liblzma 5.8.1** — the exact versions Python's stdlib links;
- the R2J1 archive header, canonical ULEB128, strict UTF-8 filename handling,
  and the fixed pre-registered 245-probe selection grid.

ABI-compatible client layer: `client.compress(bytes, {filename})` and
`client.decompress(archive)` (same `mcmx_wasm.h` entry points as mcmx-wasm
0.85; `mcmx_format_version() = 90`).

## Proven properties (finite same-corpus native regression evidence only)

1. **Native C++ == Python reference**: archives byte-identical on all 12
   frozen corpus cases; all 2,940 per-probe sizes and selections match the
   frozen J1 evidence; cross-decode passes in both directions
   (`tests/cross_check.py`).
2. **WASM == Python reference**: archives byte-identical on all 12 corpus
   cases; cross-decode passes in both directions
   (`tests/cross_check_wasm.py`).
3. **WASM roundtrip**: 8/8 synthetic samples (`tests/roundtrip.js`).

Archive sizes on the frozen corpus are exactly the measured J1 results:
empty 11, tiny-text 39, text-en 487, text-ru 351, source 975, table 2243,
records 812, audio 1091, image 1415, structured 1179, random 16395, mixed 6115.

Gate statement (unchanged): the min-2× gate stands at **9/11** — `tiny-text`
(28/39) and `random.raw` fail structurally; universal min-2× is **not
established**.

## Usage

```js
const WMCX = require('wmcx-wasm/js/mcmx-client.js');
const client = await WMCX.create(require('wmcx-wasm/dist/mcmx.js'));
const archive = client.compress(bytes, { filename: 'input.bin' });
const decoded = client.decompress(archive);          // Uint8Array
const name = client.lastFilename;                    // 'input.bin'
```

CLI: `wmcx-wasm c <input> <archive> [--name f]` / `wmcx-wasm d <archive> <out>`.

Build from source: `bash scripts/build-native.sh` and `bash scripts/build-wasm.sh`
(emsdk expected at `/var/tmp/emsdk` or in `EMSDK`).

## Claim boundary

Finite same-corpus native regression evidence only. No universal, independent
validation, canonical-WASM/JS, or timing claim. Levels/memory parameters are
accepted for API compatibility and ignored (the grid is fixed). Prior evidence
(RAW2, A1…J1, mcmx-wasm 0.85.x) remains frozen read-only.
