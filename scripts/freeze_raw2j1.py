#!/usr/bin/env python3
"""Once-only pre-run freeze for RAW2-J1; stdlib only."""
from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path('/home/user/w-mcmx-raw2j1')
CORPUS = Path('/home/user/w-mcmx-raw2-best-effort/corpus')
RESULTS = ROOT / 'results'
FREEZE = RESULTS / 'plan-freeze.json'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    if FREEZE.exists():
        raise SystemExit('refusing to overwrite existing plan freeze')
    required_paths = [
        'raw2j1.py', 'test_raw2j1.py', 'prefreeze-tests.log',
        'RAW2J1-PLAN.md', 'PRE-FREEZE-CORRECTIONS.md',
        'attempts/synthetic-j1-prototype/prototype_j1.py',
        'attempts/synthetic-j1-prototype/prototype-console.log',
    ]
    prior = {
        'b1': dict(root=['PRE-FREEZE-CORRECTIONS.md', 'RAW2B1-PLAN.md', 'RAW2B1-RESULT.md', 'final-integrity-console.log', 'freeze-console.log', 'prefreeze-tests.log', 'raw2b1.py', 'report-console.log', 'run-console.log', 'test_raw2b1.py'],
                   scripts=['audit_raw2b1.py', 'final_integrity_raw2b1.py', 'freeze_raw2b1.py', 'report_raw2b1.py', 'run_raw2b1.py'],
                   results=['final-integrity.json', 'independent-audit.json', 'plan-freeze.json'], compare=None),
        'c1': dict(root=['PRE-FREEZE-CORRECTIONS.md', 'RAW2C1-PLAN.md', 'RAW2C1-RESULT.md', 'final-integrity-console.log', 'freeze-console.log', 'prefreeze-tests.log', 'raw2c1.py', 'report-console.log', 'run-console.log', 'test_raw2c1.py'],
                   scripts=['audit_raw2c1.py', 'compare_c1_b1.py', 'final_integrity_raw2c1.py', 'freeze_raw2c1.py', 'report_raw2c1.py', 'run_raw2c1.py'],
                   results=['final-integrity.json', 'independent-audit.json', 'plan-freeze.json'], compare='b1-comparison.json'),
        'd1': dict(root=['PRE-FREEZE-CORRECTIONS.md', 'RAW2D1-PLAN.md', 'RAW2D1-RESULT.md', 'freeze-console.log', 'prefreeze-tests.log', 'raw2d1.py', 'run-console.log', 'test_raw2d1.py'],
                   scripts=['audit_raw2d1.py', 'compare_d1_c1.py', 'final_integrity_raw2d1.py', 'freeze_raw2d1.py', 'report_raw2d1.py', 'run_raw2d1.py'],
                   results=['final-integrity.json', 'independent-audit.json', 'plan-freeze.json'], compare='c1-comparison.json'),
        'e1': dict(root=['PRE-FREEZE-CORRECTIONS.md', 'RAW2E1-PLAN.md', 'RAW2E1-RESULT.md', 'freeze-console.log', 'prefreeze-tests.log', 'raw2e1.py', 'run-console.log', 'test_raw2e1.py'],
                   scripts=['audit_raw2e1.py', 'compare_e1_d1.py', 'final_integrity_raw2e1.py', 'freeze_raw2e1.py', 'report_raw2e1.py', 'run_raw2e1.py'],
                   results=['final-integrity.json', 'independent-audit.json', 'plan-freeze.json'], compare='d1-comparison.json'),
        'f1': dict(root=['PRE-FREEZE-CORRECTIONS.md', 'RAW2F1-PLAN.md', 'RAW2F1-RESULT.md', 'freeze-console.log', 'prefreeze-tests.log', 'raw2f1.py', 'run-console.log', 'test_raw2f1.py'],
                   scripts=['audit_raw2f1.py', 'compare_f1_e1.py', 'final_integrity_raw2f1.py', 'freeze_raw2f1.py', 'report_raw2f1.py', 'run_raw2f1.py'],
                   results=['final-integrity.json', 'independent-audit.json', 'plan-freeze.json'], compare='e1-comparison.json'),
        'g1': dict(root=['AUDIT-CORRECTION.md', 'PRE-FREEZE-CORRECTIONS.md', 'RAW2G1-PLAN.md', 'RAW2G1-RESULT.md', 'prefreeze-tests.log', 'raw2g1.py', 'run-console.log', 'test_raw2g1.py'],
                   scripts=['audit_raw2g1.py', 'compare_g1_f1.py', 'final_integrity_raw2g1.py', 'freeze_raw2g1.py', 'report_raw2g1.py', 'run_raw2g1.py'],
                   results=['final-integrity.json', 'independent-audit-run1.json', 'independent-audit.json', 'plan-freeze.json'], compare='f1-comparison.json'),
        'h1': dict(root=['PRE-FREEZE-CORRECTIONS.md', 'RAW2H1-PLAN.md', 'RAW2H1-RESULT.md', 'audit_h1_core.tmp', 'audit_h1_main.tmp', 'prefreeze-tests.log', 'raw2h1.py', 'run-console.log', 'test_raw2h1.py'],
                   scripts=['audit_raw2h1.py', 'compare_h1_g1.py', 'final_integrity_raw2h1.py', 'freeze_raw2h1.py', 'report_raw2h1.py', 'run_raw2h1.py'],
                   results=['final-integrity.json', 'g1-comparison.json', 'independent-audit.json', 'plan-freeze.json'], compare=None),
        'i1': dict(root=['PRE-FREEZE-CORRECTIONS.md', 'RAW2I1-PLAN.md', 'RAW2I1-RESULT.md', 'audit_i1_core.tmp', 'audit_i1_main.tmp', 'prefreeze-tests.log', 'raw2i1.py', 'run-console.log', 'test_raw2i1.py'],
                   scripts=['audit_raw2i1.py', 'compare_i1_h1.py', 'final_integrity_raw2i1.py', 'freeze_raw2i1.py', 'report_raw2i1.py', 'run_raw2i1.py'],
                   results=['final-integrity.json', 'h1-comparison.json', 'independent-audit.json', 'plan-freeze.json'], compare=None),
    }
    run1_top = ['evidence-hashes.json', 'final-hashes.json', 'rows.csv', 'rows.json', 'rows.jsonl', 'started.json', 'summary.json']
    for cycle, spec in prior.items():
        workspace = Path(f'/home/user/w-mcmx-raw2{cycle}')
        for name in spec['root']:
            required_paths.append(str(workspace / name))
        for name in spec['scripts']:
            required_paths.append(str(workspace / 'scripts' / name))
        for name in spec['results']:
            required_paths.append(str(workspace / 'results' / name))
        if spec['compare']:
            required_paths.append(str(workspace / 'results' / spec['compare']))
        for name in run1_top:
            required_paths.append(str(workspace / 'results' / 'run-1' / name))
    for name in (
        'empty.bin', 'tiny-text.txt', 'text-en.txt', 'text-ru.txt',
        'source.cpp', 'table.csv', 'records.json', 'audio-pcm.raw',
        'image.bmp', 'structured.bin', 'mixed.raw', 'random.raw',
        'manifest.json',
    ):
        required_paths.append(str(CORPUS / name))
    required_paths.append('/home/user/RAW2-CAMPAIGN-CONSTRAINTS.md')
    required = {}
    for name in required_paths:
        path = Path(name)
        if not path.is_file():
            raise SystemExit(f'missing required file before freeze: {path}')
        required[name] = sha(path)
    candidate = ROOT / 'raw2j1.py'
    if len(required) != 226:
        raise SystemExit(f'expected 226 required files, got {len(required)}')
    text = '\n'.join(f'{sha(Path(name))}  {name}' for name in sorted(required))
    manifest = {
        'schema': 1,
        'cycle': 'RAW2-J1',
        'status': 'FROZEN_BEFORE_RAW2J1_REGRESSION_RUN',
        'frozenAt': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'plan': 'RAW2J1-PLAN.md',
        'planStatus': 'PRE_REGISTERED_BEFORE_CANDIDATE_TESTS_AND_RUN',
        'candidate': str(candidate),
        'candidateSha256': sha(candidate),
        'prototype': {
            'path': 'attempts/synthetic-j1-prototype/prototype_j1.py',
            'console': 'attempts/synthetic-j1-prototype/prototype-console.log',
            'status': 'RAW2J1_PROTOTYPE_PASS vectors=95 stages=6 operations=582',
            'streamSha256': 'f082c253ecf8051930021ace1f37a19dd53e8f9b704fb8182c2017bd7804d1b2',
            'syntheticOnly': True,
        },
        'grid': {
            'transforms': 35, 'codecs': 7, 'probesPerCase': 245,
            'cases': 12, 'totalProbes': 2940,
            'headerProbeIds': '0..139 (transform*4 + codecGroup); 140..255 reserved',
            'newTransformIds': [29, 30, 31, 32, 33, 34],
            'newTransformNames': ['freqmap', 'freqmap+rle2', 'split8', 'split2+ddelta', 'delta16+split2', 'bitplane+delta'],
            'first29TransformsByteIdenticalTo': 'RAW2-I1',
        },
        'selection': 'minimum whole archive bytes including compact header (ID + ULEB128 filename length + actual filename) and actual filename input.bin; earliest probe wins exact ties; runner re-verifies on all 2940 probes',
        'gate': 'exact bytes/filename 12/12; N >= 2*C on the 11 non-empty cases; empty.bin control excluded only by explicit user selection',
        'priorEvidencePinned': True,
        'priorEvidenceNeverEdited': True,
        'requiredFileCount': len(required),
        'requiredFilesManifestSha256': hashlib.sha256(text.encode()).hexdigest(),
        'requiredFiles': required,
    }
    FREEZE.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print('FROZEN_BEFORE_RAW2J1_REGRESSION_RUN')
    print(f'required_files={len(required)}')
    print(f"candidate_sha256={manifest['candidateSha256']}")
    print(f"plan_freeze_sha256={sha(FREEZE)}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
