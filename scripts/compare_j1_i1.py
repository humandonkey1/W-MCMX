#!/usr/bin/env python3
"""Compare RAW2-J1 and frozen RAW2-I1 evidence; never mutates either tree.

The I1 (old) side reads ONLY ``.r2i1`` probe files from w-mcmx-raw2i1; the J1
(new) side reads ONLY ``.r2j1`` probe files from w-mcmx-raw2j1. Both read
lines are checked before execution (see PRE-FREEZE-CORRECTIONS of RAW2-I1 for
the chained-replacement failure mode this structure avoids).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

I1 = Path('/home/user/w-mcmx-raw2i1')
J1 = Path('/home/user/w-mcmx-raw2j1')
OUT = J1 / 'results' / 'i1-comparison.json'

OLD_EXT = '.r2i1'
NEW_EXT = '.r2j1'
COMMON_PROBES = 203          # I1 grid: 29 transforms x 7 codecs
TOTAL_PROBES = 245           # J1 grid: 35 transforms x 7 codecs
NEW_STAGES = ['freqmap', 'freqmap+rle2', 'split8', 'split2+ddelta', 'delta16+split2', 'bitplane+delta']


def main() -> int:
    i1_rows = json.loads((I1 / 'results' / 'run-1' / 'rows.json').read_text())
    j1_rows = json.loads((J1 / 'results' / 'run-1' / 'rows.json').read_text())
    assert [row['case'] for row in i1_rows] == [row['case'] for row in j1_rows], 'case order'
    identical_pairs = 0
    recoded_pairs = 0
    new_probes = 0
    per_case = []
    improvements = 0
    regressions = 0
    equal_cases = 0
    pass_changes = []
    new_stage_min_sizes = {name: None for name in NEW_STAGES}
    new_stage_wins = []
    for case_index, (i1_row, j1_row) in enumerate(zip(i1_rows, j1_rows)):
        case = i1_row['case']
        i1_probe_dir = Path(i1_row['probeDirectory'])
        j1_probe_dir = Path(j1_row['probeDirectory'])
        assert i1_probe_dir.is_dir() and j1_probe_dir.is_dir()
        case_identical = 0
        for probe_index in range(COMMON_PROBES):
            old_path = i1_probe_dir / f'{probe_index:03d}{OLD_EXT}'
            new_path = j1_probe_dir / f'{probe_index:03d}{NEW_EXT}'
            old_data = old_path.read_bytes()
            new_data = new_path.read_bytes()
            if old_data == new_data:
                identical_pairs += 1
                case_identical += 1
            elif old_data[1:] == new_data[1:] and old_data[0] != new_data[0]:
                recoded_pairs += 1
            else:
                raise AssertionError(f'expected byte-identity {case}/{probe_index}')
        j1_report = json.loads((j1_probe_dir.parent / 'probe-report.json').read_text())
        rows_by_index = {row['probeIndex']: row for row in j1_report['probeRows']}
        for probe_index in range(COMMON_PROBES, TOTAL_PROBES):
            new_data = (j1_probe_dir / f'{probe_index:03d}{NEW_EXT}').read_bytes()
            transform_id = probe_index // 7
            name = j1_report['probeRows'][probe_index]['transform']
            assert name in NEW_STAGES, name
            new_probes += 1
            if new_stage_min_sizes[name] is None or len(new_data) < new_stage_min_sizes[name]:
                new_stage_min_sizes[name] = len(new_data)
        case_best_new = min(rows_by_index[i]['archiveBytes'] for i in range(COMMON_PROBES, TOTAL_PROBES))
        any_new_stage_beats_selection = case_best_new < i1_row['archiveBytes']
        if any_new_stage_beats_selection:
            new_stage_wins.append(case)
        delta = i1_row['archiveBytes'] - j1_row['archiveBytes']
        if delta > 0:
            verdict = 'J1_IMPROVED_VS_I1'
            improvements += 1
        elif delta < 0:
            verdict = 'J1_WORSE_THAN_I1'
            regressions += 1
        else:
            verdict = 'J1_EQUAL_TO_I1'
            equal_cases += 1
        change = None
        if bool(i1_row['acceptedPass']) != bool(j1_row['acceptedPass']):
            change = f"{case}: {i1_row['acceptedPass']}->{j1_row['acceptedPass']}"
            pass_changes.append(change)
        per_case.append({
            'case': case,
            'i1ArchiveBytes': i1_row['archiveBytes'],
            'j1ArchiveBytes': j1_row['archiveBytes'],
            'deltaC': delta,
            'i1SelectedProbeIndex': i1_row['selectedProbeIndex'],
            'j1SelectedProbeIndex': j1_row['selectedProbeIndex'],
            'i1SelectedTransform': i1_row['selectedTransform'],
            'j1SelectedTransform': j1_row['selectedTransform'],
            'i1SelectedCodec': i1_row['selectedCodec'],
            'j1SelectedCodec': j1_row['selectedCodec'],
            'commonByteIdenticalProbes': case_identical,
            'newJ1StageBestArchiveBytes': case_best_new,
            'newStageBeatsI1Selection': any_new_stage_beats_selection,
            'verdict': verdict,
            'acceptedPassChange': change,
        })
    assert identical_pairs == 2436, identical_pairs
    assert recoded_pairs == 0, recoded_pairs
    assert new_probes == 504, new_probes
    expectations = (identical_pairs == 2436 and recoded_pairs == 0 and new_probes == 504 and not pass_changes)
    result = {
        'schema': 1,
        'status': 'RAW2J1_I1_COMPARISON_PASS_EXPECTATIONS_MET' if expectations else 'RAW2J1_I1_COMPARISON_MISMATCH_UNRESOLVED',
        'oldCycle': 'RAW2-I1',
        'newCycle': 'RAW2-J1',
        'commonPairsTotal': identical_pairs + recoded_pairs,
        'commonByteIdentical': identical_pairs,
        'commonHeaderRecode': recoded_pairs,
        'newJ1Probes': new_probes,
        'commonByteIdentityFraction': f'{identical_pairs}/2436',
        'improvementsVsI1': improvements,
        'regressionsVsI1': regressions,
        'equalCasesVsI1': equal_cases,
        'acceptedPassChanges': pass_changes,
        'newStageMinArchiveBytesAcrossCases': new_stage_min_sizes,
        'casesWhereAnyNewStageBeatsI1Selection': new_stage_wins,
        'perCase': per_case,
        'scope': 'FINITE_SAME_CORPUS_COMPARISON_ONLY_NOT_CANONICAL_WASM_NOT_UNIVERSAL',
        'historicalDisclosure': 'Frozen F1 evidence contains an out-of-scope lz77 text-en 447-byte result from before the no-LZ constraint. It is not a target here. All compared probes are the same finite 12-case corpus evidence, common probes byte-identical.',
    }
    OUT.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'identical': identical_pairs,
                      'recode': recoded_pairs, 'new': new_probes,
                      'improvements': improvements, 'regressions': regressions,
                      'newStageWins': new_stage_wins,
                      'sha256': hashlib.sha256(OUT.read_bytes()).hexdigest()}))
    return 0 if expectations else 1


if __name__ == '__main__':
    raise SystemExit(main())
