#!/usr/bin/env bash
# Build the R2J1 (WMCX J1) codec to WebAssembly with emscripten, compiling the
# exact third-party payload libraries Python's stdlib links (zlib 1.3.1,
# bzip2 1.0.8, xz/liblzma 5.8.1) for byte-identical archives.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v em++ >/dev/null 2>&1; then
  if [[ -n "${EMSDK:-}" && -f "$EMSDK/emsdk_env.sh" ]]; then
    source "$EMSDK/emsdk_env.sh" >/dev/null
  elif [[ -f /var/tmp/emsdk/emsdk_env.sh ]]; then
    source /var/tmp/emsdk/emsdk_env.sh >/dev/null
  fi
fi
if ! command -v em++ >/dev/null 2>&1; then
  echo "emsdk not found (see mcmx-wasm/scripts/build-wasm.sh)" >&2
  exit 1
fi

TP=core/third_party
for lib in bzip2-1.0.8 xz-5.8.1 zlib-1.3.1; do
  if [[ ! -d "$TP/$lib" ]]; then tar xzf "$TP/$lib.tar.gz" -C "$TP"; fi
done

mkdir -p build/wasm-obj dist

# --- zlib 1.3.1 ---
ZLIB_OBJS=()
for src in "$TP"/zlib-1.3.1/{adler32,compress,crc32,deflate,infback,inffast,inflate,inftrees,trees,uncompr,zutil}.c; do
  obj="build/wasm-obj/zlib_$(basename "$src" .c).o"
  emcc -std=c11 -O2 -w -c "$src" -o "$obj" -I"$TP/zlib-1.3.1"
  ZLIB_OBJS+=("$obj")
done

# --- bzip2 1.0.8 ---
BZ2_OBJS=()
for src in "$TP"/bzip2-1.0.8/{blocksort,huffman,crctable,randtable,compress,decompress,bzlib}.c; do
  obj="build/wasm-obj/bz2_$(basename "$src" .c).o"
  emcc -std=gnu89 -O2 -w -c "$src" -o "$obj" -I"$TP/bzip2-1.0.8"
  BZ2_OBJS+=("$obj")
done

# --- xz/liblzma 5.8.1 (CMake knows the config; build static lib) ---
if [[ ! -f build/xz/libliblzma.a && ! -f build/xz/lib/liblzma.a ]]; then
  emcmake cmake -S "$TP/xz-5.8.1" -B build/xz \
    -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
    -DBUILD_TESTING=OFF -DBUILD_DOCUMENTATION=OFF \
    -DCMAKE_INSTALL_PREFIX="$PWD/build/xz-install" >/dev/null
  emmake cmake --build build/xz --target install -j"$(nproc)" >/dev/null
fi
LZMA_LIB="$(find build/xz-install build/xz -name 'liblzma.a' | head -1)"
if [[ -z "$LZMA_LIB" ]]; then echo "liblzma.a not found" >&2; exit 1; fi

EXPORTS='["_mcmx_compress","_mcmx_decompress","_mcmx_free_buffer","_mcmx_last_error","_mcmx_last_filename","_mcmx_abi_version","_mcmx_format_version","_malloc","_free"]'

em++ -std=c++17 -O3 -Wall -Wextra -fno-strict-aliasing -fexceptions \
  -DNDEBUG=1 -DMCMX_WASM=1 \
  -Icore -Iwasm -I"$TP/zlib-1.3.1" -I"$TP/bzip2-1.0.8" -Ibuild/xz-install/include \
  core/r2j1.cpp wasm/mcmx_wasm.cpp \
  "${ZLIB_OBJS[@]}" "${BZ2_OBJS[@]}" "$LZMA_LIB" \
  -o dist/mcmx.js \
  -sMODULARIZE=1 -sEXPORT_NAME=MCMXModule \
  -sALLOW_MEMORY_GROWTH=1 -sMAXIMUM_MEMORY=2147483648 \
  -sEXPORTED_FUNCTIONS="$EXPORTS" \
  -sEXPORTED_RUNTIME_METHODS='["ccall","cwrap","HEAPU8","HEAPU32","UTF8ToString"]' \
  -sENVIRONMENT=web,worker,node \
  -sSTACK_SIZE=1048576 -sINITIAL_MEMORY=67108864

echo "wasm build OK: dist/mcmx.js dist/mcmx.wasm ($(stat -c%s dist/mcmx.wasm) bytes)"
