#include "Merge16Oracle.hpp"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <utility>

namespace
{

// A seekable in-memory archive stream. Archive compression writes placeholders
// and seeks back to fix them up, so WriteVectorStream is not sufficient.
class SeekableVectorStream final : public Stream
{
public:
  int get() override
  {
    if (pos_ >= data_.size())
      return EOF;
    return data_[static_cast<size_t>(pos_++)];
  }

  void put(int c) override
  {
    if (pos_ > data_.size())
      throw std::runtime_error("Merge16 stream position beyond end");
    if (pos_ == data_.size())
      data_.push_back(static_cast<uint8_t>(c));
    else
      data_[static_cast<size_t>(pos_)] = static_cast<uint8_t>(c);
    ++pos_;
  }

  size_t read(uint8_t *buffer, size_t count) override
  {
    if (pos_ >= data_.size() || count == 0)
      return 0;
    const size_t available = data_.size() - static_cast<size_t>(pos_);
    const size_t actual = std::min(count, available);
    std::memcpy(buffer, data_.data() + static_cast<size_t>(pos_), actual);
    pos_ += actual;
    return actual;
  }

  void write(const uint8_t *buffer, size_t count) override
  {
    if (pos_ > data_.size() || count > data_.max_size() - static_cast<size_t>(pos_))
      throw std::length_error("Merge16 archive exceeds vector capacity");
    const size_t end = static_cast<size_t>(pos_) + count;
    if (end > data_.size())
      data_.resize(end);
    if (count != 0)
      std::memcpy(data_.data() + static_cast<size_t>(pos_), buffer, count);
    pos_ = end;
  }

  void seek(uint64_t pos) override
  {
    if (pos > data_.size())
      throw std::out_of_range("Merge16 archive seek beyond end");
    pos_ = static_cast<size_t>(pos);
  }

  uint64_t tell() const override
  {
    return pos_;
  }

  uint64_t remaining() override
  {
    return data_.size() - static_cast<size_t>(pos_);
  }

  std::vector<uint8_t> take()
  {
    return std::move(data_);
  }

private:
  std::vector<uint8_t> data_;
  size_t pos_ = 0;
};

struct ProbeSpec
{
  const char *name;
  CompLevel level;
  bool force_memory_zero;
};

// This order is part of the frozen candidate definition. A0's level and memory
// are ignored: its complete CompressionOptions are copied unchanged.
const ProbeSpec kProbeSpecs[] = {
    {"A0-merge6-options", kCompLevelMid, false},
    {"A1-store", kCompLevelStore, false},
    {"A2-zip-m0", kCompLevelZip, true},
    {"A3-turbo-m0", kCompLevelTurbo, true},
    {"A4-fast-m0", kCompLevelFast, true},
    {"A5-mid-m0", kCompLevelMid, true},
    {"A6-simple-m0", kCompLevelSimple, true},
    {"A7-high-m0", kCompLevelHigh, true},
    {"A8-max-m0", kCompLevelMax, true},
};

} // namespace

Merge16OracleResult CompressMerge16(
    const std::vector<FileInfo> &files,
    const CompressionOptions &options,
    uint64_t memory_budget)
{
  Merge16OracleResult result;
  result.probes.reserve(sizeof(kProbeSpecs) / sizeof(kProbeSpecs[0]));
  std::vector<uint8_t> best;

  for (size_t index = 0; index < sizeof(kProbeSpecs) / sizeof(kProbeSpecs[0]); ++index)
  {
    const ProbeSpec &spec = kProbeSpecs[index];
    CompressionOptions probe_options = options;
    if (index != 0)
    {
      probe_options.comp_level_ = spec.level;
      if (spec.force_memory_zero)
        probe_options.mem_usage_ = 0;
    }

    Merge16ProbeRecord record;
    record.index = index;
    record.name = spec.name;
    record.comp_level = probe_options.comp_level_;
    record.mem_usage = probe_options.mem_usage_;

    try
    {
      const uint64_t estimate = Archive::EstimateMemoryUsage(
          probe_options.comp_level_, probe_options.mem_usage_);
      if (estimate > memory_budget)
        throw std::runtime_error("probe exceeds the frozen memory budget");

      SeekableVectorStream output;
      uint64_t input_bytes = 0;
      {
        Archive archive(&output, probe_options);
        archive.setNumThreads(1);
        input_bytes = archive.compress(files);
      }
      std::vector<uint8_t> candidate = output.take();
      if (candidate.empty())
        throw std::runtime_error("probe produced an empty archive");
      if (index == 0)
        result.input_bytes = input_bytes;
      else if (input_bytes != result.input_bytes)
        throw std::runtime_error("probe input byte count differs from A0");

      record.input_bytes = input_bytes;
      record.archive_bytes = candidate.size();
      record.ok = true;
      if (best.empty() || candidate.size() < best.size())
      {
        best = std::move(candidate);
        result.selected_probe = index;
      }
    }
    catch (const std::exception &error)
    {
      record.error = error.what();
    }
    catch (...)
    {
      record.error = "unknown non-standard exception";
    }

    result.probes.push_back(std::move(record));
    if (index == 0 && !result.probes.back().ok)
      throw std::runtime_error("Merge16 A0 baseline failed: " + result.probes.back().error);
  }

  if (best.empty())
    throw std::runtime_error("Merge16 produced no archive");
  result.archive = std::move(best);
  for (auto &probe : result.probes)
    probe.selected = probe.ok && probe.index == result.selected_probe;
  return result;
}
