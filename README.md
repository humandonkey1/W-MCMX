# MCMX WASM 0.85.0-merge16.experimental.1 — Merge16 EXPERIMENTAL

> **NOT FOR PRODUCTION. NOT A MERGE6 REPLACEMENT.**
>
> Strict fresh A: **FAIL_STOP_B_UNOPENED** — 212 strict wins and 28 ties; the literal gate required 240/240 wins. B and sealed data were not opened.

Merge16 tries nine complete compatible encodings and selects the smallest whole archive, including metadata. Ties retain the Merge6-options starting archive. The MCMX format remains 0.85; the decoder and public JS API were not extended.

On the completed 15-file real corpus, Merge16 produced smaller archives in **225/225** comparisons against Merge1–Merge15 and the unique minimum on **15/15** files. Correctness passed **270/270** production operations and **4,860/4,860** exact cross-decodes. However, compression was slower in **225/225** comparisons (aggregate median 953.041275 ms versus Merge6 111.504063 ms), and decompression results were mixed. This is not a universal size or speed claim.

## Artifacts in the adjacent release directory

- `mcmx-wasm-merge16-experimental-0.85.0-merge16.experimental.1-source.zip` — clean corresponding source, tests and demo at ZIP root; no `dist/`, `build/`, release evidence or workflows.
- `mcmx-wasm-merge16-experimental-0.85.0-merge16.experimental.1.tgz` — canonical local NPM package artifact.
- `mcmx-wasm-merge16-experimental-0.85.0-merge16.experimental.1-npm.zip` — convenience ZIP of the exact TGZ payload under `package/`.
- `mcmx-wasm-merge16-experimental-0.85.0-merge16.experimental.1-release.zip` — complete ready-to-run source + tested native/WASM package under `mcmx-wasm-merge16-experimental-0.85.0-merge16.experimental.1/`.
- `RELEASE-NOTES.md`, `VALIDATION.md`, `RELEASE-MANIFEST.json`, `SHA256SUMS.txt` — status, evidence and integrity.

The original project README is preserved at `docs/README-merge6-base.md`. Aggregated Merge16 evidence is under `validation/` in the NPM and full Release packages. No A/B corpora, D16 archives, sealed B/holdout data, credentials or `.github` workflows are included.

## Local install and use

```bash
npm install ./mcmx-wasm-merge16-experimental-0.85.0-merge16.experimental.1.tgz
node node_modules/mcmx-wasm-merge16-experimental/node/cli.js --help
node node_modules/mcmx-wasm-merge16-experimental/node/cli.js -m0 input.bin output.mcmx
node node_modules/mcmx-wasm-merge16-experimental/node/cli.js d output.mcmx restored.bin
cmp input.bin restored.bin
```

From the unpacked full Release ZIP:

```bash
node node/cli.js --help
./build/native/mcmx -m0 input.bin native.mcmx
./build/native/mcmx d native.mcmx restored.bin
cmp input.bin restored.bin
npm run test:full
```

## Build and packaging warning

The supplied `dist/mcmx.js`, `dist/mcmx.wasm` and `build/native/mcmx` are the exact frozen candidate artifacts. The canonical TGZ was packed with `npm pack --ignore-scripts` after separate validation so the existing `prepack` build could not replace them. Any rebuild is a new artifact and requires new hashes and validation.

To rebuild the clean Source ZIP, activate a compatible Emscripten SDK and run `npm run build && npm run test:full`. The build script can use `EMSDK` or `/var/tmp/emsdk/emsdk_env.sh` when available.

`package.json` marks this package **private**. Do not remove that flag, run `npm publish`, promote this to production, or replace Merge6 without separate explicit authorization and a new acceptance decision.

## License

**GPL-3.0-or-later**. See `LICENSE` and `UPSTREAM.md`; retain upstream notices when redistributing.
