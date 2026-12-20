# Holdout: actual-main W-MCMX против original baseline

## Ответ коротко

**По размеру архива actual-main на этом holdout в aggregate хуже original baseline: +7 384 874 байта (+27,33% к сумме архивов baseline).** Но это не означает, что actual-main хуже на каждом кейсе или по каждой метрике:

- 2 архива меньше, 43 совпали по размеру и SHA-256, 3 больше.
- По compression actual-main чаще быстрее по median (33/48), но по decompression чаще медленнее (27/48); order groups и A/A-контроль показывают существенный шум.
- Корректность и cross-совместимость не нарушены: 192/192 directed decodes и 2 040/2 040 self-roundtrips точные.

Таким образом, корректный ответ на вопрос «actual-main хуже оригинального W-MCMX на holdout?» — **да по суммарному размеру; смешанно по скорости; нет по обнаруженной корректности/совместимости**. Один общий ярлык «хуже» без указания метрики был бы неточным.

## Frozen protocol and authorization

Пользователь явно выбрал actual-main, полный WASM-режим и разовое открытие sealed holdout. Протокол был записан до компрессии в `research/holdout-actual-main-vs-original-protocol.md`; после получения результатов правила и binaries не менялись.

- Candidate `new`: `/home/user/mcmx-wasm`, WASM SHA-256 `f50dec0c459b67728ea3d91b6e5205351120efbe337ca3c855fb505ad29adf4f`.
- Control `base`: `/home/user/mcmx-optimization/baseline`, WASM SHA-256 `694f23380ffe3a9cd79e15b7596060aca3f76b07c800c69a5ddeb8cd5b9e589c`.
- Все 48 holdout-кейсов, 77 594 624 input bytes; source manifest SHA-256 `bf07e5c5e8ff7f465c0513f6b5d70aa8255bf9a8ee5682e5985217b0a87a1dd0` совпадает с seal до и после прогона.
- WASM API: `level:'m'`, `memory:0`; fresh Node process per variant/round, CPU0, one resident instance, sequential workers.
- 3 exact warmups, 5 measured AB rounds, alternating `base,new` / `new,base`; target 250 ms, cap 16 iterations.
- Ratio convention: **base/original time ÷ new/actual-main time**. >1 favors actual-main. Byte delta: **new − base**; >0 means actual-main larger.
- Derived harness manifest SHA-256 `e862244f90f22704d4531740a897f3d89c22b1cae00b928e51cd8882b9d93fa4`; source files were verified before evaluation (48/48 sizes and hashes).

## Archive size

Total archive bytes:

| artifact | total bytes | archive/input ratio |
|---|---:|---:|
| actual-main | 34 405 436 | 0,443400 |
| original baseline | 27 020 562 | 0,348227 |
| **actual-main − baseline** | **+7 384 874** | **+27,33% относительно baseline archive bytes** |

Counts: **2 smaller / 43 same / 3 larger**. The 43 same-size archives also have identical SHA-256. Gross growth on the three larger cases is +7 386 435 bytes; the two random-case wins total −1 561 bytes.

Nonzero size results (C/D are median base/new ratios; >1 favors actual-main):

| case | delta bytes | actual-main / baseline bytes | C | D |
|---|---:|---:|---:|---:|
| `boundary-random-to-repeat` | **+4 120 483** | 4 194 381 / 73 898 | 8.1490 | 15.4192 |
| `mixed-v0` | **+1 633 815** | 1 950 853 / 317 038 | 2.4917 | 4.5646 |
| `mixed-v1` | **+1 632 137** | 1 950 885 / 318 748 | 2.5280 | 4.8943 |
| `random-v0` | −790 | 1 048 639 / 1 049 429 | 9.6743 | 17.1966 |
| `random-v1` | −771 | 1 048 639 / 1 049 410 | 9.8270 | 17.3384 |

The two random wins still expand relative to input: actual-main overhead is +63 bytes on each, versus +853/+834 for baseline. `boundary-random-to-repeat` also expands under actual-main by +77 bytes, while baseline compresses that case substantially. The three large size regressions coincide with large speed ratios in favor of actual-main; this is a size/speed trade-off, not a uniform slowdown.

