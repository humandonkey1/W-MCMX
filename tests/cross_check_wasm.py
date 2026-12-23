#!/usr/bin/env python3
"""WASM cross-check: archives from dist/mcmx.wasm must be byte-identical to
the Python RAW2-J1 reference on all 12 corpus cases, with cross-decode both
ways. Per-probe sizes are validated at the native level (tests/cross_check.py)
against the frozen J1 evidence."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, '/home/user/w-mcmx-raw2j1')
import raw2j1  # noqa: E402

ROOT = Path('/home/user/w-mcmx-j1-wasm')
CORPUS = Path('/home/user/w-mcmx-raw2-best-effort/corpus')
DRIVER = ROOT / 'tests/wasm_driver.js'
TMP = ROOT / 'build/wasm-tmp'

CASES = ['empty.bin', 'tiny-text.txt', 'text-en.txt', 'text-ru.txt', 'source.cpp',
         'table.csv', 'records.json', 'audio-pcm.raw', 'image.bmp',
         'structured.bin', 'random.raw', 'mixed.raw']


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    failures = 0
    for case in CASES:
        data = (CORPUS / case).read_bytes()
        py_archive = raw2j1.compress_bytes(data, 'input.bin')
        inp, arc, dec, name_out = TMP / 'in.bin', TMP / 'out.r2j1', TMP / 'dec.bin', TMP / 'name.txt'
        inp.write_bytes(data)
        subprocess.run(['node', str(DRIVER), 'c', str(inp), str(arc), 'input.bin'], check=True)
        wasm_archive = arc.read_bytes()
        ok = True
        if wasm_archive != py_archive:
            ok = False
            failures += 1
            print(f'FAIL {case}: wasm {len(wasm_archive)} != python {len(py_archive)}')
        if ok:
            out, fname = raw2j1.decompress_bytes(wasm_archive)
            if out != data or fname != 'input.bin':
                ok = False
                failures += 1
                print(f'FAIL {case}: python cannot decode wasm archive')
        if ok:
            arc.write_bytes(py_archive)
            subprocess.run(['node', str(DRIVER), 'd', str(arc), str(dec), '--name-out', str(name_out)], check=True)
            if dec.read_bytes() != data or name_out.read_text() != 'input.bin':
                ok = False
                failures += 1
                print(f'FAIL {case}: wasm cannot decode python archive')
        print(f"{'OK' if ok else 'FAIL'} {case}: C={len(py_archive)}")
    print(f'WASM_CROSS_CHECK {"PASS" if failures == 0 else "FAIL"} cases=12 failures={failures}')
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
