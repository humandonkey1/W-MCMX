// r2j1cli — native test driver for the R2J1 WASM-port core.
// Usage:
//   r2j1cli c <input> <archive> <filename> [--report <report.json>]
//   r2j1cli d <archive> <output> [--name-out <name.txt>]
//   r2j1cli selftest
#include "r2j1.hpp"

#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

namespace {

std::vector<uint8_t> read_all(const char *path) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { std::fprintf(stderr, "cannot open %s\n", path); std::exit(2); }
  return std::vector<uint8_t>((std::istreambuf_iterator<char>(in)),
                              std::istreambuf_iterator<char>());
}

void write_all(const char *path, const std::vector<uint8_t> &data) {
  std::ofstream out(path, std::ios::binary);
  if (!out) { std::fprintf(stderr, "cannot write %s\n", path); std::exit(2); }
  out.write(reinterpret_cast<const char *>(data.data()),
            std::streamsize(data.size()));
}

void write_report(const char *path, const r2j1::CompressReport &r,
                  const std::string &error) {
  std::ofstream out(path);
  out << "{\"status\":\"" << (r.selected_probe_index >= 0 ? "OK" : "ERROR")
      << "\",\"inputBytes\":" << r.input_bytes
      << ",\"archiveBytes\":" << r.archive_bytes
      << ",\"selectedProbeIndex\":" << r.selected_probe_index
      << ",\"probeSelfDecodeCalls\":" << r.probe_self_decode_calls
      << ",\"error\":\"" << error << "\",\"probeRows\":[";
  for (int i = 0; i < r2j1::kProbeCount; i++) {
    const r2j1::ProbeRow &row = r.rows[i];
    if (i) out << ',';
    out << "{\"probeIndex\":" << row.probe_index
        << ",\"transformId\":" << row.transform_id
        << ",\"codecId\":" << row.codec_id
        << ",\"headerProbeId\":" << row.header_probe_id
        << ",\"transformedBytes\":" << row.transformed_bytes
        << ",\"payloadBytes\":" << row.payload_bytes
        << ",\"archiveBytes\":" << row.archive_bytes
        << ",\"status\":" << row.status
        << ",\"selected\":" << (row.selected ? "true" : "false") << '}';
  }
  out << "]}\n";
}

int selftest() {
  struct Vector { std::vector<uint8_t> in; int transform; std::vector<uint8_t> out; };
  std::vector<uint8_t> data, out;
  std::string name, error;
  // Roundtrip grid over known vectors.
  const uint8_t samples[][9] = {
      {0x02, 0x02, 0x01}, {0x01, 0x02, 0x03}, {0x01, 0x02, 0x03, 0x04, 0x05},
      {0x02, 0x00, 0x01, 0x00}, {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00},
  };
  const size_t sizes[] = {3, 3, 5, 4, 8};
  int failures = 0;
  for (int t = 0; t < r2j1::kTransformCount; t++) {
    for (size_t s = 0; s < sizeof(sizes) / sizeof(sizes[0]); s++) {
      std::vector<uint8_t> archive;
      r2j1::CompressReport report;
      int rc = r2j1::compress(samples[s], sizes[s], "input.bin", archive,
                              &report, error);
      if (rc != r2j1::OK) { failures++; continue; }
      std::vector<uint8_t> decoded;
      std::string fname;
      rc = r2j1::decompress(archive.data(), archive.size(), 0, decoded, fname, error);
      if (rc != r2j1::OK || decoded.size() != sizes[s] ||
          std::memcmp(decoded.data(), samples[s], sizes[s]) != 0 ||
          fname != "input.bin") {
        failures++;
        std::fprintf(stderr, "roundtrip fail t=%d s=%zu\n", t, s);
      }
      (void)t;
    }
  }
  std::printf("R2J1_CLI_SELFTEST %s failures=%d\n", failures ? "FAIL" : "PASS",
              failures);
  return failures ? 1 : 0;
}

}  // namespace

int main(int argc, char **argv) {
  if (argc >= 2 && std::strcmp(argv[1], "selftest") == 0) return selftest();
  if (argc >= 5 && std::strcmp(argv[1], "c") == 0) {
    std::vector<uint8_t> input = read_all(argv[2]);
    std::vector<uint8_t> archive;
    r2j1::CompressReport report;
    std::string error;
    int rc = r2j1::compress(input.data(), input.size(), argv[4], archive,
                            &report, error);
    if (rc == r2j1::OK) write_all(argv[3], archive);
    for (int i = 5; i + 1 < argc; i++)
      if (std::strcmp(argv[i], "--report") == 0) write_report(argv[i + 1], report, error);
    if (rc != r2j1::OK) { std::fprintf(stderr, "compress error: %s\n", error.c_str()); return 1; }
    return 0;
  }
  if (argc >= 4 && std::strcmp(argv[1], "d") == 0) {
    std::vector<uint8_t> archive = read_all(argv[2]);
    std::vector<uint8_t> out;
    std::string name, error;
    int rc = r2j1::decompress(archive.data(), archive.size(), 0, out, name, error);
    if (rc != r2j1::OK) { std::fprintf(stderr, "decompress error: %s\n", error.c_str()); return 1; }
    write_all(argv[3], out);
    for (int i = 4; i + 1 < argc; i++)
      if (std::strcmp(argv[i], "--name-out") == 0) {
        std::ofstream f(argv[i + 1]);
        f << name;
      }
    return 0;
  }
  std::fprintf(stderr, "usage: r2j1cli c|d|selftest ...\n");
  return 2;
}
