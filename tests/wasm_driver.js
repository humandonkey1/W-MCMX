#!/usr/bin/env node
// WASM driver used by tests/cross_check.py: c <in> <out> <name> | d <in> <out> [--name-out f]
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const MCMX = require('../js/mcmx-client.js');

async function main() {
  const argv = process.argv.slice(2);
  const mode = argv[0];
  const factory = require(path.join(__dirname, '..', 'dist', 'mcmx.js'));
  const client = await MCMX.create(factory);
  const input = new Uint8Array(fs.readFileSync(argv[1]));
  if (mode === 'c') {
    const archive = client.compress(input, { filename: argv[3] });
    fs.writeFileSync(argv[2], Buffer.from(archive));
  } else {
    const bytes = client.decompress(input);
    fs.writeFileSync(argv[2], Buffer.from(bytes));
    for (let i = 3; i + 1 < argv.length; i++)
      if (argv[i] === '--name-out') fs.writeFileSync(argv[i + 1], String(client.lastFilename ?? ''));
  }
}

main().catch((error) => {
  console.error(String(error && error.message ? error.message : error));
  process.exit(1);
});
