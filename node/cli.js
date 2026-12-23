#!/usr/bin/env node
// mcmx-wasm CLI for the WMCX J1 (R2J1) codec.
// Usage:
//   mcmx-wasm c <input> <archive> [--name <filename>]
//   mcmx-wasm d <archive> <output> [--name-out <file>]
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const MCMX = require('../js/mcmx-client.js');

async function main() {
  const argv = process.argv.slice(2);
  const mode = argv[0];
  if (mode !== 'c' && mode !== 'd') {
    console.error('usage: mcmx-wasm c|d <in> <out> [--name f] [--name-out f]');
    process.exit(2);
  }
  let name = 'input.bin';
  let nameOut = null;
  for (let i = 3; i < argv.length; i++) {
    if (argv[i] === '--name') name = argv[++i];
    else if (argv[i] === '--name-out') nameOut = argv[++i];
  }
  const factory = require(path.join(__dirname, '..', 'dist', 'mcmx.js'));
  const client = await MCMX.create(factory);
  const input = new Uint8Array(fs.readFileSync(argv[1]));
  if (mode === 'c') {
    const archive = client.compress(input, { filename: name });
    fs.writeFileSync(argv[2], Buffer.from(archive));
  } else {
    const bytes = client.decompress(input);
    fs.writeFileSync(argv[2], Buffer.from(bytes));
    if (nameOut) fs.writeFileSync(nameOut, String(client.lastFilename ?? ''));
  }
}

main().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  process.exit(1);
});
