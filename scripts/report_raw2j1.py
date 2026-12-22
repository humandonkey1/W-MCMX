#!/usr/bin/env python3
"""Render RAW2J1-RESULT.md from frozen J1 evidence + I1 comparison; stdlib only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path('/home/user/w-mcmx-raw2j1')
RESULTS = ROOT / 'results'
RUN = RESULTS / 'run-1'
REPORT = ROOT / 'RAW2J1-RESULT.md'


def load(path: Path):
    return json.loads(path.read_text())


def main() -> int:
    summary = load(RUN / 'summary.json')
    rows = load(RUN / 'rows.json')
    comparison = load(RESULTS / 'i1-comparison.json')
    audit = load(RESULTS / 'independent-audit.json')
    audit_run1 = load(RESULTS / 'independent-audit-run1.json')
    freeze = load(RESULTS / 'plan-freeze.json')
    final_hashes = load(RUN / 'final-hashes.json')

    def sha_file(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    case_lines = []
    for row in rows:
        gate = 'GATE' if row['gateIncluded'] else 'CONTROL'
        accepted = 'PASS' if row['acceptedPass'] else 'FAIL'
        case_lines.append(
            f"| {row['case']} | {row['category']} | {row['inputBytes']} | {row['archiveBytes']} | "
            f"{row['ratioDecimal']:.6f} ({row['ratioFraction']}) | {row['selectedTransform']} | {row['selectedCodec']} | "
            f"{row['selectedProbeIndex']} | {gate} | {accepted} |"
        )
    comp_lines = []
    for item in comparison['perCase']:
        comp_lines.append(
            f"| {item['case']} | {item['i1ArchiveBytes']} ({item['i1SelectedTransform']}/{item['i1SelectedCodec']}) | "
            f"{item['j1ArchiveBytes']} ({item['j1SelectedTransform']}/{item['j1SelectedCodec']}) | "
            f"{item['deltaC']:+d} | {item['verdict'].replace('_', ' ').title()} |"
        )
    stage_lines = []
    for name, size in comparison['newStageMinArchiveBytesAcrossCases'].items():
        stage_lines.append(f"| `{name}` | {size} |")
    elapsed = sum(row['elapsedMs'] for row in rows)
    text = f"""# RAW2-J1 result — finite same-corpus native regression evidence

