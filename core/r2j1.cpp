// R2J1 compact lossless codec — byte-compatible C++17 port of the RAW2-J1
// Python candidate (WMCX J1 reference). GPL-3.0-or-later.
#include "r2j1.hpp"

#include <bzlib.h>
#include <lzma.h>
#include <zlib.h>

#include <algorithm>
#include <cstring>
#include <memory>
#include <new>
#include <stdexcept>
#include <unordered_map>

namespace r2j1 {
namespace {

constexpr uint32_t kRangeTop = 1u << 24;
constexpr uint32_t kRangeRescaleAt = 8192;

struct FormatError : std::runtime_error {
  explicit FormatError(const std::string &m) : std::runtime_error(m) {}
};
struct LimitError : std::runtime_error {
  explicit LimitError(const std::string &m) : std::runtime_error(m) {}
};

[[noreturn]] void bad(const std::string &m) { throw FormatError(m); }
[[noreturn]] void over(const std::string &m) { throw LimitError(m); }

// ---------------------------------------------------------------- ULEB128 --
void uleb_encode(uint64_t value, std::vector<uint8_t> &out) {
  do {
    uint8_t byte = value & 0x7F;
    value >>= 7;
    out.push_back(value ? (byte | 0x80) : byte);
  } while (value);
}

size_t uleb_decode(const uint8_t *data, size_t n, size_t position,
                   uint64_t &value) {
  size_t start = position;
  value = 0;
  int shift = 0;
  while (position < n && position - start < 3) {
    uint8_t byte = data[position++];
    value |= uint64_t(byte & 0x7F) << shift;
    if (!(byte & 0x80)) {
      std::vector<uint8_t> re;
      uleb_encode(value, re);
      if (re.size() != position - start ||
          std::memcmp(re.data(), data + start, re.size()) != 0)
        bad("non-canonical ULEB128");
      return position;
    }
    shift += 7;
  }
  bad("truncated or overlong ULEB128");
}

size_t uleb_filename(const uint8_t *data, size_t n, size_t position,
                     uint64_t &value) {
  position = uleb_decode(data, n, position, value);
  if (value < 1 || value > kMaxFilenameSize) bad("invalid filename length");
  return position;
}

// ------------------------------------------------------------- UTF-8 check --
bool utf8_valid(const uint8_t *s, size_t n) {
  size_t i = 0;
  while (i < n) {
    uint8_t c = s[i];
    if (c < 0x80) { i += 1; continue; }
    size_t need;
    uint32_t cp;
    if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1F; }
    else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0F; }
    else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07; }
    else return false;
    if (i + need >= n) return false;
    for (size_t k = 1; k <= need; k++) {
      uint8_t cc = s[i + k];
      if ((cc & 0xC0) != 0x80) return false;
      cp = (cp << 6) | (cc & 0x3F);
    }
    if (need == 1 && cp < 0x80) return false;
    if (need == 2 && cp < 0x800) return false;
    if (need == 3 && cp < 0x10000) return false;
    if (cp > 0x10FFFF) return false;
    if (cp >= 0xD800 && cp <= 0xDFFF) return false;
    i += need + 1;
  }
  return true;
}

void validate_filename(const uint8_t *enc, size_t n) {
  if (n < 1 || n > kMaxFilenameSize) bad("filename UTF-8 length must be 1..65535");
  for (size_t i = 0; i < n; i++)
    if (enc[i] == 0) bad("filename contains NUL");
  if (!utf8_valid(enc, n)) bad("filename is not UTF-8");
}

// -------------------------------------------------------- simple transforms --
void delta_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (!n) return;
  out.push_back(d[0]);
  for (size_t i = 1; i < n; i++)
    out.push_back(uint8_t(d[i] - d[i - 1]));
}

void delta_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (!n) return;
  uint8_t prev = 0;
  for (size_t i = 0; i < n; i++) {
    prev = (i == 0) ? d[i] : uint8_t(prev + d[i]);
    out.push_back(prev);
  }
}

void delta16_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  size_t words = n / 2;
  uint16_t previous = 0;
  for (size_t i = 0; i < words; i++) {
    uint16_t word = uint16_t(d[2 * i] | (d[2 * i + 1] << 8));
    uint16_t diff = uint16_t(word - previous);
    out.push_back(uint8_t(diff & 0xFF));
    out.push_back(uint8_t(diff >> 8));
    previous = word;
  }
  if (n % 2) out.push_back(d[n - 1]);
}

void delta16_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  size_t body = n;
  bool tail = false;
  if (n % 2) { tail = true; body = n - 1; }
  uint16_t previous = 0;
  for (size_t i = 0; i < body; i += 2) {
    uint16_t diff = uint16_t(d[i] | (d[i + 1] << 8));
    uint16_t word = uint16_t(previous + diff);
    out.push_back(uint8_t(word & 0xFF));
    out.push_back(uint8_t(word >> 8));
    previous = word;
  }
  if (tail) out.push_back(d[n - 1]);
}

void delta32_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  size_t words = n / 4;
  uint32_t previous = 0;
  for (size_t i = 0; i < words; i++) {
    uint32_t word = uint32_t(d[4 * i]) | (uint32_t(d[4 * i + 1]) << 8) |
                    (uint32_t(d[4 * i + 2]) << 16) | (uint32_t(d[4 * i + 3]) << 24);
    uint32_t diff = word - previous;
    for (int b = 0; b < 4; b++) out.push_back(uint8_t(diff >> (8 * b)));
    previous = word;
  }
  for (size_t i = 4 * words; i < n; i++) out.push_back(d[i]);
}

void delta32_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  size_t tail_len = n % 4;
  size_t body = n - tail_len;
  uint32_t previous = 0;
  for (size_t i = 0; i < body; i += 4) {
    uint32_t diff = uint32_t(d[i]) | (uint32_t(d[i + 1]) << 8) |
                    (uint32_t(d[i + 2]) << 16) | (uint32_t(d[i + 3]) << 24);
    uint32_t word = previous + diff;
    for (int b = 0; b < 4; b++) out.push_back(uint8_t(word >> (8 * b)));
    previous = word;
  }
  for (size_t i = body; i < n; i++) out.push_back(d[i]);
}

void ddelta_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (!n) return;
  std::vector<uint8_t> first(n);
  first[0] = d[0];
  for (size_t i = 1; i < n; i++) first[i] = uint8_t(d[i] - d[i - 1]);
  out.push_back(first[0]);
  for (size_t i = 1; i < n; i++) out.push_back(uint8_t(first[i] - first[i - 1]));
}

