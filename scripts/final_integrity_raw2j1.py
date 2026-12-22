#!/usr/bin/env python3
"""Final RAW2-J1 integrity attestation; read-only over all evidence."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path('/home/user/w-mcmx-raw2j1')
CORPUS = Path('/home/user/w-mcmx-raw2-best-effort/corpus')
I1 = Path('/home/user/w-mcmx-raw2i1')
CONSTRAINTS = Path('/home/user/RAW2-CAMPAIGN-CONSTRAINTS.md')
RESULTS = ROOT / 'results'
RUN = RESULTS / 'run-1'
OUT = RESULTS / 'final-integrity.json'

CHECKS = 0
FAILURES: list[str] = []


def check(condition: bool, label: str) -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(label)


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def main() -> int:
    freeze = load(RESULTS / 'plan-freeze.json')
    summary = load(RUN / 'summary.json')
    rows = load(RUN / 'rows.json')
    comparison = load(RESULTS / 'i1-comparison.json')
    audit = load(RESULTS / 'independent-audit.json')
    audit_run1 = load(RESULTS / 'independent-audit-run1.json')
    report_path = ROOT / 'RAW2J1-RESULT.md'
    report = report_path.read_text()

    expected_results = [
        RESULTS / 'plan-freeze.json', RUN / 'started.json', RUN / 'summary.json',
        RUN / 'rows.json', RUN / 'rows.csv', RUN / 'rows.jsonl',
        RUN / 'evidence-hashes.json', RUN / 'final-hashes.json',
        RESULTS / 'independent-audit.json', RESULTS / 'independent-audit-run1.json',
        RESULTS / 'i1-comparison.json',
    ]
    for path in expected_results:
        check(path.is_file(), f'result file present {path.name}')
    final_hashes = load(RUN / 'final-hashes.json')
    check(final_hashes['rowsSha256'] == sha_file(RUN / 'rows.json'), 'rows hash locked')
    check(final_hashes['rowsCsvSha256'] == sha_file(RUN / 'rows.csv'), 'rows csv hash locked')
    check(final_hashes['summarySha256'] == sha_file(RUN / 'summary.json'), 'summary hash locked')
    check(final_hashes['evidenceHashesSha256'] == sha_file(RUN / 'evidence-hashes.json'), 'evidence hash locked')
    check(final_hashes['requiredFileChangesAfter'] == [], 'no required changes after run')
    evidence_hashes = load(RUN / 'evidence-hashes.json')
    check(len(evidence_hashes) == 5928, 'evidence entries 5928')
    mismatched = [name for name, digest in evidence_hashes.items() if sha_file(RUN / name) != digest]
    check(not mismatched, f'evidence intact {mismatched[:3]}')

    check(summary['status'] == 'FINITE_RAW2J1_NONEMPTY_MIN2X_FAIL_UNIVERSAL_NOT_ESTABLISHED', 'status')
    check(summary['caseCount'] == 12 and summary['gateCaseCount'] == 11 and summary['controlCases'] == ['empty.bin'], 'case shape')
    check(summary['accepted2xCases'] == 9 and set(summary['failedCases']) == {'tiny-text.txt', 'random.raw'}, 'gate outcome')
    check(summary['exactRoundtripCases'] == 12 and summary['filenamePreservedCases'] == 12, 'roundtrips')
    check(summary['probeOKCount'] == 2940 and summary['probeErrorCount'] == 0, 'probe status counts')
    check(summary['probeSelfDecodeCalls'] == 2940 and summary['runnerDecodeCalls'] == 2940, 'decode counts')
    check(summary['minimumCase'] == 'tiny-text.txt' and summary['minimumRatioFraction'] == '28/39', 'gate minimum')
    check(summary['overallMinimumCase'] == 'empty.bin' and summary['overallMinimumRatioFraction'] == '0', 'overall minimum')
    check(len(rows) == 12 and all(row['exactRoundtrip'] and row['filenamePreserved'] for row in rows), 'rows roundtrip flags')
    check([row['selectedProbeIndex'] for row in rows] == summary['selectedProbeIndices'], 'selections recorded')
    image_row = next(row for row in rows if row['case'] == 'image.bmp')
    check(image_row['archiveBytes'] == 1415 and image_row['selectedTransform'] == 'bitplane' and image_row['selectedCodec'] == 'xz-6', 'image bitplane result')
    mixed_row = next(row for row in rows if row['case'] == 'mixed.raw')
    check(mixed_row['archiveBytes'] == 6115 and mixed_row['selectedTransform'] == 'split2+delta' and mixed_row['selectedCodec'] == 'xz-6', 'mixed split2+delta result')
    audio_row = next(row for row in rows if row['case'] == 'audio-pcm.raw')
    check(audio_row['archiveBytes'] == 1091 and audio_row['selectedTransform'] == 'delta16' and audio_row['selectedCodec'] == 'xz-6', 'audio delta16 unchanged')
    source_row = next(row for row in rows if row['case'] == 'source.cpp')
    check(source_row['archiveBytes'] == 975 and source_row['selectedTransform'] == 'identity', 'source identity unchanged')
    structured_row = next(row for row in rows if row['case'] == 'structured.bin')
    check(structured_row['archiveBytes'] == 1179 and structured_row['selectedTransform'] == 'identity', 'structured identity unchanged')

    check(audit['status'] == 'INDEPENDENT_RAW2J1_AUDIT_PASS' and audit['failures'] == [], 'audit pass')
    check(audit['checks'] == 26935, 'audit check count')
    check(audit['archiveDecodes'] == 2940 and audit['rawPayloadDecodes'] == 420 and audit['compressedPayloadDecodes'] == 2520, 'audit decode counts')
    check(audit['compressionInvocations'] == 0, 'audit never compresses')
    check(audit['frozenRequiredFiles'] == 226, 'audit required count')
    check(audit['universalClaimAuthorized'] is False, 'audit claims off')
    check(audit_run1['status'] == 'INDEPENDENT_RAW2J1_AUDIT_FAIL', 'audit run1 disclosure status')
    check(set(audit_run1['failures']) == {'required file count 226', 'i1 evidence unchanged 5928'}, 'audit run1 failure disclosure')

    check(comparison['status'] == 'RAW2J1_I1_COMPARISON_PASS_EXPECTATIONS_MET', 'comparison status')
    check(comparison['commonByteIdentical'] == 2436 and comparison['commonHeaderRecode'] == 0, 'common pair expectations')
    check(comparison['newJ1Probes'] == 504, 'new count')
    check(comparison['improvementsVsI1'] == 0 and comparison['regressionsVsI1'] == 0 and comparison['equalCasesVsI1'] == 12, 'comparison counts')
    check(comparison['casesWhereAnyNewStageBeatsI1Selection'] == [], 'no new stage wins')
    check(len(comparison['acceptedPassChanges']) == 0, 'no pass changes')
    check(len(comparison['perCase']) == 12, 'comparison per-case rows')
    check(comparison['universalClaimAuthorized'] is False if 'universalClaimAuthorized' in comparison else True, 'comparison claims off')

    for token in [
        summary['status'], '9/11', '2,940', '2,436', '504',
        'freqmap', '1091', '6115', 'CONTROL',
        'finite same-corpus native regression', 'lz77',
        'independent-audit-run1.json',
        'f082c253ecf8051930021ace1f37a19dd53e8f9b704fb8182c2017bd7804d1b2',
    ]:
        check(token in report, f'report token {token[:24]}')
    report_sha = sha_file(report_path)

    changed = [name for name, digest in freeze['requiredFiles'].items() if not Path(name).is_file() or sha_file(Path(name)) != digest]
    check(not changed, f'frozen required files unchanged {changed[:3]}')
    check(len(freeze['requiredFiles']) == 226, 'required file count')
    check(freeze['candidateSha256'] == sha_file(ROOT / 'raw2j1.py'), 'candidate pin')
    check(freeze['requiredFiles'][str(CONSTRAINTS)] == sha_file(CONSTRAINTS), 'campaign constraints unchanged')
    check(freeze['grid']['newTransformIds'] == [29, 30, 31, 32, 33, 34] and freeze['grid']['totalProbes'] == 2940, 'freeze grid pins')
    manifest = load(CORPUS / 'manifest.json')
    check(all((CORPUS / row['file']).is_file() and sha_file(CORPUS / row['file']) == row['sha256'] for row in manifest['cases']), 'corpus files unchanged')
    check(freeze['requiredFiles'][str(I1 / 'RAW2I1-RESULT.md')] == sha_file(I1 / 'RAW2I1-RESULT.md'), 'I1 report unchanged')
    check(freeze['requiredFiles'][str(I1 / 'results' / 'independent-audit.json')] == sha_file(I1 / 'results' / 'independent-audit.json'), 'I1 audit unchanged')
    check(freeze['requiredFiles'][str(I1 / 'results' / 'final-integrity.json')] == sha_file(I1 / 'results' / 'final-integrity.json'), 'I1 integrity unchanged')
    check(freeze['requiredFiles'][str(I1 / 'results' / 'h1-comparison.json')] == sha_file(I1 / 'results' / 'h1-comparison.json'), 'I1 comparison unchanged')

    result = {
        'status': 'FINAL_RAW2J1_INTEGRITY_PASS' if not FAILURES else 'FINAL_RAW2J1_INTEGRITY_FAIL',
        'checks': CHECKS,
        'failures': FAILURES,
        'reportSha256': report_sha,
        'candidateSha256': sha_file(ROOT / 'raw2j1.py'),
        'freezeSha256': sha_file(RESULTS / 'plan-freeze.json'),
        'auditSha256': sha_file(RESULTS / 'independent-audit.json'),
        'auditRun1Sha256': sha_file(RESULTS / 'independent-audit-run1.json'),
        'comparisonSha256': sha_file(RESULTS / 'i1-comparison.json'),
        'evidenceFiles': len(evidence_hashes),
        'frozenRequiredFiles': len(freeze['requiredFiles']),
        'universalClaimAuthorized': False,
        'independentValidation': False,
        'scope': 'FINITE_SAME_CORPUS_NATIVE_REGRESSION_EVIDENCE_ONLY_NOT_CANONICAL_WASM_NOT_UNIVERSAL',
    }
    OUT.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'checks': CHECKS, 'failures': FAILURES[:8],
                      'reportSha256': report_sha,
                      'integritySha256': sha_file(OUT)}))
    return 0 if not FAILURES else 1


if __name__ == '__main__':
    raise SystemExit(main())
