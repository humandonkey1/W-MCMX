#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

#include "File.hpp"
#include "Util.hpp"
#include "X86Binary.hpp"

namespace
{

void testUtilities()
{
  assert(trimDir("").empty());
  assert(trimDir("name") == "name");
  assert(trimDir("dir/") == "dir");
  assert(trimDir("dir\\") == "dir");
  assert(trimExt("dir/file.txt") == "file.txt");
  assert(trimExt("dir\\file.txt") == "file.txt");
  assert(trimExt("file") == "file");
  assert(getExt("file.txt") == "txt");
  assert(getExt("dir.with.dot/file") == "");
  assert(!IsAbsolutePath(""));
  assert(!IsAbsolutePath("relative/file"));
  assert(IsAbsolutePath("/absolute/file"));
  assert(IsAbsolutePath("C:\\absolute\\file"));
  const auto parts = GetFileName("dir/file.txt");
  assert(parts.first == "dir/" && parts.second == "file.txt");
  std::cout << "PASS: empty paths and utility index regressions\n";
}

void testSimpleX86Filter()
{
  std::vector<uint8_t> bytes;
  WriteVectorStream stream(&bytes);
  for (size_t length = 0; length <= 64; ++length)
  {
    std::array<uint8_t, 80> original;
    original.fill(0xa5);
    std::fill_n(original.begin(), length, 0);
    if (length >= 5)
    {
      original[0] = 0xe8;
      original[1] = 0x11;
      original[2] = 0x22;
      original[3] = 0x33;
      original[4] = 0x00;
    }
    if (length >= 11)
    {
      original[5] = 0x0f;
      original[6] = 0x80;
      original[7] = 0x11;
      original[8] = 0x22;
      original[9] = 0x33;
      original[10] = 0xff;
    }
    auto transformed = original;
    X86BinaryFilter encoder(&stream);
    X86BinaryFilter decoder(&stream);
    encoder.forwardFilter(transformed.data(), length);
    for (size_t i = length; i < transformed.size(); ++i)
      assert(transformed[i] == original[i]);
    decoder.reverseFilter(transformed.data(), length);
    assert(transformed == original);
  }
  std::cout << "PASS: simple X86 filter lengths 0..64, roundtrip and guards\n";
}

void testFileManager()
{
  const std::string path = "build/native/tests/file-manager.bin";
  {
    std::ofstream output(path, std::ios::binary);
    output << 'x';
  }
  const auto mode = std::ios_base::in | std::ios_base::binary;
  {
    FileManager manager;
    auto *first = manager.open(path, mode);
    auto *second = manager.open(path, mode);
    assert(first == second && first->count == 2);
    manager.close_file(first);
    assert(first == nullptr && second->count == 1);
    manager.close_file(second);
    assert(second == nullptr);
  }
  {
    FileManager manager;
    auto *cached = manager.open(path, mode);
    cached = manager.open(path, mode);
    assert(cached->count == 2);
    // Destruction must release the cache even with an outstanding count.
  }
  std::remove(path.c_str());
  std::cout << "PASS: FileManager repeated close and destructor cleanup\n";
}

} // namespace

int main()
{
  testUtilities();
  testSimpleX86Filter();
  testFileManager();
  // memcpy16 historically means "copy using 16-byte chunks", not "copy 16
  // bytes": verify exact lengths, empty input, and both guard regions.
  uint8_t source[64];
  for (size_t i = 0; i < sizeof(source); ++i)
    source[i] = static_cast<uint8_t>(i * 37 + 11);
  for (size_t length = 0; length <= sizeof(source); ++length)
  {
    uint8_t destination[80];
    std::memset(destination, 0xa5, sizeof(destination));
    memcpy16(destination + 8, source, length);
    for (size_t i = 0; i < sizeof(destination); ++i)
    {
      const uint8_t expected = i >= 8 && i < 8 + length
                                   ? source[i - 8]
                                   : static_cast<uint8_t>(0xa5);
      assert(destination[i] == expected);
    }
  }
  memcpy16(nullptr, nullptr, 0);
  std::cout << "PASS: bounded memcpy16 lengths 0..64 and guard bytes\n";

  std::vector<uint8_t> bytes;
  WriteVectorStream output(&bytes);

  const uint64_t integer = UINT64_C(0x0102030405060708);
  output << integer;

  const float float_value = 1.0f;
  output << float_value;

  const double double_value = 1.0;
  output << double_value;

  uint32_t float_bits = 0;
  uint64_t double_bits = 0;
  std::memcpy(&float_bits, &float_value, sizeof(float_bits));
  std::memcpy(&double_bits, &double_value, sizeof(double_bits));

  std::vector<uint8_t> expected;
  // Independent byte-at-a-time big-endian reference, without using the
  // operators under test to construct the expected value.
  for (int shift = 56; shift >= 0; shift -= 8)
    expected.push_back(static_cast<uint8_t>(integer >> shift));
  for (int shift = 24; shift >= 0; shift -= 8)
    expected.push_back(static_cast<uint8_t>(float_bits >> shift));
  for (int shift = 56; shift >= 0; shift -= 8)
    expected.push_back(static_cast<uint8_t>(double_bits >> shift));

  assert(bytes == expected);
  assert(bytes.size() == 20);
  std::cout << "PASS: stream writers emit exact big-endian 64/32/64-bit values\n";
  return 0;
}
