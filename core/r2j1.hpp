// R2J1 compact lossless codec — WASM port of the RAW2-J1 candidate.
// Byte-compatible with Python raw2j1.py (WMCX J1 reference). GPL-3.0-or-later.
#ifndef R2J1_HPP_
#define R2J1_HPP_

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace r2j1 {

constexpr size_t kMaxInputSize = 64ull * 1024 * 1024;
constexpr size_t kMaxTransformedSize = 2 * kMaxInputSize + 4;
constexpr size_t kMaxArchiveSize = 65ull * 1024 * 1024;
constexpr size_t kMaxFilenameSize = 65535;
constexpr int kTransformCount = 35;
constexpr int kCodecCount = 7;
constexpr int kProbeCount = 245;
constexpr int kHeaderProbeCount = 140;

enum Status {
  OK = 0,
  ERROR_ARGUMENT = 1,
  ERROR_FORMAT = 2,
  ERROR_LIMIT = 3,
  ERROR_RUNTIME = 4,
  ERROR_MEMORY = 5,
};

struct ProbeRow {
  int probe_index;
  int transform_id;
  int codec_id;
  int codec_group_id;
  int header_probe_id;
  size_t transformed_bytes;
  size_t payload_bytes;
  size_t archive_bytes;
  int status;      // 0 OK, 1 ERROR, 2 ROUNDTRIP_FAIL
  bool selected;
};

struct CompressReport {
  size_t input_bytes;
  size_t archive_bytes;
  int selected_probe_index;   // -1 if none
  int probe_self_decode_calls;
  ProbeRow rows[kProbeCount];
};

// Compress `data` (n bytes) under archived `filename` into an R2J1 archive.
// Runs the full 245-probe grid with per-probe self-verification and selects
// the strictly smallest archive (earliest probe wins ties), exactly like
// Python `compress_bytes`. Returns OK or an error code with message in *error.
int compress(const uint8_t *data, size_t n, const char *filename,
             std::vector<uint8_t> &out, CompressReport *report,
             std::string &error);

// Decompress one R2J1 archive. `max_output_size` is a hard bomb limit
// (0 = default kMaxInputSize). Returns OK or an error code.
int decompress(const uint8_t *archive, size_t n, size_t max_output_size,
               std::vector<uint8_t> &out, std::string &filename,
               std::string &error);

}  // namespace r2j1

#endif  // R2J1_HPP_
