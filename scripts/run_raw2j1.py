#!/usr/bin/env python3
"""Once-only frozen RAW2-J1 non-empty minimum-gate runner; stdlib only."""
from __future__ import annotations

import csv
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import time

ROOT = Path('/home/user/w-mcmx-raw2j1')
CORPUS = Path('/home/user/w-mcmx-raw2-best-effort/corpus')
RESULTS = ROOT / 'results'
FREEZE = RESULTS / 'plan-freeze.json'
RUN = RESULTS / 'run-1'


class CorrectnessError(Exception):
    pass


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def load(path: Path):
    return json.loads(path.read_text())


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def verify_required(freeze: dict) -> list[str]:
    changes = []
    for name, expected in freeze['requiredFiles'].items():
        path = Path(name)
        if not path.is_file() or sha(path) != expected:
            changes.append(name)
    return changes


def safe(value: str) -> str:
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', value)


def load_candidate():
    path = ROOT / 'raw2j1.py'
    spec = importlib.util.spec_from_file_location('raw2j1_frozen', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_rows(rows: list[dict]) -> None:
    dump(RUN / 'rows.json', rows)
    fields = [
        'caseIndex', 'case', 'category', 'gateRole', 'gateIncluded',
        'inputBytes', 'inputSha256', 'archiveBytes', 'archiveSha256',
        'decodedBytes', 'decodedSha256', 'filename', 'decodedFilename',
        'exactRoundtrip', 'filenamePreserved', 'ratioFraction', 'ratioDecimal',
        'sizePredicatePass', 'acceptedPass', 'selectedProbeIndex',
        'selectedCodec', 'selectedTransform', 'probeCount', 'probeOKCount',
        'probeErrorCount', 'probeSelfDecodeCalls', 'runnerDecodeCalls',
        'status', 'error', 'elapsedMs', 'archiveFile', 'decodedFile',
        'probeReportFile', 'probeDirectory',
    ]
    with (RUN / 'rows.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def save_evidence_hashes() -> str:
    mapping = {
        str(path.relative_to(RUN)): sha(path)
        for path in sorted(RUN.glob('cases/**/*')) if path.is_file()
    }
    path = RUN / 'evidence-hashes.json'
    dump(path, mapping)
    return sha(path)


def main() -> int:
    if RUN.exists():
        print('RAW2J1_REFUSAL_ONCE_ONLY_RUN_EXISTS')
        return 3
    if not FREEZE.is_file():
        print('RAW2J1_REFUSAL_MISSING_FREEZE')
        return 3
    freeze = load(FREEZE)
    changes = verify_required(freeze)
    if changes:
        dump(RESULTS / 'preflight-failure.json', {'status': 'PREFLIGHT_FAIL', 'changes': changes})
        print('RAW2J1_PREFLIGHT_FAIL')
        return 3
    manifest = load(CORPUS / 'manifest.json')
    cases = manifest['cases']
    if len(cases) != 12 or sum(case['bytes'] > 0 for case in cases) != 11 or sum(case['bytes'] == 0 for case in cases) != 1:
        dump(RESULTS / 'preflight-failure.json', {'status': 'PREFLIGHT_FAIL', 'error': 'expected 12 cases: 11 non-empty gate plus one empty control'})
        print('RAW2J1_PREFLIGHT_FAIL_DOMAIN')
        return 3
    candidate = load_candidate()
    RUN.mkdir(parents=True)
    dump(RUN / 'started.json', {
        'status': 'STARTED', 'freezeSha256': sha(FREEZE),
        'candidateSha256': sha(ROOT / 'raw2j1.py'),
        'expectedCases': 12, 'expectedGateCases': 11, 'expectedControlCases': 1,
        'probesPerCase': 245, 'userDomainSelection': 'same_11',
        'userMechanismSelection': 'stdlib',
    })
    rows = []
    infrastructure = []
    correctness = []
    runner_decode_calls = 0
    current_case = None
    try:
        for case_index, case in enumerate(cases):
            current_case = case['file']
            pair = RUN / 'cases' / f'{case_index:02d}-{safe(case["file"])}'
            pair.mkdir(parents=True, exist_ok=False)
            data = (CORPUS / case['file']).read_bytes()
            if len(data) != case['bytes'] or sha_bytes(data) != case['sha256']:
                raise RuntimeError('corpus identity mismatch: ' + case['file'])
            started = time.monotonic()
            archive, report, probe_archives = candidate.compress_with_evidence(data, 'input.bin')
            elapsed = (time.monotonic() - started) * 1000
            probe_dir = pair / 'probes'
            probe_dir.mkdir()
            probe_report_path = pair / 'probe-report.json'
            dump(probe_report_path, report)
            expected_probe_ids = [(transform_id, codec_id) for transform_id in range(35) for codec_id in range(7)]
            if report['probeCount'] != 245 or len(report['probeRows']) != 245 or len(probe_archives) != 245:
                raise CorrectnessError('probe report shape mismatch: ' + case['file'])
            if [(item['transformId'], item['codecId']) for item in report['probeRows']] != expected_probe_ids:
                raise CorrectnessError('probe order mismatch: ' + case['file'])
            if [item['probeIndex'] for item in report['probeRows']] != list(range(245)):
                raise CorrectnessError('probe indices mismatch: ' + case['file'])
            if report.get('encoder') != 'RAW2-J1' or report.get('format') != 'R2J1':
                raise CorrectnessError('encoder/format identity mismatch: ' + case['file'])
            if sum(item['selected'] for item in report['probeRows']) != 1:
                raise CorrectnessError('selected probe count mismatch: ' + case['file'])
            if report['probeSelfDecodeCalls'] != sum(item is not None for item in probe_archives):
                raise CorrectnessError('candidate self-decode count mismatch: ' + case['file'])
            case_runner_decodes = 0
            decoded_by_probe = {}
            filename_by_probe = {}
            for item, probe_archive in zip(report['probeRows'], probe_archives):
                probe_index = item['probeIndex']
                expected_group = (0, 1, 1, 1, 2, 3, 3)[item['codecId']]
                expected_header = item['transformId'] * 4 + expected_group
                if item['codecGroupId'] != expected_group or item['headerProbeId'] != expected_header:
                    raise CorrectnessError(f'header group report mismatch {case["file"]}/{probe_index}')
                archive_path = probe_dir / f'{probe_index:03d}.r2j1'
                decoded_path = probe_dir / f'{probe_index:03d}.decoded'
                if probe_archive is None:
                    if item['status'] == 'OK' or item['archiveBytes'] is not None:
                        raise CorrectnessError(f'missing probe archive {case["file"]}/{probe_index}')
                    continue
                if not probe_archive or probe_archive[0] != item['headerProbeId']:
                    raise CorrectnessError(f'header group archive mismatch {case["file"]}/{probe_index}')
                archive_path.write_bytes(probe_archive)
                if item['archiveBytes'] != len(probe_archive) or item['archiveSha256'] != sha_bytes(probe_archive):
                    raise CorrectnessError(f'probe archive identity mismatch {case["file"]}/{probe_index}')
                runner_decode_calls += 1
                case_runner_decodes += 1
                try:
                    probe_decoded, probe_filename = candidate.decompress_bytes(probe_archive)
                except Exception as error:
                    (probe_dir / f'{probe_index:03d}.decode-error.txt').write_text(f'{type(error).__name__}: {error}\n')
                    if item['status'] == 'OK':
                        raise CorrectnessError(f'OK probe failed runner decode {case["file"]}/{probe_index}') from error
                    continue
                decoded_path.write_bytes(probe_decoded)
                decoded_by_probe[probe_index] = probe_decoded
                filename_by_probe[probe_index] = probe_filename
                runner_exact = probe_decoded == data and probe_filename == 'input.bin'
                if item['exactRoundtrip'] != runner_exact or (item['status'] == 'OK') != runner_exact:
                    raise CorrectnessError(f'probe roundtrip status mismatch {case["file"]}/{probe_index}')
            valid_probes = [item for item in report['probeRows'] if item['status'] == 'OK' and item['exactRoundtrip']]
            if not valid_probes:
                raise CorrectnessError('no valid probe: ' + case['file'])
            minimum_probe_size = min(item['archiveBytes'] for item in valid_probes)
            expected_selected = next(item['probeIndex'] for item in valid_probes if item['archiveBytes'] == minimum_probe_size)
            if report['selectedProbeIndex'] != expected_selected:
                raise CorrectnessError('selected probe violates minimum/earliest-tie rule: ' + case['file'])
            selected_index = report['selectedProbeIndex']
            selected_item = report['probeRows'][selected_index]
            if report['selectedHeaderProbeId'] != selected_item['headerProbeId'] or report['selectedCodecGroupId'] != selected_item['codecGroupId']:
                raise CorrectnessError('selected header group identity mismatch: ' + case['file'])
            if probe_archives[selected_index] != archive or selected_index not in decoded_by_probe:
                raise CorrectnessError('selected evidence mismatch: ' + case['file'])
            decoded = decoded_by_probe[selected_index]
            decoded_filename = filename_by_probe[selected_index]
            if report['archiveBytes'] != len(archive) or report['archiveSha256'] != sha_bytes(archive):
                raise CorrectnessError('selected archive identity mismatch: ' + case['file'])
            archive_path = pair / 'archive.r2j1'
            decoded_path = pair / 'decoded.bin'
            archive_path.write_bytes(archive)
            decoded_path.write_bytes(decoded)
            exact = decoded == data
            filename_ok = decoded_filename == 'input.bin'
            n = len(data)
            c = len(archive)
            fraction = Fraction(n, c)
            size_pass = n >= 2 * c
            accepted = exact and filename_ok and size_pass
            gate_included = n > 0
            row = {
                'caseIndex': case_index, 'case': case['file'], 'category': case['category'],
                'gateRole': 'gate' if gate_included else 'empty-control', 'gateIncluded': gate_included,
                'inputBytes': n, 'inputSha256': sha_bytes(data),
                'archiveBytes': c, 'archiveSha256': sha_bytes(archive),
                'decodedBytes': len(decoded), 'decodedSha256': sha_bytes(decoded),
                'filename': 'input.bin', 'decodedFilename': decoded_filename,
                'exactRoundtrip': exact, 'filenamePreserved': filename_ok,
                'ratioFraction': str(fraction), 'ratioDecimal': float(fraction),
                'sizePredicatePass': size_pass, 'acceptedPass': accepted,
                'selectedProbeIndex': selected_index,
                'selectedCodec': report['selectedCodec'], 'selectedTransform': report['selectedTransform'],
                'probeCount': report['probeCount'], 'probeOKCount': sum(item['status'] == 'OK' for item in report['probeRows']),
                'probeErrorCount': sum(item['status'] != 'OK' for item in report['probeRows']),
                'probeSelfDecodeCalls': report['probeSelfDecodeCalls'], 'runnerDecodeCalls': case_runner_decodes,
                'status': 'PASS_ROUNDTRIP' if exact and filename_ok else 'FAIL_ROUNDTRIP',
                'error': None if exact and filename_ok else 'byte or filename mismatch',
                'elapsedMs': elapsed,
                'archiveFile': str(archive_path), 'decodedFile': str(decoded_path),
                'probeReportFile': str(probe_report_path), 'probeDirectory': str(probe_dir),
            }
            rows.append(row)
            dump(pair / 'operation.json', row)
            with (RUN / 'rows.jsonl').open('a') as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + '\n')
            print(f'CASE {len(rows)}/12 {case["file"]} N={n} C={c} ratio={float(fraction):.9f} codec={row["selectedCodec"]} transform={row["selectedTransform"]} gate={gate_included} accepted2x={accepted}', flush=True)
        write_rows(rows)
        changes = verify_required(freeze)
        gate_rows = [row for row in rows if row['gateIncluded']]
        control_rows = [row for row in rows if not row['gateIncluded']]
        all_roundtrips = all(row['exactRoundtrip'] and row['filenamePreserved'] for row in rows)
        minimum_gate = len(gate_rows) == 11 and len(control_rows) == 1 and all(row['acceptedPass'] for row in gate_rows) and all_roundtrips and not changes and not infrastructure
        minimum = min(gate_rows, key=lambda row: (Fraction(row['ratioFraction']), row['caseIndex']))
        overall_minimum = min(rows, key=lambda row: (Fraction(row['ratioFraction']), row['caseIndex']))
        if changes or infrastructure:
            status = 'INCONCLUSIVE_INFRASTRUCTURE'
        elif not all_roundtrips or len(gate_rows) != 11 or len(control_rows) != 1:
            status = 'FINITE_RAW2J1_CORRECTNESS_FAIL_UNIVERSAL_NOT_ESTABLISHED'
        else:
            status = 'FINITE_RAW2J1_NONEMPTY_MIN2X_PASS_UNIVERSAL_NOT_ESTABLISHED' if minimum_gate else 'FINITE_RAW2J1_NONEMPTY_MIN2X_FAIL_UNIVERSAL_NOT_ESTABLISHED'
        selected_codec_counts = {}
        selected_transform_counts = {}
        for row in rows:
            selected_codec_counts[row['selectedCodec']] = selected_codec_counts.get(row['selectedCodec'], 0) + 1
            selected_transform_counts[row['selectedTransform']] = selected_transform_counts.get(row['selectedTransform'], 0) + 1
        summary = {
            'schema': 1, 'status': status,
            'scope': 'FINITE_NATIVE_RAW2J1_NONEMPTY_GATE_EMPTY_CONTROL_REPORTED_NOT_CANONICAL_WASM_NOT_UNIVERSAL',
            'criterion': 'Exact bytes/filename on all 12; N >= 2*C on each of 11 non-empty gate cases; empty control reported but excluded only by explicit user selection',
            'userSelection': {'domain': 'same_11', 'mechanism': 'stdlib'},
            'emptyControlExcludedFromGateByExplicitUserSelection': True,
            'caseCount': len(rows), 'expectedCaseCount': 12,
            'gateCaseCount': len(gate_rows), 'expectedGateCaseCount': 11,
            'controlCases': [row['case'] for row in control_rows],
            'accepted2xCases': sum(row['acceptedPass'] for row in gate_rows),
            'accepted2xAllCasesIncludingControl': sum(row['acceptedPass'] for row in rows),
            'failedCases': [row['case'] for row in gate_rows if not row['acceptedPass']],
            'failedCasesIncludingControl': [row['case'] for row in rows if not row['acceptedPass']],
            'minimumGatePass': minimum_gate,
            'minimumCase': minimum['case'], 'minimumCodec': minimum['selectedCodec'],
            'minimumTransform': minimum['selectedTransform'], 'minimumN': minimum['inputBytes'],
            'minimumC': minimum['archiveBytes'], 'minimumRatioFraction': minimum['ratioFraction'],
            'minimumRatioDecimal': minimum['ratioDecimal'],
            'overallMinimumCase': overall_minimum['case'],
            'overallMinimumRatioFraction': overall_minimum['ratioFraction'],
            'overallMinimumRatioDecimal': overall_minimum['ratioDecimal'],
            'maximumRatioDecimal': max(row['ratioDecimal'] for row in rows),
            'exactRoundtripCases': sum(row['exactRoundtrip'] for row in rows),
            'filenamePreservedCases': sum(row['filenamePreserved'] for row in rows),
            'candidateCompressCalls': len(rows),
            'wholeArchiveProbeEncodes': sum(row['probeCount'] for row in rows),
            'probeSelfDecodeCalls': sum(row['probeSelfDecodeCalls'] for row in rows),
            'runnerDecodeCalls': runner_decode_calls,
            'probeOKCount': sum(row['probeOKCount'] for row in rows),
            'probeErrorCount': sum(row['probeErrorCount'] for row in rows),
            'selectedCodecCounts': selected_codec_counts,
            'selectedTransformCounts': selected_transform_counts,
            'selectedProbeIndices': [row['selectedProbeIndex'] for row in rows],
            'requiredFileChangesAfter': changes, 'infrastructureErrors': infrastructure,
            'correctnessErrors': correctness,
            'freezeSha256': sha(FREEZE), 'candidateSha256': sha(ROOT / 'raw2j1.py'),
            'sourceCorpus': str(CORPUS), 'sourceCorpusManifestSha256': sha(CORPUS / 'manifest.json'),
            'filename': 'input.bin', 'paqUsed': False, 'externalCodecUsed': False,
            'stdlibOnly': True, 'externalPerInputStateUsed': False, 'lossyRouteUsed': False,
            'dictionaryStagesUsed': False,
            'canonicalWasmJsMeasurement': False, 'timingClaimAuthorized': False,
            'universalClaimAuthorized': False, 'independentValidation': False,
            'timingDisclosure': 'RAW2-J1 was defined after RAW2-I1, RAW2-H1, RAW2-G1, RAW2-F1, RAW2-E1, RAW2-D1, RAW2-C1, RAW2-B1, RAW2-A1 and earlier probes. This same-corpus run is a regression comparison, not independent validation. The standing same 11-case non-empty gate and stdlib mechanism were retained for this explicitly requested continuation; the empty control remains reported. The no-LZ standing constraint excludes dictionary stages from this grid.',
        }
        dump(RUN / 'summary.json', summary)
        write_rows(rows)
        evidence_hash = save_evidence_hashes()
        dump(RUN / 'final-hashes.json', {
            'rowsSha256': sha(RUN / 'rows.json'), 'rowsCsvSha256': sha(RUN / 'rows.csv'),
            'summarySha256': sha(RUN / 'summary.json'), 'evidenceHashesSha256': evidence_hash,
            'requiredFileChangesAfter': changes,
        })
        print('RAW2J1_SUMMARY ' + json.dumps({key: summary[key] for key in ['status', 'gateCaseCount', 'accepted2xCases', 'failedCases', 'controlCases', 'minimumCase', 'minimumRatioFraction', 'overallMinimumCase', 'overallMinimumRatioFraction', 'exactRoundtripCases', 'filenamePreservedCases', 'probeOKCount', 'probeErrorCount', 'runnerDecodeCalls']}, ensure_ascii=False), flush=True)
        if status == 'INCONCLUSIVE_INFRASTRUCTURE':
            return 2
        return 0 if status == 'FINITE_RAW2J1_NONEMPTY_MIN2X_PASS_UNIVERSAL_NOT_ESTABLISHED' else 1
    except CorrectnessError as error:
        correctness.append(f'{type(error).__name__}: {error}')
        write_rows(rows)
        dump(RUN / 'summary.json', {
            'schema': 1, 'status': 'FINITE_RAW2J1_CORRECTNESS_FAIL_UNIVERSAL_NOT_ESTABLISHED',
            'scope': 'FINITE_NATIVE_RAW2J1_NONEMPTY_GATE_EMPTY_CONTROL_REPORTED_NOT_CANONICAL_WASM_NOT_UNIVERSAL',
            'attemptedCases': len(rows), 'currentCase': current_case,
            'correctnessErrors': correctness, 'infrastructureErrors': infrastructure,
            'requiredFileChangesAfter': verify_required(freeze),
            'universalClaimAuthorized': False, 'canonicalWasmJsMeasurement': False,
        })
        save_evidence_hashes()
        print('RAW2J1_CORRECTNESS_FAIL ' + str(error), flush=True)
        return 1
    except Exception as error:
        infrastructure.append(f'{type(error).__name__}: {error}')
        write_rows(rows)
        dump(RUN / 'summary.json', {
            'schema': 1, 'status': 'INCONCLUSIVE_INFRASTRUCTURE',
            'scope': 'FINITE_NATIVE_RAW2J1_NONEMPTY_GATE_EMPTY_CONTROL_REPORTED_NOT_CANONICAL_WASM_NOT_UNIVERSAL',
            'attemptedCases': len(rows), 'currentCase': current_case,
            'infrastructureErrors': infrastructure, 'correctnessErrors': correctness,
            'requiredFileChangesAfter': verify_required(freeze),
            'universalClaimAuthorized': False, 'canonicalWasmJsMeasurement': False,
        })
        save_evidence_hashes()
        print('RAW2J1_FATAL ' + str(error), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