void ddelta_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (!n) return;
  std::vector<uint8_t> first(n);
  first[0] = d[0];
  for (size_t i = 1; i < n; i++) first[i] = uint8_t(first[i - 1] + d[i]);
  out.push_back(first[0]);
  for (size_t i = 1; i < n; i++) out.push_back(uint8_t(out[i - 1] + first[i]));
}

void rle_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  size_t pos = 0;
  while (pos < n) {
    uint8_t value = d[pos];
    size_t end = pos + 1;
    while (end < n && d[end] == value && end - pos < 255) end++;
    out.push_back(uint8_t(end - pos));
    out.push_back(value);
    pos = end;
  }
}

void rle_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (n % 2) bad("RLE payload has odd length");
  for (size_t pos = 0; pos < n; pos += 2) {
    size_t count = d[pos];
    uint8_t value = d[pos + 1];
    if (count == 0) bad("RLE zero count");
    if (out.size() + count > kMaxInputSize) over("RLE output exceeds limit");
    out.insert(out.end(), count, value);
  }
}

void rle2_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  size_t pos = 0;
  while (pos < n) {
    uint8_t value = d[pos];
    size_t end = pos + 1;
    if (value == 0) {
      while (end < n && d[end] == 0) end++;
      out.push_back(0);
      uleb_encode(end - pos, out);
    } else {
      out.push_back(value);
    }
    pos = end;
  }
}

void rle2_decode(const uint8_t *d, size_t n, size_t expected,
                 std::vector<uint8_t> &out) {
  size_t pos = 0;
  while (pos < n) {
    uint8_t value = d[pos++];
    if (value == 0) {
      uint64_t run;
      pos = uleb_decode(d, n, pos, run);
      if (run == 0) bad("rle2 zero run");
      if (out.size() + run > expected) bad("rle2 overflow");
      out.insert(out.end(), size_t(run), 0);
    } else {
      if (out.size() + 1 > expected) bad("rle2 overflow");
      out.push_back(value);
    }
  }
  if (out.size() != expected) bad("rle2 length mismatch");
}

// ------------------------------------------------------------------- BWT --
void bwt_encode(const uint8_t *d, size_t n, uint32_t &primary,
                std::vector<uint8_t> &last) {
  if (n > kMaxInputSize) over("BWT input exceeds limit");
  if (n == 0) { primary = 0; return; }
  std::vector<uint32_t> order(n), rank(n);
  for (size_t i = 0; i < n; i++) { order[i] = uint32_t(i); rank[i] = d[i]; }
  std::sort(order.begin(), order.end(), [&](uint32_t a, uint32_t b) {
    return d[a] != d[b] ? d[a] < d[b] : a < b;
  });
  size_t distance = 1;
  while (true) {
    std::sort(order.begin(), order.end(), [&](uint32_t a, uint32_t b) {
      if (rank[a] != rank[b]) return rank[a] < rank[b];
      uint32_t ra = rank[(a + distance) % n], rb = rank[(b + distance) % n];
      return ra != rb ? ra < rb : a < b;
    });
    std::vector<uint32_t> new_rank(n, 0);
    uint32_t groups = 0;
    new_rank[order[0]] = 0;
    for (size_t pos = 1; pos < n; pos++) {
      uint32_t prev = order[pos - 1], cur = order[pos];
      if (rank[prev] != rank[cur] ||
          rank[(prev + distance) % n] != rank[(cur + distance) % n])
        groups += 1;
      new_rank[cur] = groups;
    }
    rank.swap(new_rank);
    if (groups == n - 1 || distance >= n) break;
    distance *= 2;
  }
  primary = 0;
  for (size_t pos = 0; pos < n; pos++)
    if (order[pos] == 0) { primary = uint32_t(pos); break; }
  last.resize(n);
  for (size_t pos = 0; pos < n; pos++) {
    uint32_t idx = order[pos];
    last[pos] = d[(idx + n - 1) % n];
  }
}

void bwt_decode(uint32_t primary, const uint8_t *last, size_t n,
                std::vector<uint8_t> &out) {
  if (n > kMaxInputSize) over("BWT output exceeds limit");
  if (n == 0) {
    if (primary != 0) bad("nonzero empty BWT primary index");
    return;
  }
  if (primary >= n) bad("BWT primary index out of range");
  size_t counts[256] = {0};
  for (size_t i = 0; i < n; i++) counts[last[i]]++;
  size_t starts[256];
  size_t total = 0;
  for (int v = 0; v < 256; v++) { starts[v] = total; total += counts[v]; }
  size_t occurrences[256] = {0};
  std::vector<size_t> following(n);
  for (size_t i = 0; i < n; i++) {
    uint8_t value = last[i];
    following[starts[value] + occurrences[value]] = i;
    occurrences[value]++;
  }
  size_t row = primary;
  for (size_t i = 0; i < n; i++) {
    row = following[row];
    out.push_back(last[row]);
  }
}

// ------------------------------------------------------------------- MTF --
void mtf_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (n > kMaxInputSize) over("MTF input exceeds limit");
  uint8_t table[256];
  for (int i = 0; i < 256; i++) table[i] = uint8_t(i);
  for (size_t i = 0; i < n; i++) {
    uint8_t value = d[i];
    int index = 0;
    while (table[index] != value) index++;
    out.push_back(uint8_t(index));
    if (index) {
      for (int k = index; k > 0; k--) table[k] = table[k - 1];
      table[0] = value;
    }
  }
}

void mtf_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (n > kMaxInputSize) over("MTF input exceeds limit");
  uint8_t table[256];
  for (int i = 0; i < 256; i++) table[i] = uint8_t(i);
  for (size_t i = 0; i < n; i++) {
    uint8_t index = d[i];
    uint8_t value = table[index];
    out.push_back(value);
    if (index) {
      for (int k = index; k > 0; k--) table[k] = table[k - 1];
      table[0] = value;
    }
  }
}

void mtf2_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (n > kMaxInputSize) over("MTF2 input exceeds limit");
  uint8_t table[256];
  for (int i = 0; i < 256; i++) table[i] = uint8_t(i);
  for (size_t i = 0; i < n; i++) {
    uint8_t value = d[i];
    int index = 0;
    while (table[index] != value) index++;
    out.push_back(uint8_t(index));
    if (index) std::swap(table[index], table[index - 1]);
  }
}

