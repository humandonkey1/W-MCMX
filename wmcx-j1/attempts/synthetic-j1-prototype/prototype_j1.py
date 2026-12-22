#!/usr/bin/env python3
"""Synthetic RAW2-J1 prototype: the six new stages only; no corpus inputs.

Stages: freqmap, freqmap+rle2, split8, split2+ddelta, delta16+split2, bitplane+delta.
Roundtrip exactness + deterministic stream hash; stdlib only."""
from __future__ import annotations

import hashlib
import random


def uleb(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def uleb_read(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while position < len(data):
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, position
        shift += 7
    raise ValueError('bad ULEB128')


def rle2_encode(data: bytes) -> bytes:
    out = bytearray()
    position = 0
    while position < len(data):
        value = data[position]
        end = position + 1
        if value == 0:
            while end < len(data) and data[end] == 0:
                end += 1
            out.append(0)
            out += uleb(end - position)
        else:
            out.append(value)
        position = end
    return bytes(out)


def rle2_decode(data: bytes, expected: int) -> bytes:
    out = bytearray()
    position = 0
    while position < len(data):
        value = data[position]
        position += 1
        if value == 0:
            run, position = uleb_read(data, position)
            if run < 1 or len(out) + run > expected:
                raise ValueError('bad rle2 run')
            out += b'\x00' * run
        else:
            if len(out) + 1 > expected:
                raise ValueError('rle2 overflow')
            out.append(value)
    if len(out) != expected:
        raise ValueError('rle2 length mismatch')
    return bytes(out)


def ddelta_encode(data: bytes) -> bytes:
    if not data:
        return b''
    first = bytearray(len(data))
    first[0] = data[0]
    for index in range(1, len(data)):
        first[index] = (data[index] - data[index - 1]) & 0xFF
    out = bytearray(len(data))
    out[0] = first[0]
    for index in range(1, len(data)):
        out[index] = (first[index] - first[index - 1]) & 0xFF
    return bytes(out)


def ddelta_decode(data: bytes) -> bytes:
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


def delta_encode(data: bytes) -> bytes:
    out = bytearray()
    previous = 0
    for value in data:
        out.append((value - previous) & 0xFF)
        previous = value
    return bytes(out)


def delta_decode(data: bytes) -> bytes:
    total = 0
    out = bytearray()
    for index, value in enumerate(data):
        total = value if index == 0 else (total + value) & 0xFF
        out.append(total)
    return bytes(out)


def delta16_encode(data: bytes) -> bytes:
    out = bytearray()
    previous = 0
    pairs = len(data) // 2
    for index in range(pairs):
        value = int.from_bytes(data[2 * index:2 * index + 2], 'little')
        out += ((value - previous) & 0xFFFF).to_bytes(2, 'little')
        previous = value
    out += data[2 * pairs:]
    return bytes(out)


def delta16_decode(data: bytes) -> bytes:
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


def bitplane_encode(data: bytes) -> bytes:
    padded = data + b'\x00' * ((-len(data)) % 8)
    words = len(padded) // 8
    out = bytearray()
    for plane in range(8):
        for word in range(words):
            byte = 0
            for bit in range(8):
                value = (padded[word * 8 + bit] >> plane) & 1
                byte = (byte << 1) | value
            out.append(byte)
    return bytes(out)


def bitplane_decode(data: bytes, expected: int) -> bytes:
    words = (expected + 7) // 8
    if len(data) != 8 * words:
        raise ValueError('bitplane length mismatch')
    padded = bytearray(words * 8)
    for plane in range(8):
        for word in range(words):
            byte = data[plane * words + word]
            for bit in range(8):
                if byte & (0x80 >> bit):
                    padded[word * 8 + bit] |= 1 << plane
    return bytes(padded[:expected])


def split_encode(data: bytes, stride: int) -> bytes:
    return b''.join(data[index::stride] for index in range(stride))


def split_decode(data: bytes, expected: int, stride: int) -> bytes:
    lengths = [(expected - index + stride - 1) // stride for index in range(stride)]
    out = bytearray(expected)
    position = 0
    for index, length in enumerate(lengths):
        stream = data[position:position + length]
        if len(stream) != length:
            raise ValueError('split stream truncated')
        position += length
        for item, value in enumerate(stream):
            out[item * stride + index] = value
    if position != len(data):
        raise ValueError('split trailing data')
    return bytes(out)


def freqmap_table(data: bytes) -> bytes:
    counts = [0] * 256
    for value in data:
        counts[value] += 1
    order = sorted(range(256), key=lambda symbol: (-counts[symbol], symbol))
    return bytes(order)


def freqmap_encode(data: bytes) -> bytes:
    table = freqmap_table(data)
    forward = [0] * 256
    for new, old in enumerate(table):
        forward[old] = new
    return table + bytes(forward[value] for value in data)


def freqmap_decode(data: bytes) -> bytes:
    if len(data) < 256:
        raise ValueError('freqmap truncated table')
    table = data[:256]
    if sorted(table) != list(range(256)):
        raise ValueError('freqmap table not a permutation')
    return bytes(table[value] for value in data[256:])


def stage_encode(stage: str, data: bytes) -> bytes:
    n = len(data)
    if stage == 'freqmap':
        return freqmap_encode(data)
    if stage == 'freqmap+rle2':
        table = freqmap_table(data)
        forward = [0] * 256
        for new, old in enumerate(table):
            forward[old] = new
        moved = bytes(forward[value] for value in data)
        return table + uleb(n) + rle2_encode(moved)
    if stage == 'split8':
        return uleb(n) + split_encode(data, 8)
    if stage == 'split2+ddelta':
        return uleb(n) + ddelta_encode(data[0::2]) + ddelta_encode(data[1::2])
    if stage == 'delta16+split2':
        return uleb(n) + split_encode(delta16_encode(data), 2)
    if stage == 'bitplane+delta':
        return uleb(n) + delta_encode(bitplane_encode(data))
    raise ValueError(stage)


def stage_decode(stage: str, data: bytes) -> bytes:
    if stage == 'freqmap':
        return freqmap_decode(data)
    if stage == 'freqmap+rle2':
        table = data[:256]
        if sorted(table) != list(range(256)):
            raise ValueError('freqmap table not a permutation')
        n, position = uleb_read(data, 256)
        moved = rle2_decode(data[position:], n)
        return bytes(table[value] for value in moved)
    n, position = uleb_read(data, 0)
    body = data[position:]
    if stage == 'split8':
        return split_decode(body, n, 8)
    if stage == 'split2+ddelta':
        first = (n + 1) // 2
        if len(body) != n:
            raise ValueError('split2+ddelta length mismatch')
        s0 = ddelta_decode(body[:first])
        s1 = ddelta_decode(body[first:])
        out = bytearray(n)
        out[0::2] = s0
        out[1::2] = s1
        return bytes(out)
    if stage == 'delta16+split2':
        if len(body) != n:
            raise ValueError('delta16+split2 length mismatch')
        merged = split_decode(body, n, 2)
        return delta16_decode(merged)
    if stage == 'bitplane+delta':
        words = (n + 7) // 8
        planes = delta_decode(body)
        if len(planes) != 8 * words:
            raise ValueError('bitplane+delta length mismatch')
        return bitplane_decode(planes, n)
    raise ValueError(stage)


def main() -> int:
    rng = random.Random(20261218)
    vectors = [b'', b'\x00', b'\xff', b'A', b'\x00' * 8, b'\x00' * 9, b'\x00' * 300,
               b'\xff' * 256, b'AB' * 500, bytes(range(256)), bytes(range(256))[::-1],
               b'\x01\x02\x03', b'\x01\x02\x03\x04\x05', b'A' * 255, b'A' * 256]
    for index in range(80):
        length = rng.randrange(0, 2048)
        mode = index % 4
        if mode == 0:
            vectors.append(rng.randbytes(length))
        elif mode == 1:
            vectors.append(bytes(rng.randrange(2) * 255 for _ in range(length)))
        elif mode == 2:
            base = bytes(rng.randrange(16) for _ in range(min(length, 32)))
            vectors.append((base * (length // max(1, len(base)) + 1))[:length])
        else:
            word = rng.randrange(65536)
            vectors.append(word.to_bytes(2, 'little') * (length // 2) + word.to_bytes(2, 'little')[:length % 2])
    stages = ['freqmap', 'freqmap+rle2', 'split8', 'split2+ddelta', 'delta16+split2', 'bitplane+delta']
    operations = 0
    digest = hashlib.sha256()
    for stage in stages:
        for data in vectors:
            encoded = stage_encode(stage, data)
            decoded = stage_decode(stage, encoded)
            if decoded != data:
                raise AssertionError(f'roundtrip {stage} {len(data)}')
            digest.update(stage.encode())
            digest.update(len(data).to_bytes(8, 'little'))
            digest.update(hashlib.sha256(encoded).digest())
            operations += 1
    # Known-vector checks.
    enc = stage_encode('freqmap', b'\x02\x02\x01')
    assert enc[256:] == b'\x00\x00\x01', enc[256:].hex()
    assert enc[:3] == b'\x02\x01\x00', enc[:3].hex()
    assert stage_decode('freqmap', enc) == b'\x02\x02\x01'
    enc = stage_encode('freqmap+rle2', b'\x02\x02\x02')
    assert enc[256:258] == b'\x03\x00' and enc[258:] == b'\x03', enc[256:].hex()
    assert stage_decode('freqmap+rle2', enc) == b'\x02\x02\x02'
    enc = stage_encode('split8', b'\x01\x02\x03\x04\x05\x06\x07\x08\x09')
    assert enc == b'\x09\x01\x09\x02\x03\x04\x05\x06\x07\x08', enc.hex()
    assert stage_decode('split8', enc) == b'\x01\x02\x03\x04\x05\x06\x07\x08\x09'
    enc = stage_encode('delta16+split2', b'\x02\x00\x01\x00')
    assert enc == b'\x04\x02\xff\x00\xff', enc.hex()
    assert stage_decode('delta16+split2', enc) == b'\x02\x00\x01\x00'
    enc = stage_encode('split2+ddelta', b'\x01\x02\x03')
    assert enc == b'\x03\x01\x01\x02', enc.hex()
    assert stage_decode('split2+ddelta', enc) == b'\x01\x02\x03'
    enc = stage_encode('bitplane+delta', b'\x00' * 8)
    assert enc == b'\x08' + b'\x00' * 8, enc.hex()
    assert stage_decode('bitplane+delta', enc) == b'\x00' * 8
    operations += 12
    print(f'RAW2J1_PROTOTYPE_PASS vectors={len(vectors)} stages={len(stages)} operations={operations} stream_sha256={digest.hexdigest()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
