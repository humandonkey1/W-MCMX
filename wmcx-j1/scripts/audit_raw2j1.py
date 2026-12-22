#!/usr/bin/env python3
"""Independent from-scratch RAW2-G1 audit; never imports candidate/runner."""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
from pathlib import Path

ROOT = Path('/home/user/w-mcmx-raw2j1')
H1 = Path('/home/user/w-mcmx-raw2h1')
I1 = Path('/home/user/w-mcmx-raw2i1')
G1 = Path('/home/user/w-mcmx-raw2g1')
CORPUS = Path('/home/user/w-mcmx-raw2-best-effort/corpus')
OLD = Path('/home/user/w-mcmx-raw2-best-effort')
F1 = Path('/home/user/w-mcmx-raw2f1')
E1 = Path('/home/user/w-mcmx-raw2e1')
D1 = Path('/home/user/w-mcmx-raw2d1')
C1 = Path('/home/user/w-mcmx-raw2c1')
B1 = Path('/home/user/w-mcmx-raw2b1')
A1 = Path('/home/user/w-mcmx-raw2a1')
CONSTRAINTS = Path('/home/user/RAW2-CAMPAIGN-CONSTRAINTS.md')
RESULTS = ROOT / 'results'
RUN = RESULTS / 'run-1'

CHECKS = 0
FAILURES: list[str] = []


