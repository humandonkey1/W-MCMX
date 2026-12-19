#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#include "Archive.hpp"

namespace
{

void putLeb(std::vector<uint8_t> &out, uint64_t value)
{
  while (value >= 0x80)
  {
    out.push_back(static_cast<uint8_t>(0x80 | (value & 0x7f)));
    value >>= 7;
  }
  out.push_back(static_cast<uint8_t>(value));
}

template <typename Action>
void expectCheck(const char *name, Action action)
{
  try
  {
    action();
  }
  catch (const std::runtime_error &error)
  {
    const std::string message = error.what();
    if (message.find("MCMX check failed") != std::string::npos)
    {
      std::cout << "ok reject " << name << "\n";
      return;
    }
    throw;
  }
  throw std::runtime_error(std::string("Parser accepted hostile input: ") + name);
}

void testHostileCounts()
{
  {
    std::vector<uint8_t> bytes;
    putLeb(bytes, 999999);
    ReadMemoryStream stream(&bytes);
    Archive::Blocks blocks;
    expectCheck("block count exceeds remaining metadata", [&] { blocks.read(&stream); });
  }
  {
    std::vector<uint8_t> bytes = {0, 0, 0, 0, 1}; // store, binary profile
    putLeb(bytes, 9999999);
    ReadMemoryStream stream(&bytes);
    Archive::SolidBlock block;
    expectCheck("segment count exceeds remaining metadata", [&] { block.read(&stream); });
  }
  {
    std::vector<uint8_t> bytes = {0, 0}; // stream index, base offset
    putLeb(bytes, 9999999);
    ReadMemoryStream stream(&bytes);
    FileSegmentStream::FileSegments segments;
    expectCheck("range count exceeds remaining metadata", [&] { segments.read(&stream); });
  }
  {
    std::vector<uint8_t> bytes;
    putLeb(bytes, 999999);
    ReadMemoryStream stream(&bytes);
    FileList files;
    expectCheck("file count exceeds remaining metadata", [&] { files.read(&stream); });
  }
  {
    std::vector<uint8_t> bytes = {0};
    putLeb(bytes, 0);
    ReadMemoryStream stream(&bytes);
    FileSegmentStream::FileSegments segments;
    expectCheck("zero ranges", [&] { segments.read(&stream); });
  }
}

void testNames()
{
  {
    // One file, non-canonical nonzero prefix length for the first name.
    std::vector<uint8_t> bytes = {1, 'a', 0, 1, 0};
    ReadMemoryStream stream(&bytes);
    FileList files;
    expectCheck("first prefix length must be zero", [&] { files.read(&stream); });
  }
  {
    // The second prefix is longer than the complete previous name.
    std::vector<uint8_t> bytes = {2, 'a', 0, 'b', 0, 0, 2, 0, 0};
    ReadMemoryStream stream(&bytes);
    FileList files;
    expectCheck("prefix exceeds previous name", [&] { files.read(&stream); });
  }
  {
    // Enough bytes pass the allocation bound, but none terminates the name.
    std::vector<uint8_t> bytes = {1, 'a', 1, 1, 1};
    ReadMemoryStream stream(&bytes);
    FileList files;
    expectCheck("unterminated file name", [&] { files.read(&stream); });
  }
}

void testValidControls()
{
  {
    std::vector<uint8_t> bytes = {
        2,
        'a', 'l', 'p', 'h', 'a', 0,
        'b', 'e', 't', 'a', 0,
        0, 5,
        0, 0,
    };
    ReadMemoryStream stream(&bytes);
    FileList files;
    files.read(&stream);
    if (files.size() != 2 || files[0].getName() != "alpha" ||
        files[1].getName() != "alphabeta" || stream.remaining() != 0)
      throw std::runtime_error("Valid FileList control failed");
    std::cout << "ok valid FileList prefixes\n";
  }
  {
    FileSegmentStream::FileSegments source;
    source.stream_idx_ = 0;
    source.base_offset_ = 0;
    source.ranges_ = {{0, 3}, {3, 2}};
    source.calculateTotalSize();
    std::vector<uint8_t> bytes;
    WriteVectorStream output(&bytes);
    source.write(&output);
    ReadMemoryStream input(&bytes);
    FileSegmentStream::FileSegments restored;
    restored.read(&input);
    restored.calculateTotalSize();
    if (restored.total_size_ != 5 || restored.ranges_.size() != 2 ||
        restored.ranges_[1].offset_ != 3 || restored.ranges_[1].length_ != 2 ||
        input.remaining() != 0)
      throw std::runtime_error("Valid FileSegments control failed");
    std::cout << "ok valid FileSegments roundtrip\n";
  }
}

} // namespace

int main()
{
  testHostileCounts();
  testNames();
  testValidControls();
  std::cout << "PASS: parser security and valid-control tests\n";
  return 0;
}
