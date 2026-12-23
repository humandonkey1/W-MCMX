// WASM/native ABI layer for the R2J1 codec (WMCX J1). GPL-3.0-or-later.
#include "mcmx_wasm.h"

#include <cstdlib>
#include <cstring>
#include <new>
#include <string>
#include <vector>

#include "r2j1.hpp"

namespace {

thread_local std::string g_last_error;
thread_local std::string g_last_filename;

int copy_to_caller(const std::vector<uint8_t> &result, uint8_t **output,
                   size_t *output_size) {
  if (output == nullptr || output_size == nullptr) return MCMX_ERROR_ARGUMENT;
  *output = nullptr;
  *output_size = 0;
  uint8_t *buffer = static_cast<uint8_t *>(std::malloc(result.size() ? result.size() : 1));
  if (buffer == nullptr) {
    g_last_error = "allocation failed";
    return MCMX_ERROR_MEMORY;
  }
  if (!result.empty()) std::memcpy(buffer, result.data(), result.size());
  *output = buffer;
  *output_size = result.size();
  return MCMX_OK;
}

}  // namespace

extern "C" {

int mcmx_compress(const uint8_t *input, size_t input_size,
                  const char *filename, int compression_level, int memory_level,
                  uint8_t **output, size_t *output_size) {
  g_last_error.clear();
  g_last_filename.clear();
  if (output == nullptr || output_size == nullptr) return MCMX_ERROR_ARGUMENT;
  *output = nullptr;
  *output_size = 0;
  if (compression_level < 0 || compression_level > 7) {
    g_last_error = "Unknown compression level";
    return MCMX_ERROR_ARGUMENT;
  }
  if (memory_level != MCMX_MEMORY_AUTO && (memory_level < 0 || memory_level > 9)) {
    g_last_error = "memory_level must be -1 (auto) or 0..9";
    return MCMX_ERROR_ARGUMENT;
  }
  std::vector<uint8_t> archive;
  std::string error;
  int rc = r2j1::compress(input, input_size,
                          filename ? filename : "input.bin", archive,
                          nullptr, error);
  if (rc != r2j1::OK) {
    g_last_error = error;
    return rc;
  }
  g_last_filename = filename ? filename : "input.bin";
  return copy_to_caller(archive, output, output_size);
}

int mcmx_decompress(const uint8_t *input, size_t input_size,
                    size_t max_output_size, uint8_t **output,
                    size_t *output_size) {
  g_last_error.clear();
  g_last_filename.clear();
  if (output == nullptr || output_size == nullptr) return MCMX_ERROR_ARGUMENT;
  *output = nullptr;
  *output_size = 0;
  std::vector<uint8_t> data;
  std::string name, error;
  int rc = r2j1::decompress(input, input_size, max_output_size, data, name, error);
  if (rc != r2j1::OK) {
    g_last_error = error;
    return rc;
  }
  g_last_filename = name;
  return copy_to_caller(data, output, output_size);
}

void mcmx_free_buffer(uint8_t *buffer) { std::free(buffer); }

const char *mcmx_last_error(void) { return g_last_error.c_str(); }
const char *mcmx_last_filename(void) { return g_last_filename.c_str(); }

unsigned mcmx_abi_version(void) { return MCMX_ABI_VERSION; }
unsigned mcmx_format_version(void) { return MCMX_FORMAT_VERSION; }

}  // extern "C"
