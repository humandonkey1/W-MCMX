#ifndef MCMX_WASM_H_
#define MCMX_WASM_H_

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ABI-compatible with mcmx-wasm 0.85 (same entry points and semantics);
 * the codec behind it is the WMCX J1 R2J1 grid. Levels/memory parameters are
 * accepted for API compatibility but ignored: R2J1 uses its fixed
 * pre-registered 35x7 probe grid. */
enum McmxStatus {
  MCMX_OK = 0,
  MCMX_ERROR_ARGUMENT = 1,
  MCMX_ERROR_FORMAT = 2,
  MCMX_ERROR_LIMIT = 3,
  MCMX_ERROR_RUNTIME = 4,
  MCMX_ERROR_MEMORY = 5
};

#define MCMX_ABI_VERSION 1u
#define MCMX_FORMAT_VERSION 90u /* R2J1 */
#define MCMX_MEMORY_AUTO (-1)

int mcmx_compress(const uint8_t *input, size_t input_size,
                  const char *filename, int compression_level, int memory_level,
                  uint8_t **output, size_t *output_size);

int mcmx_decompress(const uint8_t *input, size_t input_size,
                    size_t max_output_size,
                    uint8_t **output, size_t *output_size);

void mcmx_free_buffer(uint8_t *buffer);

const char *mcmx_last_error(void);
const char *mcmx_last_filename(void);

unsigned mcmx_abi_version(void);
unsigned mcmx_format_version(void);

#ifdef __cplusplus
}
#endif

#endif /* MCMX_WASM_H_ */
