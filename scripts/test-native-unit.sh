#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p build/native/tests

optimization=(-O2)
sanitizers=()
if [[ "${SANITIZE:-0}" == "1" ]]; then
  optimization=(-O0 -g1)
  sanitizers=(-fsanitize=address,undefined -fno-omit-frame-pointer)
fi

g++ \
  -std=c++17 "${optimization[@]}" -Wall -Wextra -Werror \
  "${sanitizers[@]}" \
  -DOVERRIDE=override \
  -Icore tests/stream-writers.cpp core/Util.cpp \
  -pthread \
  -o build/native/tests/stream-writers

ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=1:halt_on_error=1}" \
UBSAN_OPTIONS="${UBSAN_OPTIONS:-halt_on_error=1:print_stacktrace=1}" \
  ./build/native/tests/stream-writers
