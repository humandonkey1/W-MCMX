#include "mcmx_wasm.h"

#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>
#include <stdexcept>
#include <string>
#include <vector>

#include <sys/stat.h>
#include <unistd.h>

#include "Archive.hpp"
#include "File.hpp"

namespace
{

constexpr uint64_t kMaxWasmFileSize = 0x7fffffffULL; // signed off_t on wasm32
// Leave room for the JS copies, MEMFS and the browser/Node host. In
// particular, do not let level 9 touch several GiB before calloc fails.
constexpr uint64_t kPortableCodecMemoryBudget = 1024ULL * 1024 * 1024;

thread_local std::string g_last_error;
thread_local std::string g_last_filename;
uint32_t g_temp_counter = 0;

class ApiError : public std::runtime_error
{
public:
  ApiError(int code, const std::string &message)
      : std::runtime_error(message), code_(code)
  {
  }

  int code() const { return code_; }

private:
  int code_;
};

[[noreturn]] void fail(int code, const std::string &message)
{
  throw ApiError(code, message);
}

std::string errnoMessage(const std::string &operation, int error)
{
  return operation + ": " + std::strerror(error);
}

std::string safeBaseName(const char *filename)
{
  std::string name = filename == nullptr ? "input.bin" : filename;
  const size_t slash = name.find_last_of("/\\");
  if (slash != std::string::npos)
    name = name.substr(slash + 1);

  for (char &c : name)
  {
    const unsigned char u = static_cast<unsigned char>(c);
    if (u < 32 || u == 127 || c == '/' || c == '\\')
      c = '_';
  }
  if (name.empty() || name == "." || name == "..")
    name = "input.bin";
  // Leave room for the temporary directory and a NUL in MEMFS paths.
  if (name.size() > 200)
    name = name.substr(0, 200);
  return name;
}

class TempDirectory
{
public:
  TempDirectory()
  {
    for (unsigned attempt = 0; attempt < 1000; ++attempt)
    {
      path_ = "/tmp/mcmx-wasm-" + std::to_string(++g_temp_counter);
      if (::mkdir(path_.c_str(), 0700) == 0)
        return;
      if (errno != EEXIST)
        fail(MCMX_ERROR_RUNTIME, errnoMessage("mkdir " + path_, errno));
    }
    fail(MCMX_ERROR_RUNTIME, "Could not allocate a temporary MEMFS directory");
  }

  ~TempDirectory()
  {
    for (const std::string &file : files_)
      std::remove(file.c_str());
    if (!path_.empty())
      ::rmdir(path_.c_str());
  }

