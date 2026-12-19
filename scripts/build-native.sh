#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p build/native

# Native reference CLI used by tests/cross-check.sh. It is built from the
# same portable core as WASM, with the original MCM.cpp command-line frontend.
g++ \
  -std=c++17 -O3 -Wall -Wextra -Wpedantic -fno-strict-aliasing \
  -DNDEBUG=1 -DOVERRIDE=override \
  -Icore core/*.cpp -pthread \
  -o build/native/mcmx

printf 'Built %s\n' "$ROOT/build/native/mcmx"
