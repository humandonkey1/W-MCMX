#ifndef MCMX_WASM_H_
#define MCMX_WASM_H_

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Values match CompLevel in core/Archive.hpp and the original CLI letters. */
enum McmxCompressionLevel {
  MCMX_LEVEL_STORE = 0,
  MCMX_LEVEL_ZIP = 1,    /* -z: super turbo */
  MCMX_LEVEL_TURBO = 2,  /* -t */
  MCMX_LEVEL_FAST = 3,   /* -f */
  MCMX_LEVEL_MID = 4,    /* -m */
  MCMX_LEVEL_HIGH = 5,   /* -h */
  MCMX_LEVEL_MAX = 6,    /* -x */
  MCMX_LEVEL_SIMPLE = 7  /* -s */
};

enum McmxStatus {
  MCMX_OK = 0,
  MCMX_ERROR_ARGUMENT = 1,
  MCMX_ERROR_FORMAT = 2,
  MCMX_ERROR_LIMIT = 3,
  MCMX_ERROR_RUNTIME = 4,
  MCMX_ERROR_MEMORY = 5
};

#define MCMX_ABI_VERSION 1u
#define MCMX_FORMAT_VERSION 85u
#define MCMX_MEMORY_AUTO (-1)

/*
 * Compress one memory buffer into an MCMX 0.85 single-file archive.
 *
 * memory_level is 0..9 on wasm32, or MCMX_MEMORY_AUTO (-1), subject to the
 * portable working-set budget; an excessive request returns
 * MCMX_ERROR_MEMORY before large allocations. The output is allocated with
 * malloc and remains owned by the caller. Release it with mcmx_free_buffer.
 * On success, mcmx_last_filename() returns the safe base name stored in the
 * archive.
 */
int mcmx_compress(const uint8_t *input, size_t input_size,
                  const char *filename, int compression_level, int memory_level,
                  uint8_t **output, size_t *output_size);

/*
 * Decompress one single-file MCMX 0.85 archive from memory.
 * max_output_size is a hard decompression-bomb limit. Multi-file archives
 * are rejected by this memory API. The output ownership rules are the same
 * as for mcmx_compress. mcmx_last_filename() returns the archived base name.
 */
int mcmx_decompress(const uint8_t *input, size_t input_size,
                    size_t max_output_size,
                    uint8_t **output, size_t *output_size);

/* Release a buffer returned by mcmx_compress or mcmx_decompress. */
void mcmx_free_buffer(uint8_t *buffer);

/* Strings remain valid until the next API call on the same thread. */
const char *mcmx_last_error(void);
const char *mcmx_last_filename(void);

unsigned mcmx_abi_version(void);
unsigned mcmx_format_version(void);

#ifdef __cplusplus
} /* extern "C" */
#endif

#endif /* MCMX_WASM_H_ */