Status: `{summary['status']}` — exact bytes/filename on all 12 cases; the
minimum-2× gate on the 11 non-empty cases passed 9/11 and failed
{', '.join('`' + name + '`' for name in summary['failedCases'])} (unchanged structural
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
{chr(10).join(case_lines)}

- Gate minimum (11 non-empty): `{summary['minimumCase']}` at
  {summary['minimumRatioFraction']} (C = {summary['minimumC']}, {summary['minimumTransform']}/{summary['minimumCodec']}) —
  size predicate FAIL, so the universal gate is **not** established.
- Overall minimum including the control: `{summary['overallMinimumCase']}` at
  {summary['overallMinimumRatioFraction']} (control only).
- Exact roundtrip 12/12; filename `input.bin` preserved 12/12;
  probe roundtrips {summary['probeOKCount']}/{summary['probeOKCount']} OK
  ({summary['probeErrorCount']} errors).
- Gate verdict: accepted {summary['accepted2xCases']}/11 — the same 9/11
  structural ceiling measured in every prior cycle.
- Selected codecs: {summary['selectedCodecCounts']}; selected transforms:
  {summary['selectedTransformCounts']}.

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
{chr(10).join(stage_lines)}

## Complete comparison to RAW2-I1 (previous cycle)

- Common configurations: 2,436 of 2,436 byte-identical (transforms 0..28 with
  unchanged header IDs and payloads; shared stage code kept verbatim). Zero
  recoded probes.
- 504 J1 probes are new (6 new stages × 7 codecs × 12 cases).
- Improvements {comparison['improvementsVsI1']}, equal {comparison['equalCasesVsI1']},
  regressions {comparison['regressionsVsI1']}, 2×-pass changes
  {len(comparison['acceptedPassChanges'])}.
- Historical disclosure retained: frozen F1 evidence contains an out-of-scope
  `lz77` text-en result (447 bytes) measured before the no-LZ constraint; it
  is not a target here and no LZ-family stage appears in this grid.

| case | I1 selection | J1 selection | ΔC (I1−J1) | verdict |
|---|---|---|---|---|
{chr(10).join(comp_lines)}

## Evidence and integrity

- Freeze: `results/plan-freeze.json` sha256
  `{sha_file(RESULTS / 'plan-freeze.json')}` — {len(freeze['requiredFiles'])} required
  files hashed before the run (plan, candidate, tests, scripts, prototype
  evidence, campaign constraints file, corpus + manifest, and all prior frozen
  cycles I1/H1/G1/F1/E1/D1/C1/B1/A1/RAW2 identities). Freeze disclosure: two
  aborted attempts occurred before any manifest was written (a missing
  `freeze-console.log` pin for G1/H1/I1, then unprefixed corpus filenames);
  both were configuration fixes of the freeze utility itself, recorded in
  `PRE-FREEZE-CORRECTIONS.md`, and the corrected freeze is the operative
  once-only freeze.
- Candidate: `raw2j1.py` sha256 `{sha_file(ROOT / 'raw2j1.py')}`.
- Pre-freeze: synthetic prototype 95 vectors × 6 new stages = 582 operations
  PASS (`attempts/synthetic-j1-prototype/`, stream sha256
  `f082c253ecf8051930021ace1f37a19dd53e8f9b704fb8182c2017bd7804d1b2`);
  synthetic tests passed twice with identical counts
  (`operations=3054`, `prefreeze-tests.log`).
- Once-only run: `results/run-1/` — 12 candidate compress calls, 2,940 probe
  encodes, 2,940 candidate self-decodes, 2,940 runner decodes; 5,880 probe
  files + 48 case files = 5,928 evidence files, all hashed in
  `evidence-hashes.json` (sha `{final_hashes['evidenceHashesSha256']}`). The
  runner was executed with its log redirected to `run-console.log`, so its
  observed process exit code (1) is the contract exit code for a gate FAIL;
  the authoritative outcome is `run-1/summary.json` status
  `{summary['status']}`. Summary sha `{final_hashes['summarySha256']}`;
  rows sha `{final_hashes['rowsSha256']}`.
- Independent audit (from-scratch reimplementation, never imports the
  candidate): `results/independent-audit.json` — **{audit['status']}**,
  {audit['checks']} checks, {audit['archiveDecodes']} independent probe decodes
  ({audit['rawPayloadDecodes']} raw + {audit['compressedPayloadDecodes']}
  compressed), sha `{sha_file(RESULTS / 'independent-audit.json')}`. Audit
  invocation disclosure (checker-assembly defects only, no evidence mutation):
  the first invocation aborted before writing output on a KeyError against
  leftover previous-cycle pin keys; the second invocation wrote
  `results/independent-audit-run1.json` (preserved, sha
  `{sha_file(RESULTS / 'independent-audit-run1.json')}`) failing only on two
  checker bugs (a corrupted I1 workspace constant and a stale required-file
  count literal {audit_run1['failures']}); the third invocation, after those
  two mechanical fixes, is the operative audit above. All three decoded the
  same immutable evidence; no check outcome was tuned to pass.
- I1 comparison: `results/i1-comparison.json` sha
  `{sha_file(RESULTS / 'i1-comparison.json')}` —
  {comparison['commonByteIdentical']} byte-identical +
  {comparison['commonHeaderRecode']} recoded + {comparison['newJ1Probes']} new;
  improvements {comparison['improvementsVsI1']}, equal
  {comparison['equalCasesVsI1']}, regressions {comparison['regressionsVsI1']},
  pass-changes {len(comparison['acceptedPassChanges'])}. The comparison reads
  I1 probes only as `.r2i1` from the I1 tree and J1 probes only as `.r2j1`
  from the J1 tree (explicitly distinct read lines, the failure mode recorded
  in the I1 corrections could not recur).
- Timing disclosure: compress-call elapsed times sum to {elapsed / 1000:.1f} s
  (`elapsedMs` per case in rows). RAW2-J1 was defined after I1/H1/G1/F1/E1/D1/
  C1/B1/A1 and the same corpus has been measured repeatedly; this is a
  regression comparison, not independent validation, and no timing or speed
  claim is made.

## Claim boundary

Finite same-corpus native regression evidence only. No universal, independent
validation, canonical WASM/JS, or timing claim. All prior evidence (RAW2,
A1..I1) remains frozen read-only; the runner was executed once; comparisons
were executed once each (audit disclosed above).
"""
    REPORT.write_text(text)
    print(json.dumps({'report': str(REPORT), 'sha256': sha_file(REPORT), 'status': summary['status']}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