void mtf2_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (n > kMaxInputSize) over("MTF2 input exceeds limit");
  uint8_t table[256];
  for (int i = 0; i < 256; i++) table[i] = uint8_t(i);
  for (size_t i = 0; i < n; i++) {
    uint8_t index = d[i];
    uint8_t value = table[index];
    out.push_back(value);
    if (index) std::swap(table[index], table[index - 1]);
  }
}

// --------------------------------------------------------------- bitplane --
void bitplane_encode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (n > kMaxInputSize) over("bitplane input exceeds limit");
  size_t padded_len = (n + 7) & ~size_t(7);
  std::vector<uint8_t> padded(padded_len, 0);
  std::copy(d, d + n, padded.begin());
  size_t words = padded_len / 8;
  for (int plane = 0; plane < 8; plane++) {
    for (size_t word = 0; word < words; word++) {
      uint8_t byte = 0;
      for (int bit = 0; bit < 8; bit++) {
        uint8_t value = (padded[word * 8 + bit] >> plane) & 1;
        byte = uint8_t((byte << 1) | value);
      }
      out.push_back(byte);
    }
  }
}

void bitplane_decode(const uint8_t *d, size_t n, size_t expected,
                     std::vector<uint8_t> &out) {
  size_t words = (expected + 7) / 8;
  if (n != 8 * words) bad("bitplane length mismatch");
  std::vector<uint8_t> padded(words * 8, 0);
  for (int plane = 0; plane < 8; plane++) {
    for (size_t word = 0; word < words; word++) {
      uint8_t byte = d[plane * words + word];
      for (int bit = 0; bit < 8; bit++)
        if (byte & (0x80 >> bit)) padded[word * 8 + bit] |= uint8_t(1 << plane);
    }
  }
  out.insert(out.end(), padded.begin(), padded.begin() + expected);
}

// ------------------------------------------------------------------ split --
void split_encode(const uint8_t *d, size_t n, int stride,
                  std::vector<uint8_t> &out) {
  for (int index = 0; index < stride; index++)
    for (size_t i = index; i < n; i += size_t(stride)) out.push_back(d[i]);
}

void split_decode(const uint8_t *d, size_t n, size_t expected, int stride,
                  std::vector<uint8_t> &out) {
  std::vector<uint8_t> merged(expected);
  size_t position = 0;
  for (int index = 0; index < stride; index++) {
    size_t length = (expected - size_t(index) + size_t(stride) - 1) / size_t(stride);
    if (position + length > n) bad("split stream truncated");
    const uint8_t *stream = d + position;
    position += length;
    for (size_t item = 0; item < length; item++)
      merged[item * size_t(stride) + index] = stream[item];
  }
  if (position != n) bad("split trailing data");
  out.insert(out.end(), merged.begin(), merged.end());
}

// ---------------------------------------------------------------- freqmap --
void freqmap_parts(const uint8_t *d, size_t n, uint8_t *table,
                   std::vector<uint8_t> &moved) {
  size_t counts[256] = {0};
  for (size_t i = 0; i < n; i++) counts[d[i]]++;
  int order[256];
  for (int s = 0; s < 256; s++) order[s] = s;
  std::sort(order, order + 256, [&](int a, int b) {
    return counts[a] != counts[b] ? counts[a] > counts[b] : a < b;
  });
  int forward[256];
  for (int s = 0; s < 256; s++) {
    table[s] = uint8_t(order[s]);
    forward[order[s]] = s;
  }
  moved.resize(n);
  for (size_t i = 0; i < n; i++) moved[i] = uint8_t(forward[d[i]]);
}

void freqmap_decode(const uint8_t *d, size_t n, std::vector<uint8_t> &out) {
  if (n < 256) bad("freqmap truncated table");
  const uint8_t *table = d;
  bool seen[256] = {false};
  for (int i = 0; i < 256; i++) {
    uint8_t v = table[i];
    if (seen[v]) bad("freqmap table not a permutation");
    seen[v] = true;
  }
  for (size_t i = 256; i < n; i++) out.push_back(table[d[i]]);
}

// ------------------------------------------------------------ range coder --
struct RangeEncoder {
  uint64_t low = 0;
  uint32_t range = 0xFFFFFFFFu;
  uint32_t cache = 0;
  int cache_size = 1;
  std::vector<uint8_t> out;

  void shift_low() {
    if (uint32_t(low) < 0xFF000000u || (low >> 32)) {
      uint32_t carry = uint32_t(low >> 32);
      uint32_t temp = cache;
      while (true) {
        out.push_back(uint8_t((temp + carry) & 0xFF));
        temp = 0xFF;
        cache_size -= 1;
        if (cache_size == 0) break;
      }
      cache = uint32_t((low >> 24) & 0xFF);
    }
    cache_size += 1;
    low = (low << 8) & 0xFFFFFFFFull;
  }

  void encode(uint32_t cum, uint32_t freq, uint32_t total) {
    uint32_t r = range / total;
    low += uint64_t(r) * cum;
    range = r * freq;
    while (range < kRangeTop) {
      range = (range << 8) & 0xFFFFFFFFu;
      shift_low();
    }
  }

  void finish() {
    for (int i = 0; i < 5; i++) shift_low();
  }
};

struct RangeDecoder {
  const uint8_t *data;
  size_t n;
  size_t pos = 0;
  uint32_t code = 0;
  uint32_t range = 0xFFFFFFFFu;

  RangeDecoder(const uint8_t *d, size_t len) : data(d), n(len) {
    if (byte() != 0) bad("invalid range stream prefix");
    for (int i = 0; i < 4; i++) code = ((code << 8) | byte()) & 0xFFFFFFFFu;
  }

  uint8_t byte() {
    if (pos >= n) bad("truncated range stream");
    return data[pos++];
  }

  int decode(const uint32_t *cums, const uint32_t *freqs, uint32_t total) {
    uint32_t r = range / total;
    uint32_t count = code / r;
    if (count >= total) bad("corrupt range stream");
    int symbol = 0;
    while (cums[symbol + 1] <= count) symbol++;
    code -= r * cums[symbol];
    range = r * freqs[symbol];
    while (range < kRangeTop) {
      range = (range << 8) & 0xFFFFFFFFu;
      code = ((code << 8) | byte()) & 0xFFFFFFFFu;
    }
    return symbol;
  }

  void finish() {
    if (pos != n) bad("trailing range data");
  }
};