def check(condition: bool, label: str) -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(label)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_archive(archive: bytes):
    assert archive, 'truncated header'
    probe_id = archive[0]
    assert probe_id < 140, 'probe id reserved'
    position = 1
    value = 0
    shift = 0
    start = 1
    while position < len(archive) and position - start < 3:
        byte = archive[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            break
        shift += 7
    else:
        raise AssertionError('bad ULEB128 filename length')
    raw = archive[start:position]
    assert raw == _uleb(value), 'non-canonical ULEB128'
    assert 1 <= value <= 65535, 'bad filename length'
    filename_end = position + value
    assert filename_end <= len(archive), 'truncated filename'
    filename_bytes = archive[position:filename_end]
    assert b'\x00' not in filename_bytes, 'NUL in filename'
    filename = filename_bytes.decode('utf-8')
    return probe_id, filename, archive[filename_end:]


def _uleb(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


# ---------- independent transform decoders ----------

def inv_delta(data: bytes) -> bytes:
    total = 0
    out = bytearray()
    for index, value in enumerate(data):
        total = value if index == 0 else (total + value) & 0xFF
        out.append(total)
    return bytes(out)


def inv_delta16(data: bytes) -> bytes:
    tail = b''
    body = data
    if len(data) % 2:
        tail = data[-1:]
        body = data[:-1]
    acc = 0
    out = bytearray()
    for index in range(0, len(body), 2):
        acc = (acc + int.from_bytes(body[index:index + 2], 'little')) & 0xFFFF
        out += acc.to_bytes(2, 'little')
    return bytes(out) + tail


def inv_delta32(data: bytes) -> bytes:
    tail_length = len(data) % 4
    tail = b''
    body = data
    if tail_length:
        tail = data[-tail_length:]
        body = data[:-tail_length]
    acc = 0
    out = bytearray()
    for index in range(0, len(body), 4):
        acc = (acc + int.from_bytes(body[index:index + 4], 'little')) & 0xFFFFFFFF
        out += acc.to_bytes(4, 'little')
    return bytes(out) + tail


def inv_ddelta(data: bytes) -> bytes:
    if not data:
        return b''
    first = bytearray(len(data))
    first[0] = data[0]
    for index in range(1, len(data)):
        first[index] = (first[index - 1] + data[index]) & 0xFF
    out = bytearray(len(data))
    out[0] = first[0]
    for index in range(1, len(data)):
        out[index] = (out[index - 1] + first[index]) & 0xFF
    return bytes(out)


def inv_rle(data: bytes) -> bytes:
    assert len(data) % 2 == 0, 'odd RLE payload'
    out = bytearray()
    for position in range(0, len(data), 2):
        count = data[position]
        assert count != 0, 'zero RLE count'
        out += bytes((data[position + 1],)) * count
    return bytes(out)


def _uleb_walk(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while position < len(data):
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, position
        shift += 7
    raise AssertionError('bad ULEB128')


def inv_rle2(data: bytes, expected: int) -> bytes:
    out = bytearray()
    position = 0
    while position < len(data):
        assert len(out) < expected, 'rle2 trailing data'
        value = data[position]
        position += 1
        if value == 0:
            run, position = _uleb_walk(data, position)
            assert run >= 1, 'rle2 zero run'
            assert len(out) + run <= expected, 'rle2 overflow'
            out += b'\x00' * run
        else:
            assert len(out) + 1 <= expected, 'rle2 overflow'
            out.append(value)
    assert len(out) == expected, 'rle2 length mismatch'
    return bytes(out)


def inv_mtf(data: bytes) -> bytes:
    table = list(range(256))
    out = bytearray()
    for index in data:
        value = table[index]
        out.append(value)
        if index:
            table.pop(index)
            table.insert(0, value)
    return bytes(out)


def inv_mtf2(data: bytes) -> bytes:
    table = list(range(256))
    out = bytearray()
    for index in data:
        value = table[index]
        out.append(value)
        if index:
            table[index], table[index - 1] = table[index - 1], table[index]
    return bytes(out)


def inv_bitplane(data: bytes, expected: int) -> bytes:
    words = (expected + 7) // 8
    assert len(data) == 8 * words, 'bitplane length mismatch'
    padded = bytearray(words * 8)
    for plane in range(8):
        for word in range(words):
            byte = data[plane * words + word]
            for bit in range(8):
                if byte & (0x80 >> bit):
                    padded[word * 8 + bit] |= 1 << plane
    return bytes(padded[:expected])


def inv_split(data: bytes, expected: int, stride: int) -> bytes:
    lengths = [(expected - index + stride - 1) // stride for index in range(stride)]
    out = bytearray(expected)
    position = 0
    for index, length in enumerate(lengths):
        stream = data[position:position + length]
        assert len(stream) == length, 'split stream truncated'
        position += length
        for item, value in enumerate(stream):
            out[item * stride + index] = value
    assert position == len(data), 'split trailing data'
    return bytes(out)


def inv_bwt(primary: int, last: bytes) -> bytes:
    size = len(last)
    if size == 0:
        assert primary == 0
        return b''
    assert 0 <= primary < size
    counts = [0] * 256
    for value in last:
        counts[value] += 1
    starts = [0] * 256
    total = 0
    for value in range(256):
        starts[value] = total
        total += counts[value]
    pred = [0] * size
    seen = [0] * 256
    for index, value in enumerate(last):
        pred[index] = starts[value] + seen[value]
        seen[value] += 1
    reversed_out = bytearray()
    row = primary
    for _ in range(size):
        reversed_out.append(last[row])
        row = pred[row]
    return bytes(reversed(reversed_out))


class _Dec:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        assert self.get() == 0, 'range prefix'
        self.code = 0
        for _ in range(4):
            self.code = ((self.code << 8) | self.get()) & 0xFFFFFFFF
        self.range = 0xFFFFFFFF

    def get(self) -> int:
        assert self.pos < len(self.data), 'truncated range stream'
        value = self.data[self.pos]
        self.pos += 1
        return value

    def symbol(self, cums, freqs, total) -> int:
        r = self.range // total
        count = self.code // r
        assert count < total, 'corrupt range stream'
        low, high = 0, 255
        while low < high:
            mid = (low + high + 1) // 2
            if cums[mid] <= count:
                low = mid
            else:
                high = mid - 1
        self.code -= r * cums[low]
        self.range = r * freqs[low]
        while self.range < (1 << 24):
            self.range = (self.range << 8) & 0xFFFFFFFF
            self.code = ((self.code << 8) | self.get()) & 0xFFFFFFFF
        return low

    def done(self) -> None:
        assert self.pos == len(self.data), 'trailing range data'


def _model_get(state: dict, context: int):
    entry = state.get(context)
    if entry is None:
        entry = [[1] * 256, list(range(257)), 256]
        state[context] = entry
    return entry


def _model_update(state: dict, context: int, symbol: int) -> None:
    freqs, row, total = _model_get(state, context)
    freqs[symbol] += 1
    total += 1
    for following in range(symbol + 1, 257):
        row[following] += 1
    if total >= 8192:
        running = 0
        for item in range(256):
            freqs[item] = (freqs[item] + 1) >> 1
            row[item] = running
            running += freqs[item]
        row[256] = running
        state[context][2] = running
    else:
        state[context][2] = total


def inv_range(order: int, data: bytes) -> bytes:
    value, position = _uleb_walk(data, 0)
    if value == 0:
        assert position == len(data), 'trailing range data'
        return b''
    assert value <= 64 * 1024 * 1024, 'range output exceeds limit'
    decoder = _Dec(data[position:])
    state: dict = {}
    out = bytearray()
    previous = 0
    previous2 = 0
    for _ in range(value):
        if order == 0:
            context = 0
        elif order == 1:
            context = previous
        else:
            context = (previous2 << 8) | previous
        freqs, row, total = _model_get(state, context)
        symbol = decoder.symbol(row, freqs, total)
        out.append(symbol)
        previous2 = previous
        previous = symbol
        _model_update(state, context, symbol)
    decoder.done()
    return bytes(out)


def transform_decode(transform_id: int, transformed: bytes) -> bytes:
    if transform_id == 0:
        return transformed
    if transform_id == 1:
        return inv_delta(transformed)
    if transform_id == 2:
        return inv_rle(transformed)
    if transform_id == 3:
        return inv_delta(inv_rle(transformed))
    if transform_id in (4, 5):
        assert len(transformed) >= 4, 'truncated BWT primary'
        primary = int.from_bytes(transformed[:4], 'little')
        moved = inv_rle(transformed[4:]) if transform_id == 5 else transformed[4:]
        return inv_bwt(primary, inv_mtf(moved))
    if transform_id == 6:
        return inv_delta16(transformed)
    if transform_id == 7:
        return inv_delta16(inv_rle(transformed))
    if transform_id == 8:
        return inv_delta32(transformed)
    if transform_id == 9:
        return inv_ddelta(transformed)
    if transform_id == 10:
        return inv_range(0, transformed)
    if transform_id == 11:
        return inv_range(1, transformed)
    if transform_id == 12:
        return inv_mtf(transformed)
    if transform_id == 13:
        assert len(transformed) >= 4, 'truncated BWT primary'
        primary = int.from_bytes(transformed[:4], 'little')
        expected, position = _uleb_walk(transformed, 4)
        moved = inv_mtf(inv_rle2(transformed[position:], expected))
        return inv_bwt(primary, moved)
    if transform_id == 14:
        assert len(transformed) >= 4, 'truncated BWT primary'
        primary = int.from_bytes(transformed[:4], 'little')
        return inv_bwt(primary, inv_mtf(inv_range(1, transformed[4:])))
    if transform_id == 15:
        return inv_delta16(inv_range(1, transformed))
    if transform_id == 16:
        return inv_range(2, transformed)
    if transform_id == 17:
        return inv_mtf2(transformed)
    if transform_id == 18:
        expected, position = _uleb_walk(transformed, 0)
        return inv_mtf(inv_rle2(transformed[position:], expected))
    if transform_id == 19:
        assert len(transformed) >= 4, 'truncated BWT primary'
        primary = int.from_bytes(transformed[:4], 'little')
        expected, position = _uleb_walk(transformed, 4)
        return inv_bwt(primary, inv_mtf2(inv_rle2(transformed[position:], expected)))
    if transform_id == 20:
        expected, position = _uleb_walk(transformed, 0)
        return inv_rle2(transformed[position:], expected)
    if transform_id == 21:
        expected, position = _uleb_walk(transformed, 0)
        return inv_delta16(inv_rle2(transformed[position:], expected))
    if transform_id == 22:
        expected, position = _uleb_walk(transformed, 0)
        return inv_bitplane(transformed[position:], expected)
    if transform_id == 23:
        expected, position = _uleb_walk(transformed, 0)
        return inv_split(transformed[position:], expected, 2)
    if transform_id == 24:
        expected, position = _uleb_walk(transformed, 0)
        return inv_split(transformed[position:], expected, 4)
    if transform_id == 25:
        expected, position = _uleb_walk(transformed, 0)
        return inv_mtf2(inv_rle2(transformed[position:], expected))
    if transform_id == 26:
        expected, position = _uleb_walk(transformed, 0)
        return inv_delta16(inv_bitplane(transformed[position:], expected))
    if transform_id == 27:
        expected, position = _uleb_walk(transformed, 0)
        body = transformed[position:]
        assert len(body) == expected, 'split length mismatch'
        first = (expected + 1) // 2
        out = bytearray(expected)
        out[0::2] = inv_delta(body[:first])
        out[1::2] = inv_delta(body[first:])
        return bytes(out)
    if transform_id == 28:
        expected, position = _uleb_walk(transformed, 0)
        words = (expected + 7) // 8
        return inv_bitplane(inv_rle2(transformed[position:], 8 * words), expected)
    if transform_id == 29:
        assert len(transformed) >= 256, 'freqmap truncated table'
        table = transformed[:256]
        assert sorted(table) == list(range(256)), 'freqmap table not a permutation'
        return bytes(table[value] for value in transformed[256:])
    if transform_id == 30:
        assert len(transformed) >= 256, 'freqmap truncated table'
        table = transformed[:256]
        assert sorted(table) == list(range(256)), 'freqmap table not a permutation'
        expected, position = _uleb_walk(transformed, 256)
        return bytes(table[value] for value in inv_rle2(transformed[position:], expected))
    if transform_id == 31:
        expected, position = _uleb_walk(transformed, 0)
        return inv_split(transformed[position:], expected, 8)
    if transform_id == 32:
        expected, position = _uleb_walk(transformed, 0)
        body = transformed[position:]
        assert len(body) == expected, 'split length mismatch'
        first = (expected + 1) // 2
        out = bytearray(expected)
        out[0::2] = inv_ddelta(body[:first])
        out[1::2] = inv_ddelta(body[first:])
        return bytes(out)
    if transform_id == 33:
        expected, position = _uleb_walk(transformed, 0)
        body = transformed[position:]
        assert len(body) == expected, 'split length mismatch'
        return inv_delta16(inv_split(body, expected, 2))
    if transform_id == 34:
        expected, position = _uleb_walk(transformed, 0)
        words = (expected + 7) // 8
        planes = inv_delta(transformed[position:])
        assert len(planes) == 8 * words, 'bitplane+delta length mismatch'
        return inv_bitplane(planes, expected)
    raise AssertionError('bad transform id')


def payload_decode(group_id: int, payload: bytes):
    if group_id == 0:
        return payload
    if group_id == 1:
        import zlib
        decoder = zlib.decompressobj()
        out = decoder.decompress(payload) + decoder.flush()
        assert decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail, 'zlib stream'
        return out
    if group_id == 2:
        import bz2
        decoder = bz2.BZ2Decompressor()
        out = decoder.decompress(payload)
        assert decoder.eof and not decoder.unused_data, 'bz2 stream'
        return out
    if group_id == 3:
        import lzma
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
        out = decoder.decompress(payload)
        assert decoder.eof and not decoder.unused_data, 'xz stream'
        return out
    raise AssertionError('bad group id')


GROUP_OF_CODEC = (0, 1, 1, 1, 2, 3, 3)
TRANSFORM_ORDER = ['identity', 'delta', 'rle', 'delta+rle', 'bwt+mtf', 'bwt+mtf+rle', 'delta16', 'delta16+rle', 'delta32', 'ddelta', 'range0', 'range1', 'mtf', 'bwt+mtf+rle2', 'bwt+mtf+range1', 'delta16+range1', 'range2', 'mtf2', 'mtf+rle2', 'bwt+mtf2+rle2', 'rle2', 'delta16+rle2', 'bitplane', 'split2', 'split4', 'mtf2+rle2', 'delta16+bitplane', 'split2+delta', 'bitplane+rle2', 'freqmap', 'freqmap+rle2', 'split8', 'split2+ddelta', 'delta16+split2', 'bitplane+delta']




def main() -> int:
    freeze = json.loads((RESULTS / 'plan-freeze.json').read_text())
    manifest = json.loads((CORPUS / 'manifest.json').read_text())
    summary = json.loads((RUN / 'summary.json').read_text())
    rows = json.loads((RUN / 'rows.json').read_text())

    check(freeze['cycle'] == 'RAW2-J1' and freeze['status'] == 'FROZEN_BEFORE_RAW2J1_REGRESSION_RUN', 'freeze identity')
    grid = freeze['grid']
    check(grid['transforms'] == 35 and grid['codecs'] == 7 and grid['probesPerCase'] == 245 and grid['totalProbes'] == 2940, 'freeze grid counts')
    check(grid['headerProbeIds'].startswith('0..139'), 'freeze header probe ids')
    check(grid['newTransformIds'] == [29, 30, 31, 32, 33, 34], 'freeze new transform ids')
    check(grid['newTransformNames'] == ['freqmap', 'freqmap+rle2', 'split8', 'split2+ddelta', 'delta16+split2', 'bitplane+delta'], 'freeze new transform names')
    check(grid['first29TransformsByteIdenticalTo'] == 'RAW2-I1', 'freeze I1 identity expectation')
    check(freeze['requiredFileCount'] == 226 and len(freeze['requiredFiles']) == 226, 'freeze required file count')
    check(freeze['candidateSha256'] == sha_file(ROOT / 'raw2j1.py'), 'freeze candidate pin')

    test_log = (ROOT / 'prefreeze-tests.log').read_text().splitlines()
    passes = [line for line in test_log if 'RAW2J1_PRE_FREEZE_TESTS_PASS' in line]
    check(len(passes) == 2 and all('operations=3054' in line for line in passes), 'two pre-freeze passes 3054')

    check(summary['status'] == 'FINITE_RAW2J1_NONEMPTY_MIN2X_FAIL_UNIVERSAL_NOT_ESTABLISHED', 'summary status')
    check(summary['caseCount'] == 12 and summary['gateCaseCount'] == 11, 'summary case counts')
    check(summary['accepted2xCases'] == 9, 'summary accepted 9')
    check(set(summary['failedCases']) == {'tiny-text.txt', 'random.raw'}, 'summary failed cases')
    check(summary['controlCases'] == ['empty.bin'], 'summary control')
    check(summary['exactRoundtripCases'] == 12 and summary['filenamePreservedCases'] == 12, 'summary roundtrips')
    check(summary['probeOKCount'] == 2940 and summary['probeErrorCount'] == 0, 'summary probe status')
    check(summary['candidateCompressCalls'] == 12 and summary['wholeArchiveProbeEncodes'] == 2940, 'summary calls')
    check(summary['probeSelfDecodeCalls'] == 2940 and summary['runnerDecodeCalls'] == 2940, 'summary decodes')
    check(summary['minimumCase'] == 'tiny-text.txt' and summary['minimumRatioFraction'] == '28/39', 'summary gate minimum')
    check(summary['overallMinimumCase'] == 'empty.bin' and summary['overallMinimumRatioFraction'] == '0', 'summary overall minimum')
    check(summary['minimumGatePass'] is False, 'summary gate fail')
    check(summary['requiredFileChangesAfter'] == [] and summary['infrastructureErrors'] == [] and summary['correctnessErrors'] == [], 'summary clean')
    check(summary['filename'] == 'input.bin', 'summary filename')
    check(summary['universalClaimAuthorized'] is False and summary['canonicalWasmJsMeasurement'] is False, 'summary claims off')
    check(summary['stdlibOnly'] is True and summary['paqUsed'] is False, 'summary stdlib only')
    check(summary['dictionaryStagesUsed'] is False, 'summary no dictionary stages')
    check(len(rows) == 12, 'rows count')
    image_row = next(row for row in rows if row['case'] == 'image.bmp')
    check(image_row['archiveBytes'] == 1415 and image_row['selectedTransform'] == 'bitplane' and image_row['selectedCodec'] == 'xz-6', 'image bitplane result')
    mixed_row = next(row for row in rows if row['case'] == 'mixed.raw')
    check(mixed_row['archiveBytes'] == 6115 and mixed_row['selectedTransform'] == 'split2+delta' and mixed_row['selectedCodec'] == 'xz-6', 'mixed split2+delta result')

    raw_decodes = 0
    compressed_decodes = 0
    selected_codec_counts = {}
    selected_transform_counts = {}
    for case_index, case in enumerate(manifest['cases']):
        data = (CORPUS / case['file']).read_bytes()
        check(len(data) == case['bytes'] and sha(data) == case['sha256'], f'corpus identity {case["file"]}')
        row = rows[case_index]
        check(row['case'] == case['file'], f'row case order {case_index}')
        import re as _re
        pair = RUN / 'cases' / f'{case_index:02d}-{_re.sub(r"[^A-Za-z0-9_.-]+", "_", case["file"])}'
        report = json.loads((pair / 'probe-report.json').read_text())
        operation = json.loads((pair / 'operation.json').read_text())
        check(report['format'] == 'R2J1' and report['encoder'] == 'RAW2-J1', f'probe report identity {case["file"]}')
        check(report['probeCount'] == 245 and len(report['probeRows']) == 245, f'probe report shape {case["file"]}')
        check([item['probeIndex'] for item in report['probeRows']] == list(range(245)), f'probe indices {case["file"]}')
        check(operation['archiveSha256'] == row['archiveSha256'], f'operation row match {case["file"]}')
        ok_count = 0
        best_size = None
        best_index = None
        for item in report['probeRows']:
            probe_index = item['probeIndex']
            transform_id, codec_id = divmod(probe_index, 7)
            group_id = GROUP_OF_CODEC[codec_id]
            label = f'{case["file"]}/{probe_index:03d}'
            check(item['transformId'] == transform_id and item['codecId'] == codec_id, f'grid mapping {label}')
            check(item['codecGroupId'] == group_id and item['headerProbeId'] == transform_id * 4 + group_id, f'header id {label}')
            archive_path = pair / 'probes' / f'{probe_index:03d}.r2j1'
            decoded_path = pair / 'probes' / f'{probe_index:03d}.decoded'
            check(archive_path.is_file(), f'probe archive exists {label}')
            if not archive_path.is_file():
                continue
            archive = archive_path.read_bytes()
            check(item['archiveBytes'] == len(archive) and item['archiveSha256'] == sha(archive), f'probe identity {label}')
            probe_id, filename, payload = parse_archive(archive)
            check(probe_id == item['headerProbeId'], f'parse header {label}')
            check(filename == 'input.bin', f'parse filename {label}')
            if group_id == 0:
                raw_decodes += 1
            else:
                compressed_decodes += 1
            try:
                transformed = payload_decode(group_id, payload)
                original = transform_decode(transform_id, transformed)
            except Exception as error:
                check(item['status'] != 'OK', f'decode failed on OK {label}: {error}')
                continue
            check(original == data, f'independent decode equals corpus {label}')
            check(decoded_path.is_file() and decoded_path.read_bytes() == data, f'decoded file equals corpus {label}')
            check(item['status'] == 'OK' and item['exactRoundtrip'] is True, f'probe status OK {label}')
            ok_count += 1
            if best_size is None or len(archive) < best_size:
                best_size = len(archive)
                best_index = probe_index
        check(ok_count == 245, f'all probes OK {case["file"]}')
        check(report['selectedProbeIndex'] == best_index, f'selection rule {case["file"]}')
        check(report['probeRows'][best_index]['selected'] is True, f'selected flag {case["file"]}')
        check(row['selectedProbeIndex'] == best_index, f'row selection {case["file"]}')
        check(row['archiveBytes'] == best_size == operation['archiveBytes'], f'row size {case["file"]}')
        check((pair / 'archive.r2j1').read_bytes() == (pair / 'probes' / f'{best_index:03d}.r2j1').read_bytes(), f'selected archive bytes {case["file"]}')
        check((pair / 'decoded.bin').read_bytes() == data, f'selected decoded {case["file"]}')
        selected_codec_counts[row['selectedCodec']] = selected_codec_counts.get(row['selectedCodec'], 0) + 1
        selected_transform_counts[row['selectedTransform']] = selected_transform_counts.get(row['selectedTransform'], 0) + 1
        n, c = len(data), best_size
        gate = n > 0
        accepted = n >= 2 * c and gate
        check(row['gateIncluded'] == gate and row['acceptedPass'] == (accepted and gate), f'row acceptance {case["file"]}')
        check(Fraction(row['ratioFraction']) == Fraction(n, c), f'row ratio {case["file"]}')

    check(raw_decodes == 420, f'raw decodes {raw_decodes}')
    check(compressed_decodes == 2520, f'compressed decodes {compressed_decodes}')
    check(summary['selectedCodecCounts'] == selected_codec_counts, 'summary selected codec counts')
    check(summary['selectedTransformCounts'] == selected_transform_counts, 'summary selected transform counts')

    case_files = [path for path in (RUN / 'cases').glob('**/*') if path.is_file()]
    check(len(case_files) == 5928, f'case evidence files {len(case_files)}')
    run_files = sorted(path.name for path in RUN.iterdir() if path.is_file())
    check(run_files == ['evidence-hashes.json', 'final-hashes.json', 'rows.csv', 'rows.json', 'rows.jsonl', 'started.json', 'summary.json'], f'run files {run_files}')

    evidence_hashes = json.loads((RUN / 'evidence-hashes.json').read_text())
    check(len(evidence_hashes) == 5928, f'evidence hash entries {len(evidence_hashes)}')
    mismatches = [name for name, digest in evidence_hashes.items() if sha_file(RUN / name) != digest]
    check(not mismatches, f'evidence hash mismatches {mismatches[:3]}')

    final_hashes = json.loads((RUN / 'final-hashes.json').read_text())
    check(final_hashes['rowsSha256'] == sha_file(RUN / 'rows.json'), 'final rows hash')
    check(final_hashes['rowsCsvSha256'] == sha_file(RUN / 'rows.csv'), 'final csv hash')
    check(final_hashes['summarySha256'] == sha_file(RUN / 'summary.json'), 'final summary hash')
    check(final_hashes['evidenceHashesSha256'] == sha_file(RUN / 'evidence-hashes.json'), 'final evidence hash')
    check(final_hashes['requiredFileChangesAfter'] == [], 'final no required changes')

    changed = [name for name, digest in freeze['requiredFiles'].items() if not Path(name).is_file() or sha_file(Path(name)) != digest]
    check(not changed, f'frozen required files unchanged {changed[:3]}')
    check(len(freeze['requiredFiles']) == 226, f'required file count {len(freeze["requiredFiles"])}')

    for root, expected_count, key in ((I1, 4920, 'i1'), (H1, 3912, 'h1'), (G1, 2904, 'g1'), (F1, 2232, 'f1'), (E1, 1392, 'e1'), (D1, 1056, 'd1'), (C1, 720, 'c1')):
        sidecar = json.loads((root / 'results' / 'run-1' / 'evidence-hashes.json').read_text())
        bad = [name for name, digest in sidecar.items() if sha_file(root / 'results' / 'run-1' / name) != digest]
        check(not bad and len(sidecar) == expected_count, f'{key} evidence unchanged {len(sidecar)}')

    for name, digest in freeze['requiredFiles'].items():
        path = Path(name)
        check(path.is_file() and sha_file(path) == digest, f'pinned file unchanged {name}')

    source = (ROOT / 'raw2j1.py').read_text()
    banned = ['tiny-text', 'audio-pcm', 'random.raw', 'mixed.raw', 'text-en', 'text-ru', 'source.cpp', 'table.csv', 'records.json', 'image.bmp', 'structured.bin', 'empty.bin']
    for name in banned:
        check(name not in source, f'candidate free of case name {name}')
    for module in ['import bz2', 'import hashlib', 'import lzma', 'import zlib']:
        check(module in source, f'candidate stdlib import {module}')
    check('import os' not in source and 'import subprocess' not in source and 'import requests' not in source, 'candidate no external modules')
    check('lz77' not in source.lower(), 'candidate free of lz77')

    result = {
        'status': 'INDEPENDENT_RAW2J1_AUDIT_PASS' if not FAILURES else 'INDEPENDENT_RAW2J1_AUDIT_FAIL',
        'checks': CHECKS,
        'failures': FAILURES,
        'archiveDecodes': 2940,
        'compressedPayloadDecodes': compressed_decodes,
        'rawPayloadDecodes': raw_decodes,
        'caseEvidenceFiles': len(case_files),
        'i1ProtectedEvidenceFiles': 4920,
        'h1ProtectedEvidenceFiles': 3912,
        'g1ProtectedEvidenceFiles': 2904,
        'f1ProtectedEvidenceFiles': 2232,
        'e1ProtectedEvidenceFiles': 1392,
        'd1ProtectedEvidenceFiles': 1056,
        'c1ProtectedEvidenceFiles': 720,
        'frozenRequiredFiles': len(freeze['requiredFiles']),
        'compressionInvocations': 0,
        'parser': 'independent R2J1 parser; independent delta/ddelta/delta16/delta32/rle/rle2/mtf/mtf2/BWT(pred-walk-reversed)/bitplane/split/split2+delta/freqmap/freqmap+rle2/split8/split2+ddelta/delta16+split2/bitplane+delta/range0/range1/range2 and composed pipeline decoders',
        'scope': 'INDEPENDENT_RAW2J1_REIMPLEMENTATION_ON_IMMUTABLE_EVIDENCE_NOT_CANONICAL_WASM_NOT_UNIVERSAL',
        'universalClaimAuthorized': False,
    }
    path = RESULTS / 'independent-audit.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'checks': CHECKS, 'failures': FAILURES[:10],
                      'compressedPayloadDecodes': compressed_decodes, 'rawPayloadDecodes': raw_decodes,
                      'auditSha256': sha_file(path)}, ensure_ascii=False))
    return 0 if not FAILURES else 1


if __name__ == '__main__':
    raise SystemExit(main())
