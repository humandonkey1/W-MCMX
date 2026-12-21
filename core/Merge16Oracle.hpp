#ifndef MERGE16_ORACLE_HPP_
#define MERGE16_ORACLE_HPP_

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "Archive.hpp"

// One actual whole-archive encode. This record is diagnostic only and is never
// serialized into the selected MCMX archive.
struct Merge16ProbeRecord
{
  size_t index = 0;
  std::string name;
  CompLevel comp_level = kCompLevelStore;
  size_t mem_usage = 0;
  uint64_t input_bytes = 0;
  size_t archive_bytes = 0;
  bool ok = false;
  bool selected = false;
  std::string error;
};

struct Merge16OracleResult
{
  std::vector<uint8_t> archive;
  std::vector<Merge16ProbeRecord> probes;
  size_t selected_probe = 0;
  uint64_t input_bytes = 0;
};

// Merge16: run the frozen compatible whole-archive oracle. Candidate zero is
// the unchanged Merge6 option path. Later candidates are considered only when
// strictly smaller, so ties retain the earlier archive. All probes use one
// thread. A0 failure is fatal; later probe failures are recorded and skipped.
Merge16OracleResult CompressMerge16(
    const std::vector<FileInfo> &files,
    const CompressionOptions &options,
    uint64_t memory_budget = UINT64_MAX);

#endif