struct RangeModel {
  struct Ctx {
    uint32_t freqs[256];
    uint32_t cums[257];
    uint32_t total;
  };
  std::unordered_map<uint32_t, Ctx> contexts;

  Ctx &context(uint32_t key) {
    auto it = contexts.find(key);
    if (it == contexts.end()) {
      Ctx ctx;
      for (int s = 0; s < 256; s++) { ctx.freqs[s] = 1; ctx.cums[s] = uint32_t(s); }
      ctx.cums[256] = 256;
      ctx.total = 256;
      it = contexts.emplace(key, ctx).first;
    }
    return it->second;
  }

  void rescale(Ctx &c) {
    uint32_t running = 0;
    for (int s = 0; s < 256; s++) {
      c.freqs[s] = (c.freqs[s] + 1) >> 1;
      running += c.freqs[s];
      c.cums[s] = running - c.freqs[s];
    }
    c.cums[256] = running;
    c.total = running;
  }

  void encode(RangeEncoder &enc, uint32_t key, int symbol) {
    Ctx &c = context(key);
    enc.encode(c.cums[symbol], c.freqs[symbol], c.total);
    c.freqs[symbol] += 1;
    c.total += 1;
    for (int f = symbol + 1; f <= 256; f++) c.cums[f] += 1;
    if (c.total >= kRangeRescaleAt) rescale(c);
  }

  int decode(RangeDecoder &dec, uint32_t key) {
    Ctx &c = context(key);
    int symbol = dec.decode(c.cums, c.freqs, c.total);
    c.freqs[symbol] += 1;
    c.total += 1;
    for (int f = symbol + 1; f <= 256; f++) c.cums[f] += 1;
    if (c.total >= kRangeRescaleAt) rescale(c);
    return symbol;
  }
};

inline uint32_t range_key(int order, int prev, int prev2) {
  if (order == 0) return 0;
  if (order == 1) return uint32_t(prev);
  return (uint32_t(prev2) << 8) | uint32_t(prev);
}

void range_encode(int order, const uint8_t *d, size_t n,
                  std::vector<uint8_t> &out) {
  uleb_encode(n, out);
  if (!n) return;
  RangeModel model;
  RangeEncoder enc;
  int prev = 0, prev2 = 0;
  for (size_t i = 0; i < n; i++) {
    int symbol = d[i];
    model.encode(enc, range_key(order, prev, prev2), symbol);
    prev2 = prev;
    prev = symbol;
  }
  enc.finish();
  out.insert(out.end(), enc.out.begin(), enc.out.end());
}

void range_decode(int order, const uint8_t *d, size_t n,
                  std::vector<uint8_t> &out) {
  uint64_t length;
  size_t position = uleb_decode(d, n, 0, length);
  if (length > kMaxInputSize) over("range output exceeds limit");
  if (length == 0) {
    if (position != n) bad("trailing range data");
    return;
  }
  RangeDecoder dec(d + position, n - position);
  RangeModel model;
  int prev = 0, prev2 = 0;
  for (uint64_t i = 0; i < length; i++) {
    int symbol = model.decode(dec, range_key(order, prev, prev2));
    out.push_back(uint8_t(symbol));
    prev2 = prev;
    prev = symbol;
  }
  dec.finish();
}

// ------------------------------------------------------- transform dispatch --
void transform_encode(const uint8_t *d, size_t n, int id,
                      std::vector<uint8_t> &out) {
  if (n > kMaxInputSize) over("input exceeds limit");
  switch (id) {
    case 0:  // identity
      out.assign(d, d + n);
      break;
    case 1: delta_encode(d, n, out); break;
    case 2: rle_encode(d, n, out); break;
    case 3: { std::vector<uint8_t> t; delta_encode(d, n, t); rle_encode(t.data(), t.size(), out); break; }
    case 4: case 5: {  // bwt+mtf[/+rle]
      uint32_t primary; std::vector<uint8_t> last, moved;
      bwt_encode(d, n, primary, last);
      mtf_encode(last.data(), last.size(), moved);
      for (int b = 0; b < 4; b++) out.push_back(uint8_t(primary >> (8 * b)));
      if (id == 5) rle_encode(moved.data(), moved.size(), out);
      else out.insert(out.end(), moved.begin(), moved.end());
      break;
    }
    case 6: delta16_encode(d, n, out); break;
    case 7: { std::vector<uint8_t> t; delta16_encode(d, n, t); rle_encode(t.data(), t.size(), out); break; }
    case 8: delta32_encode(d, n, out); break;
    case 9: ddelta_encode(d, n, out); break;
    case 10: range_encode(0, d, n, out); break;
    case 11: range_encode(1, d, n, out); break;
    case 12: mtf_encode(d, n, out); break;
    case 13: {  // bwt+mtf+rle2
      uint32_t primary; std::vector<uint8_t> last, moved;
      bwt_encode(d, n, primary, last);
      mtf_encode(last.data(), last.size(), moved);
      for (int b = 0; b < 4; b++) out.push_back(uint8_t(primary >> (8 * b)));
      uleb_encode(n, out);
      rle2_encode(moved.data(), moved.size(), out);
      break;
    }
    case 14: {  // bwt+mtf+range1
      uint32_t primary; std::vector<uint8_t> last, moved;
      bwt_encode(d, n, primary, last);
      mtf_encode(last.data(), last.size(), moved);
      for (int b = 0; b < 4; b++) out.push_back(uint8_t(primary >> (8 * b)));
      range_encode(1, moved.data(), moved.size(), out);
      break;
    }
    case 15: { std::vector<uint8_t> t; delta16_encode(d, n, t); range_encode(1, t.data(), t.size(), out); break; }
    case 16: range_encode(2, d, n, out); break;
    case 17: mtf2_encode(d, n, out); break;
    case 18: {  // mtf+rle2
      std::vector<uint8_t> moved; mtf_encode(d, n, moved);
      uleb_encode(n, out);
      rle2_encode(moved.data(), moved.size(), out);
      break;
    }
    case 19: {  // bwt+mtf2+rle2
      uint32_t primary; std::vector<uint8_t> last, moved;
      bwt_encode(d, n, primary, last);
      mtf2_encode(last.data(), last.size(), moved);
      for (int b = 0; b < 4; b++) out.push_back(uint8_t(primary >> (8 * b)));
      uleb_encode(n, out);
      rle2_encode(moved.data(), moved.size(), out);
      break;
    }
    case 20: uleb_encode(n, out); rle2_encode(d, n, out); break;
    case 21: { std::vector<uint8_t> t; delta16_encode(d, n, t); uleb_encode(n, out); rle2_encode(t.data(), t.size(), out); break; }
    case 22: uleb_encode(n, out); bitplane_encode(d, n, out); break;
    case 23: uleb_encode(n, out); split_encode(d, n, 2, out); break;
    case 24: uleb_encode(n, out); split_encode(d, n, 4, out); break;
    case 25: { std::vector<uint8_t> t; mtf2_encode(d, n, t); uleb_encode(n, out); rle2_encode(t.data(), t.size(), out); break; }
    case 26: { std::vector<uint8_t> t; delta16_encode(d, n, t); uleb_encode(n, out); bitplane_encode(t.data(), t.size(), out); break; }
    case 27: {  // split2+delta
      uleb_encode(n, out);
      std::vector<uint8_t> s0, s1;
      for (size_t i = 0; i < n; i += 2) s0.push_back(d[i]);
      for (size_t i = 1; i < n; i += 2) s1.push_back(d[i]);
      delta_encode(s0.data(), s0.size(), out);
      delta_encode(s1.data(), s1.size(), out);
      break;
    }
    case 28: { std::vector<uint8_t> t; bitplane_encode(d, n, t); uleb_encode(n, out); rle2_encode(t.data(), t.size(), out); break; }
    case 29: {
      uint8_t table[256]; std::vector<uint8_t> moved;
      freqmap_parts(d, n, table, moved);
      out.insert(out.end(), table, table + 256);
      out.insert(out.end(), moved.begin(), moved.end());
      break;
    }
    case 30: {
      uint8_t table[256]; std::vector<uint8_t> moved;
      freqmap_parts(d, n, table, moved);
      out.insert(out.end(), table, table + 256);
      uleb_encode(n, out);
      rle2_encode(moved.data(), moved.size(), out);
      break;
    }
    case 31: uleb_encode(n, out); split_encode(d, n, 8, out); break;
    case 32: {  // split2+ddelta
      uleb_encode(n, out);
      std::vector<uint8_t> s0, s1;
      for (size_t i = 0; i < n; i += 2) s0.push_back(d[i]);
      for (size_t i = 1; i < n; i += 2) s1.push_back(d[i]);
      ddelta_encode(s0.data(), s0.size(), out);
      ddelta_encode(s1.data(), s1.size(), out);
      break;
    }
    case 33: { std::vector<uint8_t> t; delta16_encode(d, n, t); uleb_encode(n, out); split_encode(t.data(), t.size(), 2, out); break; }
    case 34: { std::vector<uint8_t> t; bitplane_encode(d, n, t); uleb_encode(n, out); delta_encode(t.data(), t.size(), out); break; }
    default: bad("unknown transform ID");
  }
  if (out.size() > kMaxTransformedSize) over("transformed input exceeds limit");
}

