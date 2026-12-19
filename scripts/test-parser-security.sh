#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p build/native/tests

sanitizers=()
if [[ "${SANITIZE:-0}" == "1" ]]; then
  sanitizers=(-fsanitize=address,undefined -fno-omit-frame-pointer)
fi

g++ \
  -std=c++17 -O0 -g \
  "${sanitizers[@]}" \
  -fno-strict-aliasing -fexceptions \
  -DNDEBUG=1 -DMCMX_WASM=1 -DOVERRIDE=override \
  -Icore \
  core/Archive.cpp \
  core/Compressor.cpp \
  core/File.cpp \
  core/Huffman.cpp \
  core/LZ.cpp \
  core/Memory.cpp \
  core/Util.cpp \
  tests/parser-security.cpp \
  -o build/native/tests/parser-security

ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=1:halt_on_error=1}" \
UBSAN_OPTIONS="${UBSAN_OPTIONS:-halt_on_error=1:print_stacktrace=1}" \
  ./build/native/tests/parser-security
