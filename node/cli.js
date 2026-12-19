#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { performance } = require('node:perf_hooks');
const MCMX = require('../js/mcmx-client.js');

const USAGE = `MCMX 0.85 — WebAssembly port

Usage:
  mcmx-wasm [options] <input> [output]
  mcmx-wasm d [options] <archive.mcmx> [output]
  mcmx-wasm compress|decompress [options] <input> [output]

Compression levels:
  -z       Super turbo       --level zip
  -t       Turbo             --level turbo
  -f       Fast              --level fast
  -m       Medium (default)  --level mid
  -h       High              --level high
  -x       Maximum           --level max
  -s       Simple            --level simple
  --store  Store without CM compression

Options:
  --level <name>       Compression level (name or 0..7)
  --memory <level>     auto (default) or 0..9; can also be appended: -z0, -m4
  --max-output <size>  Decompression limit, e.g. 536870912 or 512MB
  --help               Show this help

The WASM build is single-threaded and supports single-file archives.
Levels 7..9 can require well over 1 GiB of WASM memory. Auto mode caps at 6.
`;

function parseSize(value) {
  if (typeof value === 'number') return value;
  const match = /^(\d+)\s*(B|KB|MB|GB)?$/i.exec(String(value));
  if (!match) throw new Error(`Invalid size: ${value}`);
  const power = { B: 0, KB: 1, MB: 2, GB: 3 }[(match[2] || 'B').toUpperCase()];
  const result = Number(match[1]) * 1024 ** power;
  if (!Number.isSafeInteger(result) || result > 0x7fffffff) {
    throw new Error(`Size exceeds the wasm32 limit: ${value}`);
  }
  return result;
}

function parseArguments(argv) {
  const result = {
    mode: 'compress',
    modeExplicit: false,
    level: 'mid',
    memory: 'auto',
    maxOutputSize: 512 * 1024 * 1024,
    files: [],
    help: false,
  };

  for (let i = 0; i < argv.length; ++i) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-?') {
      result.help = true;
    } else if (['d', 'decompress'].includes(arg) && !result.modeExplicit) {
      result.mode = 'decompress';
      result.modeExplicit = true;
    } else if (['c', 'compress'].includes(arg) && !result.modeExplicit) {
      result.mode = 'compress';
      result.modeExplicit = true;
    } else if (arg === '--store') {
      result.level = 'store';
    } else if (arg === '--level') {
      if (++i >= argv.length) throw new Error('--level requires a value');
      result.level = argv[i];
    } else if (arg === '--memory') {
      if (++i >= argv.length) throw new Error('--memory requires a value');
      result.memory = argv[i];
    } else if (arg === '--max-output') {
      if (++i >= argv.length) throw new Error('--max-output requires a value');
      result.maxOutputSize = parseSize(argv[i]);
    } else if (arg === '-threads' || arg === '-thread' || arg.startsWith('-threads=')) {
      throw new Error('This portable WASM build is single-threaded; -threads is not supported');
    } else if (/^-[ztfmhxs]\d*$/.test(arg)) {
      result.level = arg[1];
      if (arg.length > 2) result.memory = arg.slice(2);
    } else if (arg.startsWith('-')) {
      throw new Error(`Unknown option: ${arg}`);
    } else {
      result.files.push(arg);
    }
  }

  if (result.help) return result;

  // Validate early, before reading files or initializing WASM.
  MCMX.normalizeLevel(result.level);
  MCMX.normalizeMemory(result.memory);
  if (result.files.length < 1 || result.files.length > 2) {
    throw new Error('Expected an input file and an optional output file');
  }
  return result;
}

function formatBytes(value) {
  if (value < 1024) return `${value} B`;
  const units = ['KiB', 'MiB', 'GiB'];
  let size = value;
  let unit = -1;
  do {
    size /= 1024;
    ++unit;
  } while (size >= 1024 && unit < units.length - 1);
  return `${size.toFixed(size >= 100 ? 1 : 2)} ${units[unit]}`;
}

async function main(argv = process.argv.slice(2)) {
  const options = parseArguments(argv);
  if (options.help) {
    console.log(USAGE);
    return;
  }

  const input = path.resolve(options.files[0]);
  const output = path.resolve(options.files[1] || (
    options.mode === 'compress' ? options.files[0] + '.mcmx' : options.files[0] + '.decomp'
  ));
  if (input === output) throw new Error('Input and output paths must be different');

  let factory;
  try {
    factory = require('../dist/mcmx.js');
  } catch (error) {
    throw new Error('WASM module is missing. Run "npm run build:wasm" first.', { cause: error });
  }

  const debug = process.env.MCMX_DEBUG === '1';
  const client = await MCMX.create(factory, {
    maxInputSize: 0x7fffffff,
    maxOutputSize: options.maxOutputSize,
    print: debug ? (text) => console.error(text) : undefined,
    printErr: debug ? (text) => console.error(text) : () => {},
  });

  const inputBytes = fs.readFileSync(input);
  const started = performance.now();
  let outputBytes;
  if (options.mode === 'compress') {
    outputBytes = client.compress(inputBytes, {
      filename: path.basename(input),
      level: options.level,
      memory: options.memory,
    });
  } else {
    outputBytes = client.decompress(inputBytes, { maxOutputSize: options.maxOutputSize });
  }
  const elapsed = (performance.now() - started) / 1000;
  fs.writeFileSync(output, outputBytes);

  const action = options.mode === 'compress' ? 'Compressed' : 'Decompressed';
  const ratio = inputBytes.length ? (outputBytes.length / inputBytes.length) * 100 : 0;
  console.error(
    `${action} ${formatBytes(inputBytes.length)} -> ${formatBytes(outputBytes.length)} ` +
    `(${ratio.toFixed(2)}%) in ${elapsed.toFixed(3)}s\n${output}`,
  );
}

if (require.main === module) {
  main().catch((error) => {
    console.error(`mcmx-wasm: ${error.message}`);
    process.exitCode = 1;
  });
}

module.exports = { main, parseArguments, parseSize, USAGE };