void transform_decode(const uint8_t *d, size_t n, int id,
                      std::vector<uint8_t> &out) {
  if (n > kMaxTransformedSize) over("transformed input exceeds limit");
  uint64_t expected64;
  size_t pos;
  std::vector<uint8_t> tmp;
  switch (id) {
    case 0:
      if (n > kMaxInputSize) over("identity output exceeds limit");
      out.assign(d, d + n);
      break;
    case 1:
      if (n > kMaxInputSize) over("delta output exceeds limit");
      delta_decode(d, n, out);
      break;
    case 2: rle_decode(d, n, out); break;
    case 3: rle_decode(d, n, tmp); delta_decode(tmp.data(), tmp.size(), out); break;
    case 4: case 5: {
      if (n < 4) bad("truncated BWT primary index");
      uint32_t primary = uint32_t(d[0]) | (uint32_t(d[1]) << 8) |
                         (uint32_t(d[2]) << 16) | (uint32_t(d[3]) << 24);
      if (id == 5) rle_decode(d + 4, n - 4, tmp);
      else tmp.assign(d + 4, d + n);
      std::vector<uint8_t> moved;
      mtf_decode(tmp.data(), tmp.size(), moved);
      bwt_decode(primary, moved.data(), moved.size(), out);
      break;
    }
    case 6:
      if (n > kMaxInputSize) over("delta16 output exceeds limit");
      delta16_decode(d, n, out);
      break;
    case 7: rle_decode(d, n, tmp); delta16_decode(tmp.data(), tmp.size(), out); break;
    case 8:
      if (n > kMaxInputSize) over("delta32 output exceeds limit");
      delta32_decode(d, n, out);
      break;
    case 9:
      if (n > kMaxInputSize) over("ddelta output exceeds limit");
      ddelta_decode(d, n, out);
      break;
    case 10: range_decode(0, d, n, out); break;
    case 11: range_decode(1, d, n, out); break;
    case 12:
      if (n > kMaxInputSize) over("mtf output exceeds limit");
      mtf_decode(d, n, out);
      break;
    case 13: {
      if (n < 4) bad("truncated BWT primary index");
      uint32_t primary = uint32_t(d[0]) | (uint32_t(d[1]) << 8) |
                         (uint32_t(d[2]) << 16) | (uint32_t(d[3]) << 24);
      pos = uleb_decode(d, n, 4, expected64);
      if (expected64 > kMaxInputSize) over("rle2 output exceeds limit");
      rle2_decode(d + pos, n - pos, size_t(expected64), tmp);
      std::vector<uint8_t> moved;
      mtf_decode(tmp.data(), tmp.size(), moved);
      bwt_decode(primary, moved.data(), moved.size(), out);
      break;
    }
    case 14: {
      if (n < 4) bad("truncated BWT primary index");
      uint32_t primary = uint32_t(d[0]) | (uint32_t(d[1]) << 8) |
                         (uint32_t(d[2]) << 16) | (uint32_t(d[3]) << 24);
      range_decode(1, d + 4, n - 4, tmp);
      std::vector<uint8_t> moved;
      mtf_decode(tmp.data(), tmp.size(), moved);
      bwt_decode(primary, moved.data(), moved.size(), out);
      break;
    }
    case 15: range_decode(1, d, n, tmp); delta16_decode(tmp.data(), tmp.size(), out); break;
    case 16: range_decode(2, d, n, out); break;
    case 17:
      if (n > kMaxInputSize) over("mtf2 output exceeds limit");
      mtf2_decode(d, n, out);
      break;
    case 18:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("rle2 output exceeds limit");
      rle2_decode(d + pos, n - pos, size_t(expected64), tmp);
      mtf_decode(tmp.data(), tmp.size(), out);
      break;
    case 19: {
      if (n < 4) bad("truncated BWT primary index");
      uint32_t primary = uint32_t(d[0]) | (uint32_t(d[1]) << 8) |
                         (uint32_t(d[2]) << 16) | (uint32_t(d[3]) << 24);
      pos = uleb_decode(d, n, 4, expected64);
      if (expected64 > kMaxInputSize) over("rle2 output exceeds limit");
      rle2_decode(d + pos, n - pos, size_t(expected64), tmp);
      std::vector<uint8_t> moved;
      mtf2_decode(tmp.data(), tmp.size(), moved);
      bwt_decode(primary, moved.data(), moved.size(), out);
      break;
    }
    case 20:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("rle2 output exceeds limit");
      rle2_decode(d + pos, n - pos, size_t(expected64), out);
      break;
    case 21:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("rle2 output exceeds limit");
      rle2_decode(d + pos, n - pos, size_t(expected64), tmp);
      delta16_decode(tmp.data(), tmp.size(), out);
      break;
    case 22:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("bitplane output exceeds limit");
      bitplane_decode(d + pos, n - pos, size_t(expected64), out);
      break;
    case 23:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("split output exceeds limit");
      split_decode(d + pos, n - pos, size_t(expected64), 2, out);
      break;
    case 24:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("split output exceeds limit");
      split_decode(d + pos, n - pos, size_t(expected64), 4, out);
      break;
    case 25:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("rle2 output exceeds limit");
      rle2_decode(d + pos, n - pos, size_t(expected64), tmp);
      mtf2_decode(tmp.data(), tmp.size(), out);
      break;
    case 26:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("bitplane output exceeds limit");
      bitplane_decode(d + pos, n - pos, size_t(expected64), tmp);
      delta16_decode(tmp.data(), tmp.size(), out);
      break;
    case 27: {
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("split output exceeds limit");
      const uint8_t *body = d + pos;
      if (n - pos != expected64) bad("split length mismatch");
      size_t expected = size_t(expected64);
      size_t first = (expected + 1) / 2;
      std::vector<uint8_t> a, b;
      delta_decode(body, first, a);
      delta_decode(body + first, expected - first, b);
      std::vector<uint8_t> merged(expected);
      for (size_t i = 0; i < a.size(); i++) merged[2 * i] = a[i];
      for (size_t i = 0; i < b.size(); i++) merged[2 * i + 1] = b[i];
      out.insert(out.end(), merged.begin(), merged.end());
      break;
    }
    case 28: {
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("bitplane output exceeds limit");
      size_t words = (size_t(expected64) + 7) / 8;
      rle2_decode(d + pos, n - pos, 8 * words, tmp);
      bitplane_decode(tmp.data(), tmp.size(), size_t(expected64), out);
      break;
    }
    case 29: freqmap_decode(d, n, out); break;
    case 30: {
      if (n < 256) bad("freqmap truncated table");
      bool seen[256] = {false};
      for (int i = 0; i < 256; i++) {
        if (seen[d[i]]) bad("freqmap table not a permutation");
        seen[d[i]] = true;
      }
      pos = uleb_decode(d, n, 256, expected64);
      if (expected64 > kMaxInputSize) over("rle2 output exceeds limit");
      rle2_decode(d + pos, n - pos, size_t(expected64), tmp);
      out.reserve(tmp.size());
      for (uint8_t v : tmp) out.push_back(d[v]);
      break;
    }
    case 31:
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("split output exceeds limit");
      split_decode(d + pos, n - pos, size_t(expected64), 8, out);
      break;
    case 32: {
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("split output exceeds limit");
      const uint8_t *body = d + pos;
      if (n - pos != expected64) bad("split length mismatch");
      size_t expected = size_t(expected64);
      size_t first = (expected + 1) / 2;
      std::vector<uint8_t> a, b;
      ddelta_decode(body, first, a);
      ddelta_decode(body + first, expected - first, b);
      std::vector<uint8_t> merged(expected);
      for (size_t i = 0; i < a.size(); i++) merged[2 * i] = a[i];
      for (size_t i = 0; i < b.size(); i++) merged[2 * i + 1] = b[i];
      out.insert(out.end(), merged.begin(), merged.end());
      break;
    }
    case 33: {
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("split output exceeds limit");
      const uint8_t *body = d + pos;
      if (n - pos != expected64) bad("split length mismatch");
      split_decode(body, size_t(expected64), size_t(expected64), 2, tmp);
      delta16_decode(tmp.data(), tmp.size(), out);
      break;
    }
    case 34: {
      pos = uleb_decode(d, n, 0, expected64);
      if (expected64 > kMaxInputSize) over("bitplane output exceeds limit");
      size_t words = (size_t(expected64) + 7) / 8;
      delta_decode(d + pos, n - pos, tmp);
      if (tmp.size() != 8 * words) bad("bitplane+delta length mismatch");
      bitplane_decode(tmp.data(), tmp.size(), size_t(expected64), out);
      break;
    }
    default: bad("unknown transform ID");
  }
  if (out.size() > kMaxInputSize) over("transform output exceeds limit");
}