Category net deltas (`new − base`):

| category | cases | smaller / same / larger | net bytes |
|---|---:|---:|---:|
| text/token | 24 | 0 / 24 / 0 | 0 |
| text/prose | 4 | 0 / 4 / 0 | 0 |
| text/logs | 4 | 0 / 4 / 0 | 0 |
| boundary/text | 6 | 0 / 6 / 0 | 0 |
| boundary/binary | 2 | 0 / 1 / 1 | +4 120 483 |
| mixed | 2 | 0 / 0 / 2 | +3 265 952 |
| binary/random | 2 | 2 / 0 / 0 | −1 561 |
| binary/repeat | 2 | 0 / 2 / 0 | 0 |
| binary/x86 | 2 | 0 / 2 / 0 | 0 |

## Timing: no universal speed verdict

Summary over all 48 cases:

| operation | median >1 (favors actual-main) | median <1 | both order groups >1 | both order groups <1 | order groups cross 1 |
|---|---:|---:|---:|---:|---:|
| compression (C) | 33 | 15 | 23 | 10 | 15 |
| decompression (D) | 21 | 27 | 13 | 17 | 18 |

The paired min–max range crosses 1 on 37/48 C cases and 34/48 D cases. Therefore the table is a screening summary, not a confidence interval or proof of universal dominance.

Examples of order-group-robust losses for actual-main (both group medians <1):

- C: `logs-zipf-v1` 0.9222×, `logs-zipf-v0` 0.9236×, `token-decimal-p0.65-uniform` 0.9420×, `prose-uniform-phrase0` 0.9704×.
- D: `x86-v1` 0.8322×, `boundary-repeat-to-random` 0.8312×, `boundary-token-to-prose` 0.8520×, `logs-uniform-v0` 0.9124×.

At the same time, actual-main has large C/D wins on random, mixed, and `boundary-random-to-repeat`, as shown above. Full per-case medians, ranges, paired rounds, and both order-group medians are in `research/holdout-actual-main-vs-original-results.json`.

### Fixed A/A noise controls

Three-round identical-binary A/A runs were performed on the eight cases fixed before results. Across those case medians:

| binary | C median range | D median range |
|---|---:|---:|
| actual-main A/A | 0.9056–1.1719 | 0.9061–1.0912 |
| original baseline A/A | 0.9592–1.1020 | 0.9879–1.0919 |

These are observed ranges on eight cases, not statistical confidence bounds. Small AB differences must not be promoted as wins without considering this noise and the order groups.

## Correctness and compatibility

- Production/consumption matrix: **192/192 exact directed decodes**.
  - 96/96 cross-producer checks (actual-main→baseline and baseline→actual-main).
  - 96/96 same-producer/self checks in that matrix.
- AB timing workers: **2 040/2 040 exact self-roundtrips** = 1 440 warmups + 600 measured operations.
- Archive size/SHA-256 mismatches between production and timing phases: **0**.
- AB driver errors: **0**; all 48 rows completed with stable archives.

## Artifact boundary

No main, Release, upload, server, tag, source, or WASM artifact was changed. Post-run hashes of both compared WASM files and the holdout manifest remain the same. This was a one-time user-authorized evaluation, not rule selection; this holdout must not now be used to tune selectors or thresholds. Any new hypothesis needs a fresh independent validation set and a newly frozen protocol.

Raw evidence:

- `research/holdout-actual-main-vs-original-results.json` — aggregated per-case results and A/A controls.
- `research/holdout-actual-main-vs-original-ab.json` / `.log` — complete 48-case AB raw timing.
- `research/holdout-actual-main-vs-original-aa-main.json` and `...-aa-base.json` — A/A raw timing.
- `research/holdout-actual-main-vs-original-produce-{new,base}.json` and `...-consume-{new,base}.json` — production and 192-directed-decode records.
- `research/analyze_holdout_actual_main.py` — read-only aggregator with completeness and hash checks.
