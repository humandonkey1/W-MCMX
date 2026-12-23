#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p build/native
g++ -std=c++17 -O2 -Wall -Wextra -Icore \
  core/r2j1.cpp core/r2j1cli.cpp \
  -o build/native/r2j1cli -lz -lbz2 -llzma
echo "native build OK: build/native/r2j1cli"
