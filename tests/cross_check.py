#!/usr/bin/env python3
"""Cross-check the C++/WASM port against the Python RAW2-J1 reference.

For every corpus case:
  1. Python compress_bytes == native r2j1cli archive  (byte-identical)
  2. cross-decode in both directions equals the input
  3. all 245 per-probe archive sizes match the frozen J1 evidence
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, '/home/user/w-mcmx-raw2j1')
import raw2j1  # noqa: E402

ROOT = Path('/home/user/w-mcmx-j1-wasm')
CORPUS = Path('/home/user/w-mcmx-raw2-best-effort/corpus')
EVIDENCE = Path('/home/user/w-mcmx-raw2j1/results/run-1/cases')
CLI = ROOT / 'build/native/r2j1cli'
TMP = ROOT / 'build/cross-tmp'

CASES = [
    ('00-empty.bin', 'empty.bin'), ('01-tiny-text.txt', 'tiny-text.txt'),
    ('02-text-en.txt', 'text-en.txt'), ('03-text-ru.txt', 'text-ru.txt'),
    ('04-source.cpp', 'source.cpp'), ('05-table.csv', 'table.csv'),
    ('06-records.json', 'records.json'), ('07-audio-pcm.raw', 'audio-pcm.raw'),
    ('08-image.bmp', 'image.bmp'), ('09-structured.bin', 'structured.bin'),
    ('10-random.raw', 'random.raw'), ('11-mixed.raw', 'mixed.raw'),
]


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    failures = 0
    total_probes = 0
    for case_dir, case_name in CASES:
        data = (CORPUS / case_name).read_bytes()
        py_archive = raw2j1.compress_bytes(data, 'input.bin')

        inp = TMP / 'in.bin'
        arc = TMP / 'out.r2j1'
        rep = TMP / 'report.json'
        dec = TMP / 'dec.bin'
        name_out = TMP / 'name.txt'
        inp.write_bytes(data)
        subprocess.run([str(CLI), 'c', str(inp), str(arc), 'input.bin',
                        '--report', str(rep)], check=True)
        cc_archive = arc.read_bytes()
        ok = True
        if cc_archive != py_archive:
            ok = False
            failures += 1
            print(f'FAIL {case_name}: archive mismatch py={len(py_archive)} cc={len(cc_archive)}')
        # cross-decode: python decodes native archive
        if ok:
            out, fname = raw2j1.decompress_bytes(cc_archive)
            if out != data or fname != 'input.bin':
                ok = False
                failures += 1
                print(f'FAIL {case_name}: python cannot decode native archive')
        # cross-decode: native decodes python archive
        if ok:
            arc.write_bytes(py_archive)
            subprocess.run([str(CLI), 'd', str(arc), str(dec),
                            '--name-out', str(name_out)], check=True)
            if dec.read_bytes() != data or name_out.read_text() != 'input.bin':
                ok = False
                failures += 1
                print(f'FAIL {case_name}: native cannot decode python archive')
        # per-probe sizes vs frozen evidence
        if ok:
            report = json.loads(rep.read_text())
            evidence = json.loads((EVIDENCE / case_dir / 'probe-report.json').read_text())
            ev_rows = {row['probeIndex']: row for row in evidence['probeRows']}
            for row in report['probeRows']:
                total_probes += 1
                ev = ev_rows[row['probeIndex']]
                if row['status'] == 0:
                    if ev['status'] != 'OK' or ev['archiveBytes'] != row['archiveBytes']:
                        failures += 1
                        ok = False
                        print(f"FAIL {case_name} probe {row['probeIndex']}: "
                              f"size {row['archiveBytes']} vs evidence {ev['archiveBytes']}")
                        break
                elif ev['status'] == 'OK':
                    failures += 1
                    ok = False
                    print(f"FAIL {case_name} probe {row['probeIndex']}: native error but evidence OK")
                    break
            if ok and report['selectedProbeIndex'] != evidence['selectedProbeIndex']:
                failures += 1
                ok = False
                print(f"FAIL {case_name}: selection {report['selectedProbeIndex']} "
                      f"vs {evidence['selectedProbeIndex']}")
        status = 'OK' if ok else 'FAIL'
        size = len(py_archive)
        print(f'{status} {case_name}: C={size} selected={json.loads(rep.read_text())["selectedProbeIndex"]}')
    print(f'CROSS_CHECK {"PASS" if failures == 0 else "FAIL"} cases=12 probes={total_probes} failures={failures}')
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
