#!/usr/bin/env python3
"""Synthetic pre-freeze functional/parser tests for RAW2-J1; no corpus reads."""
from __future__ import annotations

import hashlib
import random
import raw2j1 as r


def expect_error(archive: bytes, label: str) -> None:
    try:
        r.decompress_bytes(archive)
    except Exception:
        return
    raise AssertionError('expected decoder rejection: ' + label)


def main() -> int:
    rng = random.Random(12345)
    inputs = [
        b'', b'\0', b'A', b'A' * 255, b'A' * 256, b'A' * 1000,
        bytes(range(256)), bytes(range(256)) * 8,
        rng.randbytes(1024), ('Raw λ текст测试\n' * 20).encode('utf-8'),
        b'AB' * 500 + b'\0' * 500 + rng.randbytes(137),
    ]
    filenames = ['input.bin', 'a' * 7, 'a' * 8, 'text-λ-测试.txt']
    operations = 0
    for data in inputs:
        for filename in filenames:
            archive, report, probe_archives = r.compress_with_evidence(data, filename)
            decoded, decoded_filename = r.decompress_bytes(archive)
            assert decoded == data and decoded_filename == filename
            assert report['format'] == 'R2J1' and report['encoder'] == 'RAW2-J1'
            assert report['probeCount'] == 245 and len(report['probeRows']) == 245
            assert len(probe_archives) == 245
            assert [row['probeIndex'] for row in report['probeRows']] == list(range(245))
            assert [(row['transformId'], row['codecId']) for row in report['probeRows']] == [(t, c) for t in range(35) for c in range(7)]
            for row in report['probeRows']:
                assert row['codecGroupId'] == r.CODEC_GROUP_IDS[row['codecId']]
                assert row['headerProbeId'] == row['transformId'] * 4 + row['codecGroupId']
            assert sum(row['selected'] for row in report['probeRows']) == 1
            for row, probe_archive in zip(report['probeRows'], probe_archives):
                if probe_archive is not None:
                    assert row['archiveBytes'] == len(probe_archive)
                    assert row['archiveSha256'] == hashlib.sha256(probe_archive).hexdigest()
                if row['status'] == 'OK':
                    assert probe_archive is not None and row['exactRoundtrip'] is True
                    probe_decoded, probe_filename = r.decompress_bytes(probe_archive)
                    assert probe_decoded == data and probe_filename == filename
            valid = [row for row in report['probeRows'] if row['status'] == 'OK' and row['exactRoundtrip']]
            assert valid
            minimum = min(row['archiveBytes'] for row in valid)
            selected = report['probeRows'][report['selectedProbeIndex']]
            assert selected['archiveBytes'] == minimum == len(archive)
            first_minimum = next(row for row in valid if row['archiveBytes'] == minimum)
            assert selected['probeIndex'] == first_minimum['probeIndex']
            assert report['selectedHeaderProbeId'] == selected['headerProbeId']
            assert report['selectedCodecGroupId'] == selected['codecGroupId']
            assert probe_archives[report['selectedProbeIndex']] == archive
            assert hashlib.sha256(archive).hexdigest() == report['archiveSha256']
            archive2, report2 = r.compress_with_report(data, filename)
            assert archive2 == archive
            assert [row['archiveBytes'] for row in report2['probeRows']] == [row['archiveBytes'] for row in report['probeRows']]
            assert r.compress_bytes(data, filename) == archive
            operations += 1
    # Every transform/detailed-codec combination is directly reversible.
    for data in inputs:
        for transform_id in range(35):
            transformed = r.transform_encode(data, transform_id)
            for codec_id in range(7):
                header_probe_id = transform_id * 4 + r.CODEC_GROUP_IDS[codec_id]
                payload = r.payload_encode(codec_id, transformed)
                archive = r.build_archive(header_probe_id, transformed, payload, b'input.bin')
                decoded, filename = r.decompress_bytes(archive)
                assert decoded == data and filename == 'input.bin'
                operations += 1
    # R2J1 header boundaries: uniform ID + canonical ULEB length.
    valid = r.build_archive(r.CODEC_RAW, b'abc', b'abc', b'input.bin')
    assert valid[:2] == b'\x00\x09' and len(valid) == 2 + 9 + 3
    assert r.decompress_bytes(valid) == (b'abc', 'input.bin')
    empty = r.build_archive(0, b'', b'', b'input.bin')
    assert len(empty) == 11 and r.decompress_bytes(empty) == (b'', 'input.bin')
    seven = r.build_archive(0, b'x', b'x', b'a' * 7)
    eight = r.build_archive(0, b'x', b'x', b'a' * 8)
    assert seven[:2] == b'\x00\x07' and len(seven) == 10
    assert eight[:2] == b'\x00\x08' and len(eight) == 11
    assert r.decompress_bytes(seven) == (b'x', 'a' * 7)
    assert r.decompress_bytes(eight) == (b'x', 'a' * 8)
    operations += 5
    # Known BWT vector and periodic extended-transform controls.
    primary, last = r.bwt_encode(b'BANANA')
    assert primary == 3 and last == b'NNBAAA'
    assert r.bwt_decode(primary, last) == b'BANANA'
    for transform_id in (r.TRANSFORM_BWT_MTF, r.TRANSFORM_BWT_MTF_RLE):
        transformed = r.transform_encode(b'ABABABAB', transform_id)
        assert r.transform_decode(transformed, transform_id) == b'ABABABAB'
        operations += 1
    operations += 2
    # delta16 known vector.
    assert r.delta16_encode(b'\x02\x00\x01\x00') == b'\x02\x00\xff\xff'
    assert r.delta16_decode(b'\x02\x00\xff\xff') == b'\x02\x00\x01\x00'
    operations += 2
    # delta32 known vectors incl. mod-4 tail framing.
    assert r.delta32_encode(b'\x02\x00\x00\x00\x01\x00\x00\x00') == b'\x02\x00\x00\x00\xff\xff\xff\xff'
    assert r.delta32_decode(b'\x02\x00\x00\x00\xff\xff\xff\xff') == b'\x02\x00\x00\x00\x01\x00\x00\x00'
    for data in (b'', b'\x42', b'\x01\x02\x03', b'\xff\xff\xff\xff', b'\x01\x02\x03\x04\x05'):
        transformed = r.transform_encode(data, r.TRANSFORM_DELTA32)
        assert r.transform_decode(transformed, r.TRANSFORM_DELTA32) == data
        operations += 1
    operations += 2
    # ddelta known vector and roundtrips.
    assert r.ddelta_encode(b'\x01\x02\x04\x07') == b'\x01\x00\x01\x01'
    assert r.ddelta_decode(b'\x01\x00\x01\x01') == b'\x01\x02\x04\x07'
    for data in (b'', b'\x42', b'\x01\x02\x04\x07'):
        transformed = r.transform_encode(data, r.TRANSFORM_DDELTA)
        assert r.transform_decode(transformed, r.TRANSFORM_DDELTA) == data
        operations += 1
    operations += 2
    # mtf known vector and roundtrips.
    assert r.mtf_encode(b'\x00\x01\x00') == b'\x00\x01\x01'
    assert r.mtf_decode(b'\x00\x01\x01') == b'\x00\x01\x00'
    for data in (b'', b'\x42', b'\x00\x01\x00', bytes(range(256))):
        transformed = r.transform_encode(data, r.TRANSFORM_MTF)
        assert r.transform_decode(transformed, r.TRANSFORM_MTF) == data
        operations += 1
    operations += 2
    # mtf2 (swap variant) known vectors and roundtrips.
    assert r.mtf2_encode(b'\x00\x01\x00') == b'\x00\x01\x01'
    assert r.mtf2_decode(b'\x00\x01\x01') == b'\x00\x01\x00'
    assert r.mtf2_encode(b'\x01\x00') == b'\x01\x01'
    assert r.mtf2_decode(b'\x01\x01') == b'\x01\x00'
    for data in (b'', b'\x42', b'\x00\x01\x00', b'\x01\x00', bytes(range(256))):
        transformed = r.transform_encode(data, r.TRANSFORM_MTF2)
        assert r.transform_decode(transformed, r.TRANSFORM_MTF2) == data
        operations += 1
    operations += 4
    # rle2 known vectors and bwt+mtf+rle2 roundtrips.
    assert r.rle2_encode(b'\x00\x00\x00') == b'\x00\x03'
    assert r.rle2_encode(b'\x01\x00\x00\x02') == b'\x01\x00\x02\x02'
    assert r.rle2_decode(b'\x00\x03', 3) == b'\x00\x00\x00'
    assert r.rle2_decode(b'\x01\x00\x02\x02', 4) == b'\x01\x00\x00\x02'
    for data in (b'', b'\x00', b'ABABABAB', b'\x00' * 300, b'A' * 1000, bytes(range(256))):
        transformed = r.transform_encode(data, r.TRANSFORM_BWT_MTF_RLE2)
        assert r.transform_decode(transformed, r.TRANSFORM_BWT_MTF_RLE2) == data
        operations += 1
    operations += 4
    # H1 stages: mtf+rle2, bwt+mtf2+rle2, rle2, delta16+rle2, bitplane.
    for data in (b'', b'\x00', b'\x42', b'ABABABAB', b'\x00' * 300, b'A' * 1000, bytes(range(256))):
        for transform_id in (r.TRANSFORM_MTF_RLE2, r.TRANSFORM_BWT_MTF2_RLE2, r.TRANSFORM_RLE2, r.TRANSFORM_DELTA16_RLE2, r.TRANSFORM_BITPLANE):
            transformed = r.transform_encode(data, transform_id)
            assert r.transform_decode(transformed, transform_id) == data
            operations += 1
    encoded = r.bitplane_encode(b'\x00\x00\x00\x00\x00\x00\x00\x01')
    assert len(encoded) == 8 and encoded[0] == 0x01, encoded.hex()
    assert r.bitplane_decode(encoded, 8) == b'\x00\x00\x00\x00\x00\x00\x00\x01'
    framed = r.transform_encode(b'\x00\x00\x00', r.TRANSFORM_RLE2)
    assert framed == b'\x03\x00\x03', framed.hex()
    operations += 3
    # I1 stages: split2, split4, mtf2+rle2, delta16+bitplane, split2+delta, bitplane+rle2.
    for data in (b'', b'\x00', b'\x42', b'\x01\x02\x03', b'\x01\x02\x03\x04\x05', b'ABABABAB', b'\x00' * 300, b'A' * 1000, bytes(range(256))):
        for transform_id in (r.TRANSFORM_SPLIT2, r.TRANSFORM_SPLIT4, r.TRANSFORM_MTF2_RLE2, r.TRANSFORM_DELTA16_BITPLANE, r.TRANSFORM_SPLIT2_DELTA, r.TRANSFORM_BITPLANE_RLE2):
            transformed = r.transform_encode(data, transform_id)
            assert r.transform_decode(transformed, transform_id) == data
            operations += 1
    # I1 known vectors.
    assert r.transform_encode(b'\x01\x02\x03', r.TRANSFORM_SPLIT2) == b'\x03\x01\x03\x02'
    assert r.transform_decode(b'\x03\x01\x03\x02', r.TRANSFORM_SPLIT2) == b'\x01\x02\x03'
    assert r.transform_encode(b'\x01\x02\x03\x04\x05', r.TRANSFORM_SPLIT4) == b'\x05\x01\x05\x02\x03\x04'
    assert r.transform_decode(b'\x05\x01\x05\x02\x03\x04', r.TRANSFORM_SPLIT4) == b'\x01\x02\x03\x04\x05'
    assert r.transform_encode(b'\x02\x00\x03\x00', r.TRANSFORM_SPLIT2_DELTA) == b'\x04\x02\x01\x00\x00'
    assert r.transform_decode(b'\x04\x02\x01\x00\x00', r.TRANSFORM_SPLIT2_DELTA) == b'\x02\x00\x03\x00'
    assert r.transform_encode(b'\x00' * 8, r.TRANSFORM_BITPLANE_RLE2) == b'\x08\x00\x08'
    assert r.transform_decode(b'\x08\x00\x08', r.TRANSFORM_BITPLANE_RLE2) == b'\x00' * 8
    operations += 8
    # J1 stages: freqmap, freqmap+rle2, split8, split2+ddelta, delta16+split2, bitplane+delta.
    for data in (b'', b'\x00', b'\x42', b'\x01\x02\x03', b'\x01\x02\x03\x04\x05', b'ABABABAB', b'\x00' * 300, b'A' * 1000, bytes(range(256))):
        for transform_id in (r.TRANSFORM_FREQMAP, r.TRANSFORM_FREQMAP_RLE2, r.TRANSFORM_SPLIT8, r.TRANSFORM_SPLIT2_DDELTA, r.TRANSFORM_DELTA16_SPLIT2, r.TRANSFORM_BITPLANE_DELTA):
            transformed = r.transform_encode(data, transform_id)
            assert r.transform_decode(transformed, transform_id) == data
            operations += 1
    # J1 known vectors.
    enc = r.transform_encode(b'\x02\x02\x01', r.TRANSFORM_FREQMAP)
    assert enc[256:] == b'\x00\x00\x01' and enc[:3] == b'\x02\x01\x00', enc[:3].hex() + enc[256:].hex()
    assert r.transform_decode(enc, r.TRANSFORM_FREQMAP) == b'\x02\x02\x01'
    enc = r.transform_encode(b'\x02\x02\x02', r.TRANSFORM_FREQMAP_RLE2)
    assert enc[256:] == b'\x03\x00\x03', enc[256:].hex()
    assert r.transform_decode(enc, r.TRANSFORM_FREQMAP_RLE2) == b'\x02\x02\x02'
    enc = r.transform_encode(b'\x01\x02\x03\x04\x05\x06\x07\x08\x09', r.TRANSFORM_SPLIT8)
    assert enc == b'\x09\x01\x09\x02\x03\x04\x05\x06\x07\x08', enc.hex()
    assert r.transform_decode(enc, r.TRANSFORM_SPLIT8) == b'\x01\x02\x03\x04\x05\x06\x07\x08\x09'
    enc = r.transform_encode(b'\x02\x00\x01\x00', r.TRANSFORM_DELTA16_SPLIT2)
    assert enc == b'\x04\x02\xff\x00\xff', enc.hex()
    assert r.transform_decode(enc, r.TRANSFORM_DELTA16_SPLIT2) == b'\x02\x00\x01\x00'
    enc = r.transform_encode(b'\x01\x02\x03', r.TRANSFORM_SPLIT2_DDELTA)
    assert enc == b'\x03\x01\x01\x02', enc.hex()
    assert r.transform_decode(enc, r.TRANSFORM_SPLIT2_DDELTA) == b'\x01\x02\x03'
    enc = r.transform_encode(b'\x00' * 8, r.TRANSFORM_BITPLANE_DELTA)
    assert enc == b'\x08' + b'\x00' * 8, enc.hex()
    assert r.transform_decode(enc, r.TRANSFORM_BITPLANE_DELTA) == b'\x00' * 8
    operations += 12
    # bwt+mtf+range1, delta16+range1, range2 roundtrips.
    for data in (b'\x42', b'\x00' * 200, b'hello hello hello', bytes(range(256))):
        for transform_id in (r.TRANSFORM_BWT_MTF_RANGE1, r.TRANSFORM_DELTA16_RANGE1, r.TRANSFORM_RANGE2):
            transformed = r.transform_encode(data, transform_id)
            assert r.transform_decode(transformed, transform_id) == data
            operations += 1
    # range0/range1 empty known vectors.
    assert r.range_encode(0, b'') == b'\x00' and r.range_decode(0, b'\x00') == b''
    assert r.range_encode(1, b'') == b'\x00' and r.range_decode(1, b'\x00') == b''
    operations += 2
    # Header IDs cover every transform group: 0..139, new stages at 116..139.
    for probe_id, transform_id in ((48, 12), (52, 13), (56, 14), (60, 15), (64, 16), (68, 17), (72, 18), (76, 19), (80, 20), (84, 21), (88, 22), (92, 23), (96, 24), (100, 25), (104, 26), (108, 27), (112, 28), (116, 29), (120, 30), (124, 31), (128, 32), (132, 33), (136, 34)):
        assert probe_id == transform_id * 4
        transformed = r.transform_encode(b'\x01\x02\x03', transform_id)
        archive = r.build_archive(probe_id, transformed, transformed, b'input.bin')
        assert r.decompress_bytes(archive) == (b'\x01\x02\x03', 'input.bin')
        operations += 1
    # Parser/security controls.
    expect_error(b'', 'empty archive')
    expect_error(b'\x00', 'truncated length')
    expect_error(valid[:5], 'truncated filename')
    expect_error(b'\x00\x00', 'zero filename length')
    expect_error(b'\x00\x90\x00' + b'a' * 16, 'non-canonical ULEB128')
    expect_error(b'\x00\x01\xff', 'invalid UTF-8 filename')
    expect_error(b'\x00\x02a\x00', 'NUL filename')
    expect_error(bytes((140,)) + b'\x09' + b'input.bin', 'reserved header probe ID')
    truncated_bwt = r.build_archive(16, b'', b'', b'input.bin')
    expect_error(truncated_bwt, 'truncated BWT primary index')
    bad_primary = r.build_archive(16, b'\x01\x00\x00\x00', b'\x01\x00\x00\x00', b'input.bin')
    expect_error(bad_primary, 'nonzero empty BWT primary index')
    odd_bwt_rle = r.build_archive(20, b'\x00\x00\x00\x00A', b'\x00\x00\x00\x00A', b'input.bin')
    expect_error(odd_bwt_rle, 'odd BWT MTF RLE')
    operations += 11
    for codec_id in range(1, 7):
        transformed = b'abc'
        payload = r.payload_encode(codec_id, transformed)
        archive = r.build_archive(r.CODEC_GROUP_IDS[codec_id], transformed, payload, b'input.bin')
        expect_error(archive + b'X', 'compressed trailing data')
        expect_error(archive[:-1], 'compressed truncation')
        operations += 2
    odd_rle = r.build_archive(8, b'abc', b'abc', b'input.bin')
    expect_error(odd_rle, 'odd RLE')
    zero_rle = r.build_archive(8, b'\x00A', b'\x00A', b'input.bin')
    expect_error(zero_rle, 'zero RLE count')
    operations += 2
    odd_d16_rle = r.build_archive(28, b'\x01A\x02', b'\x01A\x02', b'input.bin')
    expect_error(odd_d16_rle, 'odd delta16 RLE')
    zero_d16_rle = r.build_archive(28, b'\x00A', b'\x00A', b'input.bin')
    expect_error(zero_d16_rle, 'zero delta16 RLE count')
    operations += 2
    # rle2 malformed controls (probe 52 = bwt+mtf+rle2 + raw).
    zero_run = r.build_archive(52, b'\x00\x00\x00\x00\x03\x00\x00', b'\x00\x00\x00\x00\x03\x00\x00', b'input.bin')
    expect_error(zero_run, 'rle2 zero run')
    overflow = r.build_archive(52, b'\x00\x00\x00\x00\x01\x00\x05', b'\x00\x00\x00\x00\x01\x00\x05', b'input.bin')
    expect_error(overflow, 'rle2 overflow')
    mismatch = r.build_archive(52, b'\x00\x00\x00\x00\x05\x01', b'\x00\x00\x00\x00\x05\x01', b'input.bin')
    expect_error(mismatch, 'rle2 length mismatch')
    truncated_rle2 = r.build_archive(52, b'\x00\x00\x00\x00\x05\x00', b'\x00\x00\x00\x00\x05\x00', b'input.bin')
    expect_error(truncated_rle2, 'rle2 truncated run')
    operations += 4
    # H1 rle2-family malformed controls (probes 72 = mtf+rle2, 80 = rle2, 84 = delta16+rle2).
    bad_mtf_rle2 = r.build_archive(72, b'\x05\x01', b'\x05\x01', b'input.bin')
    expect_error(bad_mtf_rle2, 'mtf+rle2 length mismatch')
    bad_rle2 = r.build_archive(80, b'\x01\x00\x00', b'\x01\x00\x00', b'input.bin')
    expect_error(bad_rle2, 'rle2 standalone zero run')
    bad_d16_rle2 = r.build_archive(84, b'\x01\x00\x05', b'\x01\x00\x05', b'input.bin')
    expect_error(bad_d16_rle2, 'delta16+rle2 overflow')
    truncated_mtf2rle2 = r.build_archive(76, b'\x00\x00\x00', b'\x00\x00\x00', b'input.bin')
    expect_error(truncated_mtf2rle2, 'bwt+mtf2+rle2 truncated primary')
    bad_bitplane = r.build_archive(88, b'\x08\x01\x02', b'\x08\x01\x02', b'input.bin')
    expect_error(bad_bitplane, 'bitplane length mismatch')
    operations += 5
    # I1 malformed controls (probes 92 = split2, 96 = split4, 100 = mtf2+rle2,
    # 104 = delta16+bitplane, 108 = split2+delta, 112 = bitplane+rle2).
    split2_trailing = r.build_archive(92, b'\x02\x01\x02\x03', b'\x02\x01\x02\x03', b'input.bin')
    expect_error(split2_trailing, 'split2 trailing')
    split4_truncated = r.build_archive(96, b'\x05\x01\x02\x03\x04', b'\x05\x01\x02\x03\x04', b'input.bin')
    expect_error(split4_truncated, 'split4 truncated')
    mtf2rle2_zero = r.build_archive(100, b'\x01\x00\x00', b'\x01\x00\x00', b'input.bin')
    expect_error(mtf2rle2_zero, 'mtf2+rle2 zero run')
    d16bp_bad = r.build_archive(104, b'\x08\x01\x02', b'\x08\x01\x02', b'input.bin')
    expect_error(d16bp_bad, 'delta16+bitplane length mismatch')
    s2d_mismatch = r.build_archive(108, b'\x03\x02\x01', b'\x03\x02\x01', b'input.bin')
    expect_error(s2d_mismatch, 'split2+delta length mismatch')
    bpr_overflow = r.build_archive(112, b'\x08\x00\x09', b'\x08\x00\x09', b'input.bin')
    expect_error(bpr_overflow, 'bitplane+rle2 overflow')
    operations += 6
    # J1 malformed controls (probes 116 = freqmap, 120 = freqmap+rle2, 124 = split8,
    # 128 = split2+ddelta, 132 = delta16+split2, 136 = bitplane+delta).
    bad_table = bytes(range(255)) + b'\x00'
    fm_bad = r.build_archive(116, bad_table, bad_table, b'input.bin')
    expect_error(fm_bad, 'freqmap bad table')
    fm_trunc = r.build_archive(116, b'\x01\x02', b'\x01\x02', b'input.bin')
    expect_error(fm_trunc, 'freqmap truncated table')
    identity_table = bytes(range(256))
    fmr_zero = r.build_archive(120, identity_table + b'\x01\x00\x00', identity_table + b'\x01\x00\x00', b'input.bin')
    expect_error(fmr_zero, 'freqmap+rle2 zero run')
    s8_trunc = r.build_archive(124, b'\x09\x01\x02\x03\x04\x05\x06\x07\x08', b'\x09\x01\x02\x03\x04\x05\x06\x07\x08', b'input.bin')
    expect_error(s8_trunc, 'split8 truncated')
    s2dd_mismatch = r.build_archive(128, b'\x03\x01\x02', b'\x03\x01\x02', b'input.bin')
    expect_error(s2dd_mismatch, 'split2+ddelta length mismatch')
    d16s2_mismatch = r.build_archive(132, b'\x03\x01\x02', b'\x03\x01\x02', b'input.bin')
    expect_error(d16s2_mismatch, 'delta16+split2 length mismatch')
    bpd_mismatch = r.build_archive(136, b'\x08\x00\x00\x00\x00\x00\x00\x00', b'\x08\x00\x00\x00\x00\x00\x00\x00', b'input.bin')
    expect_error(bpd_mismatch, 'bitplane+delta length mismatch')
    operations += 7
    # range-family malformed controls (probe 40 = range0, 44 = range1, 64 = range2).
    for probe_id in (40, 44, 64):
        bad_prefix = r.build_archive(probe_id, b'\x01\x01\x00\x00\x00\x00', b'\x01\x01\x00\x00\x00\x00', b'input.bin')
        expect_error(bad_prefix, f'range bad prefix {probe_id}')
        truncated = r.build_archive(probe_id, b'\x01\x00\x00', b'\x01\x00\x00', b'input.bin')
        expect_error(truncated, f'range truncated {probe_id}')
        operations += 2
    good_stream = r.range_encode(0, b'abc')
    trailing = r.build_archive(40, good_stream + b'\x00', good_stream + b'\x00', b'input.bin')
    expect_error(trailing, 'range trailing')
    empty_trailing = r.build_archive(40, b'\x00\x00', b'\x00\x00', b'input.bin')
    expect_error(empty_trailing, 'range empty trailing')
    operations += 2
    # composed pipeline malformed controls (probe 56 = bwt+mtf+range1, 60 = delta16+range1).
    truncated_primary = r.build_archive(56, b'\x00\x00\x00', b'\x00\x00\x00', b'input.bin')
    expect_error(truncated_primary, 'bwt+mtf+range1 truncated primary')
    bad_prefix_60 = r.build_archive(60, b'\x02\x01\x00', b'\x02\x01\x00', b'input.bin')
    expect_error(bad_prefix_60, 'delta16+range1 bad prefix')
    operations += 2
    limited_rle = r.build_archive(8, b'\x05A', b'\x05A', b'input.bin')
    old_input_limit = r.MAX_INPUT_SIZE
    try:
        r.MAX_INPUT_SIZE = 2
        expect_error(limited_rle, 'RLE output limit')
        expect_error(valid, 'identity output limit')
    finally:
        r.MAX_INPUT_SIZE = old_input_limit
    operations += 2
    # Public API validation.
    for bad_data, bad_filename in [(b'abc', ''), (b'abc', 'a\0b'), (b'abc', 'a' * 65536)]:
        try:
            r.compress_bytes(bad_data, bad_filename)
        except r.FormatError:
            operations += 1
        else:
            raise AssertionError('expected API filename rejection')
    print(f'RAW2J1_PRE_FREEZE_TESTS_PASS operations={operations}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
