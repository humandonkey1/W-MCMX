# MCMX WASM 0.85.1-experimental.1

Experimental package release of the current `actual-main` WebAssembly port of **MCMX Compressor 0.85** for Node.js 18+ and modern browsers. This is **not** the earlier `policy45 + instrumentation-PGO` variant. The MCMX archive format remains **0.85** (`MCMARCHIVE`, version 85); the C ABI remains **1** and the JavaScript API is unchanged by this packaging release.

## Important status

The included `dist/mcmx.wasm` is the exact artifact evaluated in the sealed actual-main versus original-baseline holdout:

```text
f50dec0c459b67728ea3d91b6e5205351120efbe337ca3c855fb505ad29adf4f
```

On that frozen 48-case holdout (77,594,624 input bytes, `level:'m'`, `memory:0`):

- Actual-main archives totaled **34,405,436 bytes**, versus **27,020,562 bytes** for original baseline: **+7,384,874 bytes (+27.33%)** relative to baseline archive bytes.
- **2** archives were smaller, **43** were the same size and SHA-256-identical, and **3** were larger.
- Timing was **mixed and noisy**: compression medians favored actual-main in 33/48 cases, while decompression medians favored it in 21/48; paired ranges and A/A controls do not support a universal speed claim.
- Correctness checks passed: **192/192 exact directed decodes**, including **96/96 cross-producer checks**, and **2,040/2,040 exact AB self-roundtrips**. Production-versus-timing archive-hash mismatches: **0**.

These are results for the specified holdout, not a guarantee for arbitrary inputs. In particular, this release must not be described as universally smaller or faster than the original baseline. The holdout was not rerun or used for post-result tuning during packaging.

## Files in this release directory

- `mcmx-wasm-0.85.1-experimental.1-source.zip` — source, tests, documentation, and aggregated holdout evidence; files are at the ZIP root. It excludes `dist/`, `build/`, raw timing logs, and `.github/` so it can be used as a source-upload archive.
- `mcmx-wasm-0.85.1-experimental.1-release.zip` — complete ready-to-run package under one top-level directory, including source, tested `dist/`, native reference CLI, tests, documentation, and validation evidence.
- `mcmx-wasm-0.85.1-experimental.1.tgz` — canonical local NPM package artifact.
- `mcmx-wasm-0.85.1-experimental.1-npm.zip` — convenience ZIP containing the same NPM package under `package/`.
- `SHA256SUMS.txt` — checksums for the release artifacts.
- `unpack-zip.yml` — optional copy of the repository workflow for environments that use ZIP-upload unpacking; it is not needed to use the full Release ZIP or NPM TGZ.

No GitHub release, Git tag, registry package, or other external publication was created by the local packaging run.

## Quick start

From the unpacked full Release ZIP:

```bash
node node/cli.js --help
node node/cli.js -m0 input.bin output.mcmx
node node/cli.js d output.mcmx restored.bin
```

Run the local browser demo:

```bash
node scripts/serve.js
```

Install the canonical local NPM artifact from the release directory:

```bash
npm install ./mcmx-wasm-0.85.1-experimental.1.tgz
```

The package is local until you explicitly publish it. If a later publication is authorized, use the exact reviewed TGZ and an explicit prerelease dist-tag such as `experimental`; do not assume that a prerelease version automatically avoids the `latest` dist-tag.

## Build and artifact integrity

The included `dist/` is the tested artifact. Running `npm run build:wasm` or `npm run build` can overwrite it with a newly compiled binary. The package's existing `prepack` script runs a build and full tests; the local release TGZ was therefore packed with scripts disabled **after** separate validation, specifically to preserve the reviewed WASM bytes. Verify the hash before distributing or publishing any rebuilt artifact.

To rebuild from source, activate a compatible Emscripten SDK and run:

```bash
npm run build:wasm
npm run build:native
npm run test:full
```

A rebuild is a new artifact and requires new hash recording and validation; it is not byte-identical by assumption.

## Validation and scope

See `VALIDATION.md` for package checks and `validation/holdout-results.md` / `.json` for the aggregated frozen holdout evidence. The full Release ZIP also contains the preserved raw holdout records under `validation/holdout-raw/`.

Compression and decompression support **one file**, single-threaded, through temporary MEMFS files; the memory API is not zero-copy. Multi-file archives, deduplication, multithreading, and experimental upstream `-memtest`/LZ4/LZSSE/VRolz paths are not supported by this memory API. Native `build/native/mcmx` is a reference/cross-test CLI. MCMX decoding does not authenticate archives.

## License

**GPL-3.0-or-later**. See `LICENSE` and `UPSTREAM.md`; retain upstream notices when redistributing.
