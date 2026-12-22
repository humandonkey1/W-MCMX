"""RAW2-J1 compact lossless native reference candidate.

Python standard library only. Adds deterministic order-0 frequency remapping
(freqmap) and deeper plane pipelines (split8, split2+ddelta, delta16+split2,
bitplane+delta) to the frozen RAW2-I1 grid (deltas, RLE variants, BWT/MTF,
predictors, range coders). No LZ-family or dictionary stages (standing
campaign constraint), no PAQ, external processes, external per-input state,
fixture conditionals, or lossy transforms. See RAW2J1-PLAN.md.
"""
from __future__ import annotations

import bz2
import hashlib
import lzma
import zlib

MAX_INPUT_SIZE = 64 * 1024 * 1024
MAX_TRANSFORMED_SIZE = 2 * MAX_INPUT_SIZE + 4
MAX_ARCHIVE_SIZE = 65 * 1024 * 1024
MAX_FILENAME_SIZE = 65535

CODEC_NAMES = ("raw", "zlib-9", "zlib-9-filtered", "zlib-9-rle", "bz2-9", "xz-6", "xz-9e")
CODEC_GROUP_NAMES = ("raw", "zlib", "bz2", "xz")
CODEC_GROUP_IDS = (0, 1, 1, 1, 2, 3, 3)
TRANSFORM_NAMES = (
    "identity", "delta", "rle", "delta+rle", "bwt+mtf", "bwt+mtf+rle",
    "delta16", "delta16+rle", "delta32", "ddelta", "range0", "range1",
    "mtf", "bwt+mtf+rle2", "bwt+mtf+range1", "delta16+range1", "range2",
    "mtf2", "mtf+rle2", "bwt+mtf2+rle2", "rle2", "delta16+rle2", "bitplane",
    "split2", "split4", "mtf2+rle2", "delta16+bitplane", "split2+delta", "bitplane+rle2",
    "freqmap", "freqmap+rle2", "split8", "split2+ddelta", "delta16+split2", "bitplane+delta",
)
CODEC_RAW, CODEC_ZLIB, CODEC_ZLIB_FILTERED, CODEC_ZLIB_RLE, CODEC_BZ2, CODEC_XZ, CODEC_XZ_9E = range(7)
GROUP_RAW, GROUP_ZLIB, GROUP_BZ2, GROUP_XZ = range(4)
TRANSFORM_IDENTITY, TRANSFORM_DELTA, TRANSFORM_RLE, TRANSFORM_DELTA_RLE, TRANSFORM_BWT_MTF, TRANSFORM_BWT_MTF_RLE, TRANSFORM_DELTA16, TRANSFORM_DELTA16_RLE, TRANSFORM_DELTA32, TRANSFORM_DDELTA, TRANSFORM_RANGE0, TRANSFORM_RANGE1, TRANSFORM_MTF, TRANSFORM_BWT_MTF_RLE2, TRANSFORM_BWT_MTF_RANGE1, TRANSFORM_DELTA16_RANGE1, TRANSFORM_RANGE2, TRANSFORM_MTF2, TRANSFORM_MTF_RLE2, TRANSFORM_BWT_MTF2_RLE2, TRANSFORM_RLE2, TRANSFORM_DELTA16_RLE2, TRANSFORM_BITPLANE, TRANSFORM_SPLIT2, TRANSFORM_SPLIT4, TRANSFORM_MTF2_RLE2, TRANSFORM_DELTA16_BITPLANE, TRANSFORM_SPLIT2_DELTA, TRANSFORM_BITPLANE_RLE2, TRANSFORM_FREQMAP, TRANSFORM_FREQMAP_RLE2, TRANSFORM_SPLIT8, TRANSFORM_SPLIT2_DDELTA, TRANSFORM_DELTA16_SPLIT2, TRANSFORM_BITPLANE_DELTA = range(35)
PROBE_COUNT = 245
HEADER_PROBE_COUNT = 140

RANGE_TOP = 1 << 24
RANGE_RESCALE_AT = 8192