// ---------------------------------------------------------- payload codecs --
void payload_encode(int codec, const uint8_t *d, size_t n,
                    std::vector<uint8_t> &out) {
  if (n > kMaxTransformedSize) over("transformed input exceeds limit");
  switch (codec) {
    case 0:
      out.assign(d, d + n);
      return;
    case 1: case 2: case 3: {
      int strategy = Z_DEFAULT_STRATEGY;
      if (codec == 2) strategy = Z_FILTERED;
      if (codec == 3) strategy = Z_RLE;
      z_stream strm;
      std::memset(&strm, 0, sizeof(strm));
      if (deflateInit2(&strm, 9, Z_DEFLATED, 15, 8, strategy) != Z_OK)
        throw std::runtime_error("zlib deflateInit failed");
      out.resize(deflateBound(&strm, n) + 64);
      strm.next_in = const_cast<Bytef *>(reinterpret_cast<const Bytef *>(d));
      strm.avail_in = uInt(n);
      strm.next_out = out.data();
      strm.avail_out = uInt(out.size());
      int rc = deflate(&strm, Z_FINISH);
      if (rc != Z_STREAM_END) { deflateEnd(&strm); bad("zlib deflate failed"); }
      out.resize(strm.total_out);
      deflateEnd(&strm);
      return;
    }
    case 4: {
      bz_stream strm;
      std::memset(&strm, 0, sizeof(strm));
      if (BZ2_bzCompressInit(&strm, 9, 0, 30) != BZ_OK)
        throw std::runtime_error("bz2 init failed");
      out.resize(n + n / 100 + 600);
      strm.next_in = const_cast<char *>(reinterpret_cast<const char *>(d));
      strm.avail_in = uInt(n);
      strm.next_out = reinterpret_cast<char *>(out.data());
      strm.avail_out = uInt(out.size());
      int rc;
      do {
        rc = BZ2_bzCompress(&strm, strm.avail_in ? BZ_RUN : BZ_FINISH);
        if (rc != BZ_RUN_OK && rc != BZ_FINISH_OK && rc != BZ_STREAM_END) {
          BZ2_bzCompressEnd(&strm);
          bad("bz2 compress failed");
        }
      } while (rc != BZ_STREAM_END);
      out.resize(strm.total_out_lo32);
      BZ2_bzCompressEnd(&strm);
      return;
    }
    case 5: case 6: {
      lzma_stream strm = LZMA_STREAM_INIT;
      uint32_t preset = (codec == 5) ? 6u : (9u | LZMA_PRESET_EXTREME);
      if (lzma_easy_encoder(&strm, preset, LZMA_CHECK_CRC64) != LZMA_OK)
        throw std::runtime_error("lzma encoder init failed");
      out.resize(lzma_stream_buffer_bound(n) + 64);
      strm.next_in = d;
      strm.avail_in = n;
      strm.next_out = out.data();
      strm.avail_out = out.size();
      lzma_ret rc = lzma_code(&strm, LZMA_FINISH);
      if (rc != LZMA_STREAM_END) {
        lzma_end(&strm);
        bad("lzma compress failed");
      }
      out.resize(strm.total_out);
      lzma_end(&strm);
      return;
    }
    default: bad("unknown codec ID");
  }
}

