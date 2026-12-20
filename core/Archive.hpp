/*	MCMX file compressor

  Copyright (C) 2014, Google Inc.
  Authors: Mathieu Chartier

  LICENSE

    This file is part of the MCMX file compressor.

    MCMX is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    MCMX is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with MCM.  If not, see <http://www.gnu.org/licenses/>.
*/

#ifndef ARCHIVE_HPP_
#define ARCHIVE_HPP_

#include <thread>

#include "CM.hpp"
#include "Compressor.hpp"
#include "File.hpp"
#include "Stream.hpp"
#include "Util.hpp"

// Force filter
enum FilterType
{
  kFilterTypeNone,
  kFilterTypeDict,
  kFilterTypeX86,
  kFilterTypeAuto,
  kFilterTypeCount,
};

enum CompLevel
{
  kCompLevelStore,
  kCompLevelZip, // CM<2> super-turbo
  kCompLevelTurbo,
  kCompLevelFast,
  kCompLevelMid,
  kCompLevelHigh,
  kCompLevelMax,
  kCompLevelSimple,
};
std::ostream &operator<<(std::ostream &os, CompLevel comp_level);

enum LZPType
{
  kLZPTypeAuto,
  kLZPTypeEnable,
  kLZPTypeDisable,
};

class CompressionOptions
{
public:
  static const size_t kDefaultMemUsage = 6;
  static const CompLevel kDefaultLevel = kCompLevelMid;
  static const FilterType kDefaultFilter = kFilterTypeAuto;
  static const LZPType kDefaultLZPType = kLZPTypeAuto;

public:
  size_t mem_usage_ = kDefaultMemUsage;
  CompLevel comp_level_ = kDefaultLevel;
  FilterType filter_type_ = kDefaultFilter;
  LZPType lzp_type_ = kDefaultLZPType;
  std::string dict_file_;
  std::string out_dict_file_;
};

// File headers are stored in a list of blocks spread out through data.
class Archive
{
public:
  class Header
  {
  public:
    static const size_t kCurMajorVersion = 0;
    static const size_t kCurMinorVersion = 85;
    static const size_t kMagicStringLength = 10;

    static const char *getMagic()
    {
      return "MCMARCHIVE";
    }
    Header();
    void read(Stream *stream);
    void write(Stream *stream);
    bool isArchive() const;
    bool isSameVersion() const;
    uint16_t majorVersion() const
    {
      return major_version_;
    }
    uint16_t minorVersion() const
    {
      return minor_version_;
    }

  private:
    char magic_[10]; // MCMARCHIVE
    uint16_t major_version_ = kCurMajorVersion;
    uint16_t minor_version_ = kCurMinorVersion;
  };

  class Algorithm
  {
  public:
    Algorithm() {}
    Algorithm(const CompressionOptions &options, Detector::Profile profile);
    Algorithm(Stream *stream);
    // Freq is the approximate distribution of input frequencies for the compressor.
    Compressor *CreateCompressor(const FrequencyCounter<256> &freq);
    void read(Stream *stream);
    void write(Stream *stream);
    Filter *createFilter(Stream *stream, Analyzer *analyzer, Archive &archive, size_t opt_var = 0,
                         const Dict::CodeWordSet *prebuilt_code_words = nullptr);
    Detector::Profile profile() const
    {
      return profile_;
    }
    // Encoder-side fallback for data which is very likely incompressible.
    // Store and filter=None are already part of the 0.85 bitstream, so the
    // decoder needs no new algorithm or version.
    void useStoreFallback()
    {
      algorithm_ = Compressor::kTypeStore;
      lzp_enabled_ = false;
      filter_ = kFilterTypeNone;
    }
    void useNoFilterFallback()
    {
      filter_ = kFilterTypeNone;
    }
    // Conservative working-set estimate used by the wasm32 API to reject
    // impossible allocations before the OS kills the host process.
    uint64_t estimatedMemoryUsage() const;

  private:
    uint8_t mem_usage_;
    Compressor::Type algorithm_;
    bool lzp_enabled_;
    FilterType filter_;
    Detector::Profile profile_;
  };

  class SolidBlock
  {
  public:
    Algorithm algorithm_;
    std::vector<FileSegmentStream::FileSegments> segments_;
    // Not stored, obtianed from segments.
    uint64_t total_size_ = 0u;

    SolidBlock() = default;
    SolidBlock(const Algorithm &algorithm) : algorithm_(algorithm) {}
    void write(Stream *stream);
    void read(Stream *stream);
  };

  class Blocks : public std::vector<std::unique_ptr<SolidBlock>>
  {
  public:
    void write(Stream *stream);
    void read(Stream *stream);
  };

  // Compression.
  Archive(Stream *stream, const CompressionOptions &options);

  // Decompression.
  Archive(Stream *stream);

  // Construct blocks from analyzer.
  void constructBlocks(Analyzer::Blocks *blocks_for_file);

  const Header &getHeader() const
  {
    return header_;
  }

  CompressionOptions &Options()
  {
    return options_;
  }

  bool setOpt(size_t var)
  {
    opt_var_ = var;
    return true;
  }

  bool setOpts(size_t *vars)
  {
    opt_vars_ = vars;
    setOpt(vars[0]);
    return true;
  }

  void writeBlocks();
  void readBlocks();

  // Metadata access used by the memory API to validate archives before
  // allocating output buffers. Call readBlocks() first when reading.
  const FileList &GetFiles() const { return files_; }
  uint64_t GetUncompressedSize() const
  {
    uint64_t total = 0;
    for (const auto &block : blocks_)
    {
      check(UINT64_MAX - total >= block->total_size_);
      total += block->total_size_;
    }
    return total;
  }
  uint64_t GetMaximumEstimatedMemory() const
  {
    uint64_t result = 0;
    for (const auto &block : blocks_)
      result = std::max(result, block->algorithm_.estimatedMemoryUsage());
    return result;
  }
  static uint64_t EstimateMemoryUsage(CompLevel level, size_t memory_level);
  void ValidateSingleFileSegments(uint64_t expected_size) const;

  // Analyze and compress. Returns how many bytes wre compressed.
  uint64_t compress(const std::vector<FileInfo> &in_files);

  // Decompress.
  void decompress(const std::string &out_dir, bool verify = false);

  // List files and info.
  void list();

  size_t *opt_vars_ = nullptr;

  void setNumThreads(size_t n) { num_threads_ = n < 1 ? 1 : n; }
  size_t getNumThreads() const { return num_threads_; }
  void setMaxFilteredBlockSize(uint64_t size) { max_filtered_block_size_ = size; }

private:
  Stream *stream_;
  Header header_;
  CompressionOptions options_;
  size_t opt_var_;
  FileList files_; // File list.
  Blocks blocks_;  // Solid blocks.
  size_t num_threads_ = 1;
  uint64_t max_filtered_block_size_ = UINT64_MAX;

  void init();
  Compressor *createMetaDataCompressor();
};

#endif