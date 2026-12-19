#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[[ -x build/native/mcmx ]] || bash scripts/build-native.sh
[[ -f dist/mcmx.wasm ]] || bash scripts/build-wasm.sh
node tests/cross-check.js