  std::string addFile(const std::string &name)
  {
    const std::string path = path_ + "/" + name;
    files_.push_back(path);
    return path;
  }

private:
  std::string path_;
  std::vector<std::string> files_;
};

void writeFile(const std::string &path, const uint8_t *data, size_t size)
{
  FILE *file = std::fopen(path.c_str(), "wb");
  if (file == nullptr)
    fail(MCMX_ERROR_RUNTIME, errnoMessage("fopen " + path, errno));

  bool ok = true;
  if (size != 0)
  {
    if (data == nullptr)
      ok = false;
    else
      ok = std::fwrite(data, 1, size, file) == size;
  }
  const int write_error = errno;
  if (std::fclose(file) != 0)
    ok = false;
  if (!ok)
    fail(MCMX_ERROR_RUNTIME, errnoMessage("write " + path, write_error));
}

std::vector<uint8_t> readFile(const std::string &path)
{
  File file;
  const int error = file.open(path, std::ios_base::in | std::ios_base::binary);
  if (error != 0)
    fail(MCMX_ERROR_RUNTIME, errnoMessage("open " + path, error));

  const uint64_t length = file.length();
  if (length > kMaxWasmFileSize || length > static_cast<uint64_t>(SIZE_MAX))
    fail(MCMX_ERROR_LIMIT, "File is too large for the wasm32 memory API: " + path);

  std::vector<uint8_t> result(static_cast<size_t>(length));
  if (!result.empty())
  {
    const size_t count = file.read(result.data(), result.size());
    if (count != result.size())
      fail(MCMX_ERROR_RUNTIME, "Short read from " + path);
  }
  return result;
}

int copyToCaller(const std::vector<uint8_t> &input, uint8_t **output, size_t *output_size)
{
  if (input.empty())
  {
    *output = nullptr;
    *output_size = 0;
    return MCMX_OK;
  }

  uint8_t *copy = static_cast<uint8_t *>(std::malloc(input.size()));
  if (copy == nullptr)
    fail(MCMX_ERROR_MEMORY, "Could not allocate the output buffer");
  std::memcpy(copy, input.data(), input.size());
  *output = copy;
  *output_size = input.size();
  return MCMX_OK;
}

void checkCodecMemory(uint64_t required, const char *operation)
{
  if (required <= kPortableCodecMemoryBudget)
    return;
  const std::string estimate = required == UINT64_MAX
                                   ? "an unsupported algorithm or memory level"
                                   : "approximately " + std::to_string(required / (1024 * 1024)) + " MiB";
  fail(MCMX_ERROR_MEMORY,
       std::string(operation) + " needs " + estimate +
           "; the portable wasm32 budget is 1024 MiB. Use a lower memory level.");
}

unsigned autoMemoryLevel(size_t input_size)
{
  if (input_size == 0)
    return 0;

  // Same estimate as MCMX's native auto-selection. Auto mode is capped at
  // level 6 in the browser-oriented API; higher explicit levels are subject
  // to checkCodecMemory's portable working-set budget.
  auto estimatedRam = [](unsigned level) -> uint64_t {
    return (uint64_t(2 * 1024 * 1024) << level) +
           (uint64_t(1024 * 1024 / 4) << level) * 2 +
           (uint64_t(1024 * 1024 / 4) << level) +
           (uint64_t(0x100) << (4 + level)) * 16;
  };

  const uint64_t target = static_cast<uint64_t>(static_cast<double>(input_size) * 2.9);
  unsigned best = 0;
  for (unsigned level = 0; level <= 6; ++level)
  {
    if (estimatedRam(level) <= target)
      best = level;
    else
      break;
  }
  return best;
}

void validateCommon(const uint8_t *input, size_t input_size,
                    uint8_t **output, size_t *output_size)
{
  if (output == nullptr || output_size == nullptr)
    fail(MCMX_ERROR_ARGUMENT, "output and output_size must not be null");
  *output = nullptr;
  *output_size = 0;
  if (input == nullptr && input_size != 0)
    fail(MCMX_ERROR_ARGUMENT, "input must not be null when input_size is non-zero");
  if (static_cast<uint64_t>(input_size) > kMaxWasmFileSize)
    fail(MCMX_ERROR_LIMIT, "Input exceeds the 2 GiB wasm32 file limit");
}

int handleException(const std::exception &error)
{
  g_last_error = error.what();
  return MCMX_ERROR_RUNTIME;
}

} // namespace

