#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v em++ >/dev/null 2>&1; then
  if [[ -n "${EMSDK:-}" && -f "$EMSDK/emsdk_env.sh" ]]; then
    # shellcheck disable=SC1091
    source "$EMSDK/emsdk_env.sh" >/dev/null
  elif [[ -f /var/tmp/emsdk/emsdk_env.sh ]]; then
    # Convenient default for the Arena workspace used to create this port.
    source /var/tmp/emsdk/emsdk_env.sh >/dev/null
  fi
fi

if ! command -v em++ >/dev/null 2>&1; then
  cat >&2 <<'EOF'
emsdk was not found. Install and activate it first:
  git clone https://github.com/emscripten-core/emsdk.git
  cd emsdk && ./emsdk install latest && ./emsdk activate latest
  source ./emsdk_env.sh
Then rerun scripts/build-wasm.sh.
EOF
  exit 1
fi

mkdir -p dist

SOURCES=(
  core/Archive.cpp
  core/Compressor.cpp
  core/File.cpp
  core/Huffman.cpp
  core/LZ.cpp
  core/Memory.cpp
  core/Merge16Oracle.cpp
  core/Util.cpp
  wasm/mcmx_wasm.cpp
)

EXPORTS='["_mcmx_compress","_mcmx_decompress","_mcmx_free_buffer","_mcmx_last_error","_mcmx_last_filename","_mcmx_abi_version","_mcmx_format_version","_malloc","_free"]'

em++ \
  -std=c++17 -O3 -Wall -Wextra -Wpedantic -fno-strict-aliasing -fexceptions \
  -DNDEBUG=1 -DMCMX_WASM=1 -DOVERRIDE=override \
  -Icore -Iwasm \
  "${SOURCES[@]}" \
  -o dist/mcmx.js \
  -sMODULARIZE=1 \
  -sEXPORT_NAME=MCMXModule \
  -sENVIRONMENT=web,worker,node \
  -sFORCE_FILESYSTEM=1 \
  -sALLOW_MEMORY_GROWTH=1 \
  -sINITIAL_MEMORY=67108864 \
  -sMAXIMUM_MEMORY=2147483648 \
  -sSTACK_SIZE=4194304 \
  -sNO_EXIT_RUNTIME=1 \
  -sASSERTIONS="${MCMX_ASSERTIONS:-0}" \
  -sEXPORTED_FUNCTIONS="$EXPORTS" \
  -sEXPORTED_RUNTIME_METHODS='["UTF8ToString","HEAPU8","HEAPU32"]' \
  "$@"

printf 'Built %s and %s\n' "$ROOT/dist/mcmx.js" "$ROOT/dist/mcmx.wasm"