void payload_decode(int group, const uint8_t *d, size_t n,
                    std::vector<uint8_t> &out) {
  size_t limit = kMaxTransformedSize;
  switch (group) {
    case 0:
      if (n > limit) over("raw output exceeds limit");
      out.assign(d, d + n);
      break;
    case 1: {
      z_stream strm;
      std::memset(&strm, 0, sizeof(strm));
      if (inflateInit(&strm) != Z_OK) throw std::runtime_error("zlib inflateInit failed");
      strm.next_in = const_cast<Bytef *>(reinterpret_cast<const Bytef *>(d));
      strm.avail_in = uInt(n);
      std::vector<uint8_t> buf(1 << 16);
      bool ended = false;
      int rc = Z_OK;
      while (!ended) {
        strm.next_out = buf.data();
        strm.avail_out = uInt(buf.size());
        rc = inflate(&strm, Z_NO_FLUSH);
        size_t produced = buf.size() - strm.avail_out;
        if (out.size() + produced > limit) { inflateEnd(&strm); over("zlib output exceeds limit"); }
        out.insert(out.end(), buf.begin(), buf.begin() + produced);
        if (rc == Z_STREAM_END) { ended = true; break; }
        if (rc != Z_OK) { inflateEnd(&strm); bad("zlib decompress failed"); }
        if (produced == 0 && strm.avail_in == 0) { inflateEnd(&strm); bad("zlib truncation"); }
      }
      if (strm.avail_in != 0) { inflateEnd(&strm); bad("zlib trailing data"); }
      inflateEnd(&strm);
      break;
    }
    case 2: {
      bz_stream strm;
      std::memset(&strm, 0, sizeof(strm));
      if (BZ2_bzDecompressInit(&strm, 0, 0) != BZ_OK)
        throw std::runtime_error("bz2 decompress init failed");
      strm.next_in = const_cast<char *>(reinterpret_cast<const char *>(d));
      strm.avail_in = uInt(n);
      std::vector<uint8_t> buf(1 << 16);
      bool ended = false;
      while (!ended) {
        strm.next_out = reinterpret_cast<char *>(buf.data());
        strm.avail_out = uInt(buf.size());
        int rc = BZ2_bzDecompress(&strm);
        size_t produced = buf.size() - strm.avail_out;
        if (out.size() + produced > limit) { BZ2_bzDecompressEnd(&strm); over("bz2 output exceeds limit"); }
        out.insert(out.end(), buf.begin(), buf.begin() + produced);
        if (rc == BZ_STREAM_END) { ended = true; break; }
        if (rc != BZ_OK) { BZ2_bzDecompressEnd(&strm); bad("bz2 decompress failed"); }
        if (produced == 0 && strm.avail_in == 0) { BZ2_bzDecompressEnd(&strm); bad("bz2 truncation"); }
      }
      if (strm.avail_in != 0) { BZ2_bzDecompressEnd(&strm); bad("bz2 trailing data"); }
      BZ2_bzDecompressEnd(&strm);
      break;
    }
    case 3: {
      lzma_stream strm = LZMA_STREAM_INIT;
      uint64_t memlimit = 1ull << 30;
      if (lzma_stream_decoder(&strm, memlimit, 0) != LZMA_OK)
        throw std::runtime_error("lzma decoder init failed");
      strm.next_in = d;
      strm.avail_in = n;
      std::vector<uint8_t> buf(1 << 16);
      bool ended = false;
      while (!ended) {
        strm.next_out = buf.data();
        strm.avail_out = buf.size();
        lzma_ret rc = lzma_code(&strm, LZMA_RUN);
        size_t produced = buf.size() - strm.avail_out;
        if (out.size() + produced > limit) { lzma_end(&strm); over("xz output exceeds limit"); }
        out.insert(out.end(), buf.begin(), buf.begin() + produced);
        if (rc == LZMA_STREAM_END) { ended = true; break; }
        if (rc != LZMA_OK) { lzma_end(&strm); bad("xz decompress failed"); }
        if (produced == 0 && strm.avail_in == 0) { lzma_end(&strm); bad("xz truncation"); }
      }
      if (strm.avail_in != 0) { lzma_end(&strm); bad("xz trailing data"); }
      lzma_end(&strm);
      break;
    }
    default: bad("unknown codec group ID");
  }
  if (out.size() > limit) over("transformed output exceeds limit");
}

// ----------------------------------------------------------------- archive --
constexpr int kCodecGroupIds[7] = {0, 1, 1, 1, 2, 3, 3};

