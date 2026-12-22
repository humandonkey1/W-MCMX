# WMCX (W-MCMX) — J1 release

**Naming:** the project is **WMCX** (workspace prefix `w-mcmx-*`); the name
«MCMX-WASM» is not used. Version **v0.9.0-j1** (pre-release).

**What it is:** a stdlib-only lossless native reference candidate
(`raw2j1.py`, Python 3) with a 35-transform × 7-codec probe grid
(2,940 probes on a frozen 12-case corpus), plus its once-only regression
evidence and independent-audit attestation.

**Measured status (finite same-corpus native regression evidence only):**

- 12/12 cases: exact bytes + filename `input.bin` round-trip.
- Minimum-2× gate: **9/11 PASS** — `tiny-text.txt` (28/39) and `random.raw`
  fail; the 9/11 ceiling is structural. Universal min-2× is **NOT
  established** (contract exit code 1). `empty.bin` is a reported control.
- Results are **byte-identical to I1** on all 2,436 common probes; the six
  new J1 stages (freqmap/freqmap+rle2/split8/split2+ddelta/delta16+split2/
  bitplane+delta) won nothing (measured negative).
- Best mechanisms to date: `bwt+mtf+rle2` (text/table/records), `delta16`
  (16-bit PCM), `bitplane` (images), `split2+delta` (interleaved PCM).
- Independent audit: `INDEPENDENT_RAW2J1_AUDIT_PASS` (26,935 checks, 2,940
  decodes). Final integrity: `FINAL_RAW2J1_INTEGRITY_PASS` (72 checks).

**Contents**

- `raw2j1.py` — candidate (stdlib only: bz2/hashlib/lzma/zlib; no PAQ, no
  external codecs, no LZ-family stages, no lossy routes).
- `test_raw2j1.py` — synthetic pre-freeze tests (`python3 test_raw2j1.py`).
- `scripts/` — once-only freeze/runner/audit/compare/report/integrity chain.
- `docs/` — pre-registered plan, corrections, full result report, all-versions
  comparison (WMCX), campaign constraints.
- `results/` (release zip only) — summary, rows, audit, comparison,
  integrity JSONs.

**Quick start**

```
python3 test_raw2j1.py            # synthetic tests, ~4.5 min
python3 -c "import raw2j1 as r; a,rep,p = r.compress_with_evidence(b'hello hello','input.bin'); print(r.decompress_bytes(a))"
```

**Claim boundary:** finite same-corpus native regression evidence only. No
universal, independent-validation, canonical-WASM/JS, or timing claim. All
prior evidence (RAW2, A1..I1) is frozen read-only.

**Recommendation:** publish as **Pre-Release** (see release notes): the gate
outcome is a FAIL by contract, J1 adds zero wins over I1, and the artifact is
a Python reference, not a production WASM/JS build.