extern "C"
{

int mcmx_compress(const uint8_t *input, size_t input_size,
                  const char *filename, int compression_level, int memory_level,
                  uint8_t **output, size_t *output_size)
{
  g_last_error.clear();
  g_last_filename.clear();
  try
  {
    validateCommon(input, input_size, output, output_size);
    if (compression_level < MCMX_LEVEL_STORE || compression_level > MCMX_LEVEL_SIMPLE)
      fail(MCMX_ERROR_ARGUMENT, "Unknown compression level");
    if (memory_level != MCMX_MEMORY_AUTO && (memory_level < 0 || memory_level > 9))
      fail(MCMX_ERROR_ARGUMENT, "memory_level must be -1 (auto) or 0..9 on wasm32");

    const std::string archived_name = safeBaseName(filename);
    CompressionOptions options;
    options.comp_level_ = static_cast<CompLevel>(compression_level);
    options.mem_usage_ = memory_level == MCMX_MEMORY_AUTO
                             ? autoMemoryLevel(input_size)
                             : static_cast<size_t>(memory_level);
    checkCodecMemory(Archive::EstimateMemoryUsage(options.comp_level_, options.mem_usage_),
                     "Compression");

    TempDirectory temp;
    const std::string input_path = temp.addFile(archived_name);
    const std::string archive_path = temp.addFile("archive.mcmx");
    writeFile(input_path, input, input_size);

    File output_file;
    const int open_error = output_file.open(archive_path, std::ios_base::out | std::ios_base::binary);
    if (open_error != 0)
      fail(MCMX_ERROR_RUNTIME, errnoMessage("open " + archive_path, open_error));

    const std::vector<FileInfo> files{FileInfo(input_path)};
    {
      Archive archive(&output_file, options);
      archive.setNumThreads(1); // Portable WASM build: no pthread requirement.
      archive.compress(files);
    }
    output_file.close();

    const std::vector<uint8_t> result = readFile(archive_path);
    g_last_filename = archived_name;
    return copyToCaller(result, output, output_size);
  }
  catch (const ApiError &error)
  {
    g_last_error = error.what();
    return error.code();
  }
  catch (const std::bad_alloc &)
  {
    g_last_error = "Not enough WASM memory for this file and memory level";
    return MCMX_ERROR_MEMORY;
  }
  catch (const std::exception &error)
  {
    return handleException(error);
  }
  catch (...)
  {
    g_last_error = "Unknown native exception during compression";
    return MCMX_ERROR_RUNTIME;
  }
}

int mcmx_decompress(const uint8_t *input, size_t input_size,
                    size_t max_output_size,
                    uint8_t **output, size_t *output_size)
{
  g_last_error.clear();
  g_last_filename.clear();
  try
  {
    validateCommon(input, input_size, output, output_size);
    if (input_size < Archive::Header::kMagicStringLength + 4)
      fail(MCMX_ERROR_FORMAT, "Truncated MCMX header");
    if (input == nullptr || std::memcmp(input, Archive::Header::getMagic(), Archive::Header::kMagicStringLength) != 0)
      fail(MCMX_ERROR_FORMAT, "Not an MCMX archive (bad magic)");

    TempDirectory temp;
    const std::string archive_path = temp.addFile("input.mcmx");
    const std::string output_path = temp.addFile("output.bin");
    writeFile(archive_path, input, input_size);

    File input_file;
    const int open_error = input_file.open(archive_path, std::ios_base::in | std::ios_base::binary);
    if (open_error != 0)
      fail(MCMX_ERROR_RUNTIME, errnoMessage("open " + archive_path, open_error));

    Archive archive(&input_file);
    if (!archive.getHeader().isArchive())
      fail(MCMX_ERROR_FORMAT, "Not an MCMX archive");
    if (!archive.getHeader().isSameVersion())
      fail(MCMX_ERROR_FORMAT, "Unsupported MCMX version; this port reads format 0.85");

    archive.readBlocks();
    const FileList &files = archive.GetFiles();
    if (files.size() != 1 || files[0].isDir())
      fail(MCMX_ERROR_FORMAT, "The memory API supports single-file archives only");

    const std::string original_name = safeBaseName(files[0].getName().c_str());
    const uint64_t expected_size = archive.GetUncompressedSize();
    archive.ValidateSingleFileSegments(expected_size);
    if (expected_size > static_cast<uint64_t>(max_output_size))
      fail(MCMX_ERROR_LIMIT, "Archive exceeds max_output_size");
    if (expected_size > kMaxWasmFileSize || expected_size > static_cast<uint64_t>(SIZE_MAX))
      fail(MCMX_ERROR_LIMIT, "Output is too large for wasm32");
    checkCodecMemory(archive.GetMaximumEstimatedMemory(), "Decompression");

    archive.setNumThreads(1);
    archive.setMaxFilteredBlockSize(kPortableCodecMemoryBudget);
    archive.decompress(output_path);
    input_file.close();

    const std::vector<uint8_t> result = readFile(output_path);
    if (result.size() != expected_size)
      fail(MCMX_ERROR_RUNTIME, "Decompressed size does not match archive metadata");

    g_last_filename = original_name;
    return copyToCaller(result, output, output_size);
  }
  catch (const ApiError &error)
  {
    g_last_error = error.what();
    return error.code();
  }
  catch (const std::bad_alloc &)
  {
    g_last_error = "Not enough WASM memory to decompress this archive";
    return MCMX_ERROR_MEMORY;
  }
  catch (const std::exception &error)
  {
    return handleException(error);
  }
  catch (...)
  {
    g_last_error = "Unknown native exception during decompression";
    return MCMX_ERROR_RUNTIME;
  }
}

void mcmx_free_buffer(uint8_t *buffer)
{
  std::free(buffer);
}

const char *mcmx_last_error(void)
{
  return g_last_error.c_str();
}

const char *mcmx_last_filename(void)
{
  return g_last_filename.c_str();
}

unsigned mcmx_abi_version(void)
{
  return MCMX_ABI_VERSION;
}

unsigned mcmx_format_version(void)
{
  return MCMX_FORMAT_VERSION;
}

} // extern "C"
