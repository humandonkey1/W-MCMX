# Frozen holdout evaluation protocol — actual-main vs original baseline

Status: **frozen before any holdout compression or timing result**. The user explicitly selected actual-main, full WASM evaluation, and one-time opening of the sealed holdout. This is an evaluation of existing artifacts, not a new candidate tuning run. No rule or binary may be changed in response to the results.

## Artifacts and corpus

- Candidate label `new`: **unchanged actual-main**, root `/home/user/mcmx-wasm`.
  - WASM SHA-256 `f50dec0c459b67728ea3d91b6e5205351120efbe337ca3c855fb505ad29adf4f`.
  - `dist/mcmx.js` SHA-256 `a8f0a256503e3cf0abef311e5841e2f4deef0674f09c9ee3734b19f018153dcc`.
  - `js/mcmx-client.js` SHA-256 `16287ec24bae7690c47724647bc31b28cf1f15495339cec55f3ef6341ee42704`.
- Control label `base`: **original baseline**, root `/home/user/mcmx-optimization/baseline`.
  - WASM SHA-256 `694f23380ffe3a9cd79e15b7596060aca3f76b07c800c69a5ddeb8cd5b9e589c`.
  - `dist/mcmx.js` SHA-256 `1f4f9a4e13f308d0414f6281e137fe489ccccde8a32fdbe34bf51319fcaa8bd2`.
  - `js/mcmx-client.js` SHA-256 `16287ec24bae7690c47724647bc31b28cf1f15495339cec55f3ef6341ee42704`.
- Source holdout manifest: `research/holdout-manifest.json`, SHA-256 `bf07e5c5e8ff7f465c0513f6b5d70aa8255bf9a8ee5682e5985217b0a87a1dd0`; seal `research/holdout-seal.json` matches, 48 cases and 77,594,624 bytes.
- Every source file was checked before evaluation: 48/48 present, expected size and SHA-256, total 77,594,624 bytes.
- Derived harness corpus: `/var/tmp/mcmx-holdout-actual-main-vs-original-corpus`; its `manifest.json` is an array view of the same 48 records with symlinks to the verified source files. Derived manifest SHA-256 `e862244f90f22704d4531740a897f3d89c22b1cae00b928e51cd8882b9d93fa4`. The source manifest and seal are not modified.

## Frozen WASM settings and timing

- All 48 cases, lexicographically ordered by the existing driver; no case exclusion based on results.
- API options for every compression: `{filename: item.file, level: 'm', memory: 0}`.
- Each variant uses its own `dist/mcmx.js` and `js/mcmx-client.js`; no shared WASM module or resident instance between variants.
- Fresh Node process for each variant and round, CPU affinity CPU 0, one resident WASM instance per process. Sequential workers only; no multi-resident matrix.
- **3 exact warmup compression/decompression operations**, then **5 measured AB rounds**. Round order alternates `base,new` and `new,base`.
- Existing `universal_bench.js` / `universal_bench_worker.js`: target 250 ms, maximum 16 measured iterations, warmup count 3. Every measured operation checks stable archive size/SHA-256 and exact self-roundtrip.
- Ratio convention for compression (C) and decompression (D): **base time / new time**. Above 1 favors actual-main; below 1 favors original baseline.
- Report median, minimum, maximum, and base-first/new-first group medians for every case. A timing win/loss is called order-robust only when both order-group medians are on the same side of 1; crossing groups or ranges are reported as inconclusive, not hidden by an overall median.
- Byte delta is **new − base**: positive means actual-main produced a larger archive. Report smaller/same/larger counts, net delta, per-category deltas, and archive-minus-input overhead; no aggregate size number alone establishes acceptance.

## Correctness and compatibility

- Timing workers provide exact self-roundtrips, including warmups and measured iterations.
- Separately produce all 48 archives with each variant and run the full producer→consumer matrix: actual-main→actual-main, actual-main→original, original→actual-main, original→original. Thus 192 directed decode checks, of which 96 are cross-producer checks. Record every failure rather than silently dropping a case.
- Compare archive size/SHA-256 between the production and timing phases; any instability is an error, not a timing result.

## A/A noise controls fixed before results

Run identical-binary A/A with the same WASM settings, 3 warmups and 3 rounds on this fixed eight-case subset, for each binary separately:

1. `token-decimal-p0.55-uniform`
2. `token-mixed-p0.75-zipf`
3. `prose-zipf-phrase1`
4. `logs-uniform-v1`
5. `boundary-token-to-prose`
6. `boundary-repeat-to-random`
7. `random-v0`
8. `mixed-v1`

These controls estimate harness/order noise; they are not a substitute for the all-case AB ranges and order groups.

## Reporting boundary

The final report must distinguish size, correctness/compatibility, compression timing, and decompression timing. It must not claim an overall win or loss from a single median, and must not promote or modify main/Release/upload/server/tag artifacts. Holdout results are final for this frozen comparison; no post-result selector or threshold tuning is allowed.