class FormatError(ValueError):
    """Malformed archive or invalid public API argument."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _filename_bytes(filename: str) -> bytes:
    if not isinstance(filename, str):
        raise FormatError("filename must be str")
    try:
        encoded = filename.encode("utf-8")
    except UnicodeEncodeError as error:
        raise FormatError("filename is not valid UTF-8") from error
    validate_filename_bytes(encoded)
    return encoded


def validate_filename_bytes(encoded: bytes) -> None:
    if not 1 <= len(encoded) <= MAX_FILENAME_SIZE:
        raise FormatError("filename UTF-8 length must be 1..65535")
    if b"\0" in encoded:
        raise FormatError("filename contains NUL")
    try:
        encoded.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FormatError("filename is not UTF-8") from error


def _uleb128_encode(value: int) -> bytes:
    if not isinstance(value, int) or value < 0:
        raise FormatError("invalid ULEB128 value")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _uleb128_decode(data: bytes, position: int) -> tuple[int, int]:
    start = position
    value = 0
    shift = 0
    while position < len(data) and position - start < 3:
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            encoded = data[start:position]
            if _uleb128_encode(value) != encoded:
                raise FormatError("non-canonical ULEB128")
            return value, position
        shift += 7
    raise FormatError("truncated or overlong ULEB128")


def _uleb128_filename_decode(data: bytes, position: int) -> tuple[int, int]:
    value, position = _uleb128_decode(data, position)
    if not 1 <= value <= MAX_FILENAME_SIZE:
        raise FormatError("invalid filename length")
    return value, position


def delta_encode(data: bytes) -> bytes:
    if not data:
        return b""
    out = bytearray(len(data))
    out[0] = data[0]
    for index in range(1, len(data)):
        out[index] = (data[index] - data[index - 1]) & 0xFF
    return bytes(out)


def delta_decode(data: bytes) -> bytes:
    if not data:
        return b""
    out = bytearray(len(data))
    previous = 0
    for index, value in enumerate(data):
        previous = value if index == 0 else (previous + value) & 0xFF
        out[index] = previous
    return bytes(out)


def delta16_encode(data: bytes) -> bytes:
    words = len(data) // 2
    out = bytearray()
    previous = 0
    for index in range(words):
        word = int.from_bytes(data[2 * index:2 * index + 2], "little")
        out += ((word - previous) & 0xFFFF).to_bytes(2, "little")
        previous = word
    if len(data) % 2:
        out.append(data[-1])
    return bytes(out)


def delta16_decode(data: bytes) -> bytes:
    tail = None
    body = data
    if len(data) % 2:
        tail = data[-1]
        body = data[:-1]
    out = bytearray()
    previous = 0
    for index in range(0, len(body), 2):
        diff = int.from_bytes(body[index:index + 2], "little")
        word = (previous + diff) & 0xFFFF
        out += word.to_bytes(2, "little")
        previous = word
    if tail is not None:
        out.append(tail)
    return bytes(out)


def delta32_encode(data: bytes) -> bytes:
    words = len(data) // 4
    out = bytearray()
    previous = 0
    for index in range(words):
        word = int.from_bytes(data[4 * index:4 * index + 4], "little")
        out += ((word - previous) & 0xFFFFFFFF).to_bytes(4, "little")
        previous = word
    out += data[4 * words:]
    return bytes(out)


def delta32_decode(data: bytes) -> bytes:
    tail_length = len(data) % 4
    if tail_length:
        body, tail = data[:-tail_length], data[-tail_length:]
    else:
        body, tail = data, b""
    out = bytearray()
    previous = 0
    for index in range(0, len(body), 4):
        diff = int.from_bytes(body[index:index + 4], "little")
        word = (previous + diff) & 0xFFFFFFFF
        out += word.to_bytes(4, "little")
        previous = word
    out += tail
    return bytes(out)


def ddelta_encode(data: bytes) -> bytes:
    if not data:
        return b""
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
        return b""
    first = bytearray(len(data))
    first[0] = data[0]
    for index in range(1, len(data)):
        first[index] = (first[index - 1] + data[index]) & 0xFF
    out = bytearray(len(data))
    out[0] = first[0]
    for index in range(1, len(data)):
        out[index] = (out[index - 1] + first[index]) & 0xFF
    return bytes(out)


def rle_encode(data: bytes) -> bytes:
    out = bytearray()
    position = 0
    while position < len(data):
        value = data[position]
        end = position + 1
        while end < len(data) and data[end] == value and end - position < 255:
            end += 1
        out.extend((end - position, value))
        position = end
    return bytes(out)


def rle_decode(data: bytes) -> bytes:
    if len(data) % 2:
        raise FormatError("RLE payload has odd length")
    out = bytearray()
    for position in range(0, len(data), 2):
        count = data[position]
        value = data[position + 1]
        if count == 0:
            raise FormatError("RLE zero count")
        if len(out) + count > MAX_INPUT_SIZE:
            raise FormatError("RLE output exceeds limit")
        out.extend((value,) * count)
    return bytes(out)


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
            out += _uleb128_encode(end - position)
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
            run, position = _uleb128_decode(data, position)
            if run == 0:
                raise FormatError("rle2 zero run")
            if len(out) + run > expected:
                raise FormatError("rle2 overflow")
            out += b"\x00" * run
        else:
            if len(out) + 1 > expected:
                raise FormatError("rle2 overflow")
            out.append(value)
    if len(out) != expected:
        raise FormatError("rle2 length mismatch")
    return bytes(out)


def bwt_encode(data: bytes) -> tuple[int, bytes]:
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("BWT input exceeds limit")
    size = len(data)
    if size == 0:
        return 0, b""
    rank = list(data)
    order = sorted(range(size), key=lambda index: (data[index], index))
    distance = 1
    while True:
        order.sort(key=lambda index: (rank[index], rank[(index + distance) % size], index))
        new_rank = [0] * size
        groups = 0
        new_rank[order[0]] = 0
        for position in range(1, size):
            previous, current = order[position - 1], order[position]
            if (rank[previous], rank[(previous + distance) % size]) != (rank[current], rank[(current + distance) % size]):
                groups += 1
            new_rank[current] = groups
        rank = new_rank
        if groups == size - 1 or distance >= size:
            break
        distance *= 2
    primary = order.index(0)
    last = bytes(data[(index - 1) % size] for index in order)
    return primary, last


def bwt_decode(primary: int, last: bytes) -> bytes:
    size = len(last)
    if size > MAX_INPUT_SIZE:
        raise FormatError("BWT output exceeds limit")
    if size == 0:
        if primary != 0:
            raise FormatError("nonzero empty BWT primary index")
        return b""
    if not 0 <= primary < size:
        raise FormatError("BWT primary index out of range")
    counts = [0] * 256
    for value in last:
        counts[value] += 1
    starts = [0] * 256
    total = 0
    for value in range(256):
        starts[value] = total
        total += counts[value]
    occurrences = [0] * 256
    following = [0] * size
    for index, value in enumerate(last):
        following[starts[value] + occurrences[value]] = index
        occurrences[value] += 1
    out = bytearray()
    row = primary
    for _ in range(size):
        row = following[row]
        out.append(last[row])
    return bytes(out)


def mtf_encode(data: bytes) -> bytes:
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("MTF input exceeds limit")
    table = list(range(256))
    out = bytearray()
    for value in data:
        index = table.index(value)
        out.append(index)
        if index:
            table.pop(index)
            table.insert(0, value)
    return bytes(out)


def mtf_decode(data: bytes) -> bytes:
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("MTF input exceeds limit")
    table = list(range(256))
    out = bytearray()
    for index in data:
        value = table[index]
        out.append(value)
        if index:
            table.pop(index)
            table.insert(0, value)
    return bytes(out)


def mtf2_encode(data: bytes) -> bytes:
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("MTF2 input exceeds limit")
    table = list(range(256))
    out = bytearray()
    for value in data:
        index = table.index(value)
        out.append(index)
        if index:
            table[index], table[index - 1] = table[index - 1], table[index]
    return bytes(out)


def mtf2_decode(data: bytes) -> bytes:
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("MTF2 input exceeds limit")
    table = list(range(256))
    out = bytearray()
    for index in data:
        value = table[index]
        out.append(value)
        if index:
            table[index], table[index - 1] = table[index - 1], table[index]
    return bytes(out)


def bitplane_encode(data: bytes) -> bytes:
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("bitplane input exceeds limit")
    padded = data + b"\x00" * ((-len(data)) % 8)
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
        raise FormatError("bitplane length mismatch")
    padded = bytearray(words * 8)
    for plane in range(8):
        for word in range(words):
            byte = data[plane * words + word]
            for bit in range(8):
                if byte & (0x80 >> bit):
                    padded[word * 8 + bit] |= 1 << plane
    return bytes(padded[:expected])


def split_encode(data: bytes, stride: int) -> bytes:
    return b"".join(data[index::stride] for index in range(stride))


def split_decode(data: bytes, expected: int, stride: int) -> bytes:
    lengths = [(expected - index + stride - 1) // stride for index in range(stride)]
    out = bytearray(expected)
    position = 0
    for index, length in enumerate(lengths):
        stream = data[position:position + length]
        if len(stream) != length:
            raise FormatError("split stream truncated")
        position += length
        for item, value in enumerate(stream):
            out[item * stride + index] = value
    if position != len(data):
        raise FormatError("split trailing data")
    return bytes(out)


def freqmap_table(data: bytes) -> bytes:
    counts = [0] * 256
    for value in data:
        counts[value] += 1
    order = sorted(range(256), key=lambda symbol: (-counts[symbol], symbol))
    return bytes(order)


def _freqmap_parts(data: bytes) -> tuple[bytes, bytes]:
    table = freqmap_table(data)
    forward = [0] * 256
    for new, old in enumerate(table):
        forward[old] = new
    return table, bytes(forward[value] for value in data)


def freqmap_decode(data: bytes) -> bytes:
    if len(data) < 256:
        raise FormatError("freqmap truncated table")
    table = data[:256]
    if sorted(table) != list(range(256)):
        raise FormatError("freqmap table not a permutation")
    return bytes(table[value] for value in data[256:])


class _RangeEncoder:
    def __init__(self) -> None:
        self.low = 0
        self.range = 0xFFFFFFFF
        self.cache = 0
        self.cache_size = 1
        self.out = bytearray()

    def _shift_low(self) -> None:
        if (self.low & 0xFFFFFFFF) < 0xFF000000 or (self.low >> 32):
            carry = self.low >> 32
            temp = self.cache
            while True:
                self.out.append((temp + carry) & 0xFF)
                temp = 0xFF
                self.cache_size -= 1
                if self.cache_size == 0:
                    break
            self.cache = (self.low >> 24) & 0xFF
        self.cache_size += 1
        self.low = ((self.low & 0xFFFFFFFF) << 8) & 0xFFFFFFFF

    def encode(self, cum: int, freq: int, total: int) -> None:
        r = self.range // total
        self.low += r * cum
        self.range = r * freq
        while self.range < RANGE_TOP:
            self.range = (self.range << 8) & 0xFFFFFFFF
            self._shift_low()

    def finish(self) -> bytes:
        for _ in range(5):
            self._shift_low()
        return bytes(self.out)


class _RangeDecoder:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.code = 0
        self.range = 0xFFFFFFFF
        if self._byte() != 0:
            raise FormatError("invalid range stream prefix")
        for _ in range(4):
            self.code = ((self.code << 8) | self._byte()) & 0xFFFFFFFF

    def _byte(self) -> int:
        if self.pos >= len(self.data):
            raise FormatError("truncated range stream")
        value = self.data[self.pos]
        self.pos += 1
        return value

    def decode(self, cums: list[int], freqs: list[int], total: int) -> int:
        r = self.range // total
        count = self.code // r
        if count >= total:
            raise FormatError("corrupt range stream")
        symbol = 0
        while cums[symbol + 1] <= count:
            symbol += 1
        self.code -= r * cums[symbol]
        self.range = r * freqs[symbol]
        while self.range < RANGE_TOP:
            self.range = (self.range << 8) & 0xFFFFFFFF
            self.code = ((self.code << 8) | self._byte()) & 0xFFFFFFFF
        return symbol

    def finish(self) -> None:
        if self.pos != len(self.data):
            raise FormatError("trailing range data")


class _RangeModel:
    def __init__(self, order: int) -> None:
        self.order = order
        self.freqs: dict[int, list[int]] = {}
        self.cums: dict[int, list[int]] = {}
        self.totals: dict[int, int] = {}

    def _context(self, key: int) -> tuple[list[int], list[int], int]:
        freqs = self.freqs.get(key)
        if freqs is None:
            freqs = [1] * 256
            self.freqs[key] = freqs
            self.cums[key] = list(range(257))
            self.totals[key] = 256
        return freqs, self.cums[key], self.totals[key]

    def _rescale(self, key: int) -> None:
        freqs = self.freqs[key]
        cums = self.cums[key]
        running = 0
        for symbol in range(256):
            freqs[symbol] = (freqs[symbol] + 1) >> 1
            running += freqs[symbol]
            cums[symbol] = running - freqs[symbol]
        cums[256] = running
        self.totals[key] = running

    def encode(self, encoder: _RangeEncoder, key: int, symbol: int) -> None:
        freqs, cums, total = self._context(key)
        encoder.encode(cums[symbol], freqs[symbol], total)
        freqs[symbol] += 1
        self.totals[key] = total + 1
        for following in range(symbol + 1, 257):
            cums[following] += 1
        if self.totals[key] >= RANGE_RESCALE_AT:
            self._rescale(key)

    def decode(self, decoder: _RangeDecoder, key: int) -> int:
        freqs, cums, total = self._context(key)
        symbol = decoder.decode(cums, freqs, total)
        freqs[symbol] += 1
        self.totals[key] = total + 1
        for following in range(symbol + 1, 257):
            cums[following] += 1
        if self.totals[key] >= RANGE_RESCALE_AT:
            self._rescale(key)
        return symbol


def _range_key(order: int, previous: int, previous2: int) -> int:
    if order == 0:
        return 0
    if order == 1:
        return previous
    return (previous2 << 8) | previous


def range_encode(order: int, data: bytes) -> bytes:
    out = bytearray(_uleb128_encode(len(data)))
    if not data:
        return bytes(out)
    model = _RangeModel(order)
    encoder = _RangeEncoder()
    previous = 0
    previous2 = 0
    for symbol in data:
        model.encode(encoder, _range_key(order, previous, previous2), symbol)
        previous2 = previous
        previous = symbol
    out += encoder.finish()
    return bytes(out)


def range_decode(order: int, data: bytes) -> bytes:
    length, position = _uleb128_decode(data, 0)
    if length > MAX_INPUT_SIZE:
        raise FormatError("range output exceeds limit")
    if length == 0:
        if position != len(data):
            raise FormatError("trailing range data")
        return b""
    decoder = _RangeDecoder(data[position:])
    model = _RangeModel(order)
    out = bytearray()
    previous = 0
    previous2 = 0
    for _ in range(length):
        symbol = model.decode(decoder, _range_key(order, previous, previous2))
        out.append(symbol)
        previous2 = previous
        previous = symbol
    decoder.finish()
    return bytes(out)


def transform_encode(data: bytes, transform_id: int) -> bytes:
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("input exceeds limit")
    if transform_id == TRANSFORM_IDENTITY:
        out = data
    elif transform_id == TRANSFORM_DELTA:
        out = delta_encode(data)
    elif transform_id == TRANSFORM_RLE:
        out = rle_encode(data)
    elif transform_id == TRANSFORM_DELTA_RLE:
        out = rle_encode(delta_encode(data))
    elif transform_id in (TRANSFORM_BWT_MTF, TRANSFORM_BWT_MTF_RLE):
        primary, last = bwt_encode(data)
        moved = mtf_encode(last)
        encoded = rle_encode(moved) if transform_id == TRANSFORM_BWT_MTF_RLE else moved
        out = primary.to_bytes(4, "little") + encoded
    elif transform_id == TRANSFORM_DELTA16:
        out = delta16_encode(data)
    elif transform_id == TRANSFORM_DELTA16_RLE:
        out = rle_encode(delta16_encode(data))
    elif transform_id == TRANSFORM_DELTA32:
        out = delta32_encode(data)
    elif transform_id == TRANSFORM_DDELTA:
        out = ddelta_encode(data)
    elif transform_id == TRANSFORM_RANGE0:
        out = range_encode(0, data)
    elif transform_id == TRANSFORM_RANGE1:
        out = range_encode(1, data)
    elif transform_id == TRANSFORM_MTF:
        out = mtf_encode(data)
    elif transform_id == TRANSFORM_BWT_MTF_RLE2:
        primary, last = bwt_encode(data)
        moved = mtf_encode(last)
        out = primary.to_bytes(4, "little") + _uleb128_encode(len(data)) + rle2_encode(moved)
    elif transform_id == TRANSFORM_BWT_MTF_RANGE1:
        primary, last = bwt_encode(data)
        moved = mtf_encode(last)
        out = primary.to_bytes(4, "little") + range_encode(1, moved)
    elif transform_id == TRANSFORM_DELTA16_RANGE1:
        out = range_encode(1, delta16_encode(data))
    elif transform_id == TRANSFORM_RANGE2:
        out = range_encode(2, data)
    elif transform_id == TRANSFORM_MTF2:
        out = mtf2_encode(data)
    elif transform_id == TRANSFORM_MTF_RLE2:
        out = _uleb128_encode(len(data)) + rle2_encode(mtf_encode(data))
    elif transform_id == TRANSFORM_BWT_MTF2_RLE2:
        primary, last = bwt_encode(data)
        moved = mtf2_encode(last)
        out = primary.to_bytes(4, "little") + _uleb128_encode(len(data)) + rle2_encode(moved)
    elif transform_id == TRANSFORM_RLE2:
        out = _uleb128_encode(len(data)) + rle2_encode(data)
    elif transform_id == TRANSFORM_DELTA16_RLE2:
        out = _uleb128_encode(len(data)) + rle2_encode(delta16_encode(data))
    elif transform_id == TRANSFORM_BITPLANE:
        out = _uleb128_encode(len(data)) + bitplane_encode(data)
    elif transform_id == TRANSFORM_SPLIT2:
        out = _uleb128_encode(len(data)) + split_encode(data, 2)
    elif transform_id == TRANSFORM_SPLIT4:
        out = _uleb128_encode(len(data)) + split_encode(data, 4)
    elif transform_id == TRANSFORM_MTF2_RLE2:
        out = _uleb128_encode(len(data)) + rle2_encode(mtf2_encode(data))
    elif transform_id == TRANSFORM_DELTA16_BITPLANE:
        out = _uleb128_encode(len(data)) + bitplane_encode(delta16_encode(data))
    elif transform_id == TRANSFORM_SPLIT2_DELTA:
        out = _uleb128_encode(len(data)) + delta_encode(data[0::2]) + delta_encode(data[1::2])
    elif transform_id == TRANSFORM_BITPLANE_RLE2:
        out = _uleb128_encode(len(data)) + rle2_encode(bitplane_encode(data))
    elif transform_id == TRANSFORM_FREQMAP:
        table, moved = _freqmap_parts(data)
        out = table + moved
    elif transform_id == TRANSFORM_FREQMAP_RLE2:
        table, moved = _freqmap_parts(data)
        out = table + _uleb128_encode(len(data)) + rle2_encode(moved)
    elif transform_id == TRANSFORM_SPLIT8:
        out = _uleb128_encode(len(data)) + split_encode(data, 8)
    elif transform_id == TRANSFORM_SPLIT2_DDELTA:
        out = _uleb128_encode(len(data)) + ddelta_encode(data[0::2]) + ddelta_encode(data[1::2])
    elif transform_id == TRANSFORM_DELTA16_SPLIT2:
        out = _uleb128_encode(len(data)) + split_encode(delta16_encode(data), 2)
    elif transform_id == TRANSFORM_BITPLANE_DELTA:
        out = _uleb128_encode(len(data)) + delta_encode(bitplane_encode(data))
    else:
        raise FormatError("unknown transform ID")
    if len(out) > MAX_TRANSFORMED_SIZE:
        raise FormatError("transformed input exceeds limit")
    return out


def transform_decode(data: bytes, transform_id: int) -> bytes:
    if len(data) > MAX_TRANSFORMED_SIZE:
        raise FormatError("transformed input exceeds limit")
    if transform_id == TRANSFORM_IDENTITY:
        if len(data) > MAX_INPUT_SIZE:
            raise FormatError("identity output exceeds limit")
        out = data
    elif transform_id == TRANSFORM_DELTA:
        if len(data) > MAX_INPUT_SIZE:
            raise FormatError("delta output exceeds limit")
        out = delta_decode(data)
    elif transform_id == TRANSFORM_RLE:
        out = rle_decode(data)
    elif transform_id == TRANSFORM_DELTA_RLE:
        out = delta_decode(rle_decode(data))
    elif transform_id in (TRANSFORM_BWT_MTF, TRANSFORM_BWT_MTF_RLE):
        if len(data) < 4:
            raise FormatError("truncated BWT primary index")
        primary = int.from_bytes(data[:4], "little")
        moved = rle_decode(data[4:]) if transform_id == TRANSFORM_BWT_MTF_RLE else data[4:]
        out = bwt_decode(primary, mtf_decode(moved))
    elif transform_id == TRANSFORM_DELTA16:
        if len(data) > MAX_INPUT_SIZE:
            raise FormatError("delta16 output exceeds limit")
        out = delta16_decode(data)
    elif transform_id == TRANSFORM_DELTA16_RLE:
        out = delta16_decode(rle_decode(data))
    elif transform_id == TRANSFORM_DELTA32:
        if len(data) > MAX_INPUT_SIZE:
            raise FormatError("delta32 output exceeds limit")
        out = delta32_decode(data)
    elif transform_id == TRANSFORM_DDELTA:
        if len(data) > MAX_INPUT_SIZE:
            raise FormatError("ddelta output exceeds limit")
        out = ddelta_decode(data)
    elif transform_id in (TRANSFORM_RANGE0, TRANSFORM_RANGE1, TRANSFORM_RANGE2):
        out = range_decode({TRANSFORM_RANGE0: 0, TRANSFORM_RANGE1: 1, TRANSFORM_RANGE2: 2}[transform_id], data)
    elif transform_id == TRANSFORM_MTF:
        if len(data) > MAX_INPUT_SIZE:
            raise FormatError("mtf output exceeds limit")
        out = mtf_decode(data)
    elif transform_id == TRANSFORM_BWT_MTF_RLE2:
        if len(data) < 4:
            raise FormatError("truncated BWT primary index")
        primary = int.from_bytes(data[:4], "little")
        expected, position = _uleb128_decode(data, 4)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("rle2 output exceeds limit")
        moved = mtf_decode(rle2_decode(data[position:], expected))
        out = bwt_decode(primary, moved)
    elif transform_id == TRANSFORM_BWT_MTF_RANGE1:
        if len(data) < 4:
            raise FormatError("truncated BWT primary index")
        primary = int.from_bytes(data[:4], "little")
        out = bwt_decode(primary, mtf_decode(range_decode(1, data[4:])))
    elif transform_id == TRANSFORM_DELTA16_RANGE1:
        out = delta16_decode(range_decode(1, data))
    elif transform_id == TRANSFORM_MTF2:
        if len(data) > MAX_INPUT_SIZE:
            raise FormatError("mtf2 output exceeds limit")
        out = mtf2_decode(data)
    elif transform_id == TRANSFORM_MTF_RLE2:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("rle2 output exceeds limit")
        out = mtf_decode(rle2_decode(data[position:], expected))
    elif transform_id == TRANSFORM_BWT_MTF2_RLE2:
        if len(data) < 4:
            raise FormatError("truncated BWT primary index")
        primary = int.from_bytes(data[:4], "little")
        expected, position = _uleb128_decode(data, 4)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("rle2 output exceeds limit")
        moved = mtf2_decode(rle2_decode(data[position:], expected))
        out = bwt_decode(primary, moved)
    elif transform_id == TRANSFORM_RLE2:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("rle2 output exceeds limit")
        out = rle2_decode(data[position:], expected)
    elif transform_id == TRANSFORM_DELTA16_RLE2:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("rle2 output exceeds limit")
        out = delta16_decode(rle2_decode(data[position:], expected))
    elif transform_id == TRANSFORM_BITPLANE:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("bitplane output exceeds limit")
        out = bitplane_decode(data[position:], expected)
    elif transform_id == TRANSFORM_SPLIT2:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("split output exceeds limit")
        out = split_decode(data[position:], expected, 2)
    elif transform_id == TRANSFORM_SPLIT4:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("split output exceeds limit")
        out = split_decode(data[position:], expected, 4)
    elif transform_id == TRANSFORM_MTF2_RLE2:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("rle2 output exceeds limit")
        out = mtf2_decode(rle2_decode(data[position:], expected))
    elif transform_id == TRANSFORM_DELTA16_BITPLANE:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("bitplane output exceeds limit")
        out = delta16_decode(bitplane_decode(data[position:], expected))
    elif transform_id == TRANSFORM_SPLIT2_DELTA:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("split output exceeds limit")
        body = data[position:]
        if len(body) != expected:
            raise FormatError("split length mismatch")
        first = (expected + 1) // 2
        merged = bytearray(expected)
        merged[0::2] = delta_decode(body[:first])
        merged[1::2] = delta_decode(body[first:])
        out = bytes(merged)
    elif transform_id == TRANSFORM_BITPLANE_RLE2:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("bitplane output exceeds limit")
        words = (expected + 7) // 8
        planes = rle2_decode(data[position:], 8 * words)
        out = bitplane_decode(planes, expected)
    elif transform_id == TRANSFORM_FREQMAP:
        out = freqmap_decode(data)
    elif transform_id == TRANSFORM_FREQMAP_RLE2:
        if len(data) < 256:
            raise FormatError("freqmap truncated table")
        table = data[:256]
        if sorted(table) != list(range(256)):
            raise FormatError("freqmap table not a permutation")
        expected, position = _uleb128_decode(data, 256)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("rle2 output exceeds limit")
        moved = rle2_decode(data[position:], expected)
        out = bytes(table[value] for value in moved)
    elif transform_id == TRANSFORM_SPLIT8:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("split output exceeds limit")
        out = split_decode(data[position:], expected, 8)
    elif transform_id == TRANSFORM_SPLIT2_DDELTA:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("split output exceeds limit")
        body = data[position:]
        if len(body) != expected:
            raise FormatError("split length mismatch")
        first = (expected + 1) // 2
        merged = bytearray(expected)
        merged[0::2] = ddelta_decode(body[:first])
        merged[1::2] = ddelta_decode(body[first:])
        out = bytes(merged)
    elif transform_id == TRANSFORM_DELTA16_SPLIT2:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("split output exceeds limit")
        body = data[position:]
        if len(body) != expected:
            raise FormatError("split length mismatch")
        out = delta16_decode(split_decode(body, expected, 2))
    elif transform_id == TRANSFORM_BITPLANE_DELTA:
        expected, position = _uleb128_decode(data, 0)
        if expected > MAX_INPUT_SIZE:
            raise FormatError("bitplane output exceeds limit")
        words = (expected + 7) // 8
        planes = delta_decode(data[position:])
        if len(planes) != 8 * words:
            raise FormatError("bitplane+delta length mismatch")
        out = bitplane_decode(planes, expected)
    else:
        raise FormatError("unknown transform ID")
    if len(out) > MAX_INPUT_SIZE:
        raise FormatError("transform output exceeds limit")
    return bytes(out)


def payload_encode(codec_id: int, data: bytes) -> bytes:
    if len(data) > MAX_TRANSFORMED_SIZE:
        raise FormatError("transformed input exceeds limit")
    if codec_id == CODEC_RAW:
        return data
    if codec_id == CODEC_ZLIB:
        return zlib.compress(data, level=9)
    if codec_id in (CODEC_ZLIB_FILTERED, CODEC_ZLIB_RLE):
        strategy = zlib.Z_FILTERED if codec_id == CODEC_ZLIB_FILTERED else zlib.Z_RLE
        obj = zlib.compressobj(level=9, wbits=zlib.MAX_WBITS, strategy=strategy)
        return obj.compress(data) + obj.flush()
    if codec_id == CODEC_BZ2:
        return bz2.compress(data, compresslevel=9)
    if codec_id == CODEC_XZ:
        return lzma.compress(data, format=lzma.FORMAT_XZ, preset=6)
    if codec_id == CODEC_XZ_9E:
        return lzma.compress(data, format=lzma.FORMAT_XZ, preset=9 | lzma.PRESET_EXTREME)
    raise FormatError("unknown codec ID")


def _strict_decompress(obj, payload: bytes, label: str) -> bytes:
    out = bytearray()
    pending = payload
    while True:
        allowance = MAX_TRANSFORMED_SIZE + 1 - len(out)
        if allowance <= 0:
            raise FormatError(label + " output exceeds limit")
        chunk = obj.decompress(pending, allowance)
        out.extend(chunk)
        if len(out) > MAX_TRANSFORMED_SIZE:
            raise FormatError(label + " output exceeds limit")
        unconsumed = getattr(obj, "unconsumed_tail", b"")
        if obj.eof:
            if obj.unused_data:
                raise FormatError(label + " trailing data")
            break
        if unconsumed:
            if not chunk:
                raise FormatError(label + " output exceeds limit")
            pending = unconsumed
            continue
        if getattr(obj, "needs_input", None) is False:
            if not chunk:
                raise FormatError(label + " output exceeds limit or stalled")
            pending = b""
            continue
        break
    flush = getattr(obj, "flush", None)
    if flush is not None:
        out.extend(flush())
    if len(out) > MAX_TRANSFORMED_SIZE:
        raise FormatError(label + " output exceeds limit")
    if not obj.eof:
        raise FormatError(label + " truncation")
    if obj.unused_data or getattr(obj, "unconsumed_tail", b""):
        raise FormatError(label + " trailing data")
    return bytes(out)


def payload_decode(codec_group_id: int, payload: bytes) -> bytes:
    if codec_group_id == GROUP_RAW:
        out = payload
    elif codec_group_id == GROUP_ZLIB:
        out = _strict_decompress(zlib.decompressobj(), payload, "zlib")
    elif codec_group_id == GROUP_BZ2:
        out = _strict_decompress(bz2.BZ2Decompressor(), payload, "bz2")
    elif codec_group_id == GROUP_XZ:
        out = _strict_decompress(lzma.LZMADecompressor(format=lzma.FORMAT_XZ), payload, "xz")
    else:
        raise FormatError("unknown codec group ID")
    if len(out) > MAX_TRANSFORMED_SIZE:
        raise FormatError("transformed output exceeds limit")
    return out


def build_archive(probe_id: int, transformed: bytes, payload: bytes, filename: bytes) -> bytes:
    if not 0 <= probe_id < HEADER_PROBE_COUNT:
        raise FormatError("unknown header probe/group ID")
    if len(transformed) > MAX_TRANSFORMED_SIZE:
        raise FormatError("transformed input exceeds limit")
    validate_filename_bytes(filename)
    archive = bytes((probe_id,)) + _uleb128_encode(len(filename)) + filename + payload
    if len(archive) > MAX_ARCHIVE_SIZE:
        raise FormatError("archive exceeds limit")
    return archive


def _parse_archive(archive: bytes) -> tuple[int, str, bytes]:
    if not archive:
        raise FormatError("truncated header")
    probe_id = archive[0]
    if probe_id >= HEADER_PROBE_COUNT:
        raise FormatError("reserved header probe/group ID")
    filename_length, position = _uleb128_filename_decode(archive, 1)
    filename_end = position + filename_length
    if filename_end > len(archive):
        raise FormatError("truncated filename")
    filename_bytes = archive[position:filename_end]
    validate_filename_bytes(filename_bytes)
    filename = filename_bytes.decode("utf-8")
    return probe_id, filename, archive[filename_end:]


def decompress_bytes(archive: bytes) -> tuple[bytes, str]:
    if not isinstance(archive, (bytes, bytearray, memoryview)):
        raise FormatError("archive must be bytes-like")
    archive = bytes(archive)
    if len(archive) > MAX_ARCHIVE_SIZE:
        raise FormatError("archive exceeds limit")
    probe_id, filename, payload = _parse_archive(archive)
    transform_id, codec_group_id = divmod(probe_id, len(CODEC_GROUP_NAMES))
    transformed = payload_decode(codec_group_id, payload)
    original = transform_decode(transformed, transform_id)
    return original, filename


def compress_with_evidence(data: bytes, filename: str) -> tuple[bytes, dict, list[bytes | None]]:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise FormatError("data must be bytes-like")
    data = bytes(data)
    if len(data) > MAX_INPUT_SIZE:
        raise FormatError("input exceeds limit")
    filename_bytes = _filename_bytes(filename)
    probe_rows = []
    probe_archives: list[bytes | None] = []
    self_decode_calls = 0
    best = None
    for transform_id, transform_name in enumerate(TRANSFORM_NAMES):
        try:
            transformed = transform_encode(data, transform_id)
            transform_error = None
        except Exception as error:
            transformed = None
            transform_error = f"{type(error).__name__}: {error}"
        for codec_id, codec_name in enumerate(CODEC_NAMES):
            probe_index = transform_id * len(CODEC_NAMES) + codec_id
            codec_group_id = CODEC_GROUP_IDS[codec_id]
            header_probe_id = transform_id * len(CODEC_GROUP_NAMES) + codec_group_id
            row = {
                "probeIndex": probe_index,
                "headerProbeId": header_probe_id,
                "codecGroupId": codec_group_id,
                "codecGroup": CODEC_GROUP_NAMES[codec_group_id],
                "transformId": transform_id,
                "transform": transform_name,
                "codecId": codec_id,
                "codec": codec_name,
                "transformedBytes": len(transformed) if transformed is not None else None,
                "payloadBytes": None,
                "archiveBytes": None,
                "archiveSha256": None,
                "exactRoundtrip": False,
                "status": "NOT_RUN",
                "error": None,
                "selected": False,
            }
            archive = None
            if transform_error is not None:
                row["status"] = "ERROR"
                row["error"] = transform_error
            else:
                try:
                    payload = payload_encode(codec_id, transformed)
                    row["payloadBytes"] = len(payload)
                    archive = build_archive(header_probe_id, transformed, payload, filename_bytes)
                    row["archiveBytes"] = len(archive)
                    row["archiveSha256"] = _sha(archive)
                    self_decode_calls += 1
                    decoded, decoded_filename = decompress_bytes(archive)
                    exact = decoded == data and decoded_filename == filename
                    row["exactRoundtrip"] = exact
                    row["status"] = "OK" if exact else "ROUNDTRIP_FAIL"
                    if not exact:
                        row["error"] = "probe roundtrip mismatch"
                    elif best is None or len(archive) < len(best[0]):
                        best = (archive, probe_index)
                except Exception as error:
                    row["status"] = "ERROR"
                    row["error"] = f"{type(error).__name__}: {error}"
            probe_rows.append(row)
            probe_archives.append(archive)
    if best is None:
        raise RuntimeError("no valid probe, including raw fallback")
    archive, selected_index = best
    probe_rows[selected_index]["selected"] = True
    selected_transform, selected_codec = divmod(selected_index, len(CODEC_NAMES))
    report = {
        "format": "R2J1",
        "encoder": "RAW2-J1",
        "inputBytes": len(data),
        "inputSha256": _sha(data),
        "filename": filename,
        "archiveBytes": len(archive),
        "archiveSha256": _sha(archive),
        "selectedProbeIndex": selected_index,
        "selectedHeaderProbeId": probe_rows[selected_index]["headerProbeId"],
        "selectedCodecGroupId": probe_rows[selected_index]["codecGroupId"],
        "selectedCodecId": selected_codec,
        "selectedCodec": CODEC_NAMES[selected_codec],
        "selectedTransformId": selected_transform,
        "selectedTransform": TRANSFORM_NAMES[selected_transform],
        "probeCount": len(probe_rows),
        "probeSelfDecodeCalls": self_decode_calls,
        "probeRows": probe_rows,
    }
    return archive, report, probe_archives


def compress_with_report(data: bytes, filename: str) -> tuple[bytes, dict]:
    archive, report, _ = compress_with_evidence(data, filename)
    return archive, report


def compress_bytes(data: bytes, filename: str) -> bytes:
    archive, _, _ = compress_with_evidence(data, filename)
    return archive