void build_archive(int probe_id, const std::vector<uint8_t> &payload,
                   const uint8_t *filename, size_t filename_len,
                   std::vector<uint8_t> &archive) {
  if (probe_id < 0 || probe_id >= kHeaderProbeCount)
    bad("unknown header probe/group ID");
  validate_filename(filename, filename_len);
  archive.clear();
  archive.push_back(uint8_t(probe_id));
  uleb_encode(filename_len, archive);
  archive.insert(archive.end(), filename, filename + filename_len);
  archive.insert(archive.end(), payload.begin(), payload.end());
  if (archive.size() > kMaxArchiveSize) over("archive exceeds limit");
}

struct Parsed {
  int probe_id;
  std::vector<uint8_t> filename;
  const uint8_t *payload;
  size_t payload_len;
};

Parsed parse_archive(const uint8_t *archive, size_t n) {
  if (!n) bad("truncated header");
  int probe_id = archive[0];
  if (probe_id >= kHeaderProbeCount) bad("reserved header probe/group ID");
  uint64_t filename_length;
  size_t position = uleb_filename(archive, n, 1, filename_length);
  size_t end = position + size_t(filename_length);
  if (end > n) bad("truncated filename");
  Parsed p;
  p.probe_id = probe_id;
  p.filename.assign(archive + position, archive + end);
  validate_filename(p.filename.data(), p.filename.size());
  p.payload = archive + end;
  p.payload_len = n - end;
  return p;
}

}  // namespace

// ------------------------------------------------------------------- API --
int compress(const uint8_t *data, size_t n, const char *filename,
             std::vector<uint8_t> &out, CompressReport *report,
             std::string &error) {
  try {
    if (data == nullptr && n != 0) bad("data must be non-null");
    if (n > kMaxInputSize) over("input exceeds limit");
    if (filename == nullptr) filename = "input.bin";
    std::vector<uint8_t> filename_bytes(filename, filename + std::strlen(filename));
    validate_filename(filename_bytes.data(), filename_bytes.size());

    if (report) {
      *report = CompressReport{};
      report->input_bytes = n;
      report->selected_probe_index = -1;
    }
    std::vector<uint8_t> best;
    int best_index = -1;
    int self_decodes = 0;
    for (int transform_id = 0; transform_id < kTransformCount; transform_id++) {
      std::vector<uint8_t> transformed;
      bool transform_ok = true;
      std::string transform_error;
      try {
        transform_encode(data, n, transform_id, transformed);
      } catch (const std::exception &e) {
        transform_ok = false;
        transform_error = e.what();
      }
      for (int codec_id = 0; codec_id < kCodecCount; codec_id++) {
        int probe_index = transform_id * kCodecCount + codec_id;
        int group = kCodecGroupIds[codec_id];
        int header_probe_id = transform_id * 4 + group;
        ProbeRow row{};
        row.probe_index = probe_index;
        row.transform_id = transform_id;
        row.codec_id = codec_id;
        row.codec_group_id = group;
        row.header_probe_id = header_probe_id;
        row.transformed_bytes = transform_ok ? transformed.size() : 0;
        row.status = 1;
        if (!transform_ok) {
          if (report) report->rows[probe_index] = row;
          continue;
        }
        try {
          std::vector<uint8_t> payload;
          payload_encode(codec_id, transformed.data(), transformed.size(), payload);
          row.payload_bytes = payload.size();
          std::vector<uint8_t> archive;
          build_archive(header_probe_id, payload, filename_bytes.data(),
                        filename_bytes.size(), archive);
          row.archive_bytes = archive.size();
          self_decodes++;
          std::vector<uint8_t> decoded;
          std::string decoded_name;
          std::string decode_error;
          int rc = decompress(archive.data(), archive.size(), 0, decoded,
                              decoded_name, decode_error);
          bool exact = rc == OK && decoded.size() == n &&
                       std::memcmp(decoded.data(), data, n) == 0 &&
                       decoded_name.size() == filename_bytes.size() &&
                       std::memcmp(decoded_name.data(), filename_bytes.data(),
                                   decoded_name.size()) == 0;
          row.status = exact ? 0 : 2;
          if (exact && (best_index < 0 || archive.size() < best.size())) {
            best.swap(archive);
            best_index = probe_index;
            row.selected = true;
          }
        } catch (const LimitError &e) {
          row.status = 1;
          (void)e;
        } catch (const std::exception &e) {
          row.status = 1;
          (void)e;
        }
        if (report) report->rows[probe_index] = row;
      }
    }
    if (report) {
      report->probe_self_decode_calls = self_decodes;
      for (int i = 0; i < kProbeCount; i++) report->rows[i].selected = false;
      if (best_index >= 0) {
        report->selected_probe_index = best_index;
        report->archive_bytes = best.size();
        report->rows[best_index].selected = true;
      }
    }
    if (best_index < 0) {
      error = "no valid probe, including raw fallback";
      return ERROR_RUNTIME;
    }
    out.swap(best);
    return OK;
  } catch (const LimitError &e) {
    error = e.what();
    return ERROR_LIMIT;
  } catch (const FormatError &e) {
    error = e.what();
    return ERROR_FORMAT;
  } catch (const std::bad_alloc &) {
    error = "not enough memory";
    return ERROR_MEMORY;
  } catch (const std::exception &e) {
    error = e.what();
    return ERROR_RUNTIME;
  }
}

int decompress(const uint8_t *archive, size_t n, size_t max_output_size,
               std::vector<uint8_t> &out, std::string &filename,
               std::string &error) {
  try {
    if (archive == nullptr && n != 0) bad("archive must be bytes-like");
    if (n > kMaxArchiveSize) over("archive exceeds limit");
    (void)max_output_size;  // fixed kMaxInputSize cap matches the reference
    Parsed p = parse_archive(archive, n);
    int transform_id = p.probe_id / 4;
    int group = p.probe_id % 4;
    std::vector<uint8_t> transformed;
    payload_decode(group, p.payload, p.payload_len, transformed);
    transform_decode(transformed.data(), transformed.size(), transform_id, out);
    filename.assign(p.filename.begin(), p.filename.end());
    return OK;
  } catch (const LimitError &e) {
    error = e.what();
    return ERROR_LIMIT;
  } catch (const FormatError &e) {
    error = e.what();
    return ERROR_FORMAT;
  } catch (const std::bad_alloc &) {
    error = "not enough memory";
    return ERROR_MEMORY;
  } catch (const std::exception &e) {
    error = e.what();
    return ERROR_RUNTIME;
  }
}

}  // namespace r2j1
