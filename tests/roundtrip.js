#!/usr/bin/env node
// Roundtrip smoke tests for the WMCX J1 R2J1 WASM build.
'use strict';

const path = require('node:path');
const MCMX = require('../js/mcmx-client.js');

const SAMPLES = [
  new Uint8Array(0),
  new Uint8Array([0x42]),
  new Uint8Array([2, 2, 1]),
  new Uint8Array([1, 2, 3, 4, 5]),
  new Uint8Array(300).fill(0),
  new Uint8Array(1000).fill(0x41),
  Uint8Array.from({ length: 256 }, (_, i) => i),
  Uint8Array.from({ length: 4096 }, (_, i) => (i * 37 + 11) & 0xff),
];

function equal(a, b) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

async function main() {
  const factory = require(path.join(__dirname, '..', 'dist', 'mcmx.js'));
  const client = await MCMX.create(factory);
  let failures = 0;
  for (let i = 0; i < SAMPLES.length; i++) {
    const data = SAMPLES[i];
    const archive = client.compress(data, { filename: 'input.bin' });
    const bytes = client.decompress(archive);
    const ok = equal(bytes, data) && client.lastFilename === 'input.bin';
    if (!ok) {
      failures++;
      console.error(`FAIL sample ${i}: n=${data.length} C=${archive.length}`);
    } else {
      console.log(`OK sample ${i}: n=${data.length} C=${archive.length}`);
    }
  }
  console.log(`WASM_ROUNDTRIP ${failures ? 'FAIL' : 'PASS'} samples=${SAMPLES.length} failures=${failures}`);
  process.exit(failures ? 1 : 0);
}

main().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  process.exit(1);
});
