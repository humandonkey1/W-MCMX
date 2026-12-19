#!/usr/bin/env node
'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const MCMX = require('../js/mcmx-client.js');
const { createSamples, assertBytes } = require('./samples.js');

const root = path.resolve(__dirname, '..');
const native = process.env.MCMX_NATIVE || path.join(root, 'build/native/mcmx');
if (!fs.existsSync(native)) throw new Error(`${native} is missing; run npm run build:native`);
if (!fs.existsSync(path.join(root, 'dist/mcmx.wasm'))) {
  throw new Error('dist/mcmx.wasm is missing; run npm run build:wasm');
}

function runNative(args) {
  const result = spawnSync(native, args, {
    encoding: 'utf8',
    maxBuffer: 16 * 1024 * 1024,
    env: Object.assign({}, process.env, { LC_ALL: 'C' }),
  });
  if (result.status !== 0) {
    throw new Error(
      `Native command failed (${result.status || result.signal}): ${native} ${args.join(' ')}\n` +
      `${result.stdout || ''}\n${result.stderr || ''}\n${result.error || ''}`,
    );
  }
}

function expectCode(action, code, label) {
  let error = null;
  try {
    action();
  } catch (caught) {
    error = caught;
  }
  assert.ok(error, `${label}: expected an error`);
  assert.equal(error.code, code, `${label}: ${error.stack}`);
}

(async () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'mcmx-cross-'));
  try {
    const factory = require('../dist/mcmx.js');
    const client = await MCMX.create(factory, {
      maxInputSize: 0x7fffffff,
      maxOutputSize: 512 * 1024 * 1024,
      printErr: () => {},
    });
    const full = process.env.MCMX_TEST_FULL === '1';
    const levels = full ? ['z', 't', 'f', 'm', 'h', 'x', 's'] : ['z', 't', 'm'];
    const samples = createSamples().filter((sample) => full || !sample.fullOnly);
    let cases = 0;

    for (const sample of samples) {
      const input = path.join(temp, sample.name);
      fs.writeFileSync(input, sample.data, { mode: 0o644 });
      fs.chmodSync(input, 0o644);
      for (const level of levels) {
        const stem = `${cases}-${level}`;
        const nativeArchive = path.join(temp, `${stem}-native.mcmx`);
        const wasmArchive = path.join(temp, `${stem}-wasm.mcmx`);
        const nativeOutput = path.join(temp, `${stem}-native.out`);
        runNative([`-${level}0`, input, nativeArchive]);

        const nativeBytes = fs.readFileSync(nativeArchive);
        const wasmBytes = client.compress(sample.data, {
          filename: sample.name,
          level,
          memory: 0,
        });
        assertBytes(wasmBytes, nativeBytes, `${sample.name}/${level}: native and WASM archives differ`);
        fs.writeFileSync(wasmArchive, wasmBytes);

        runNative(['d', wasmArchive, nativeOutput]);
        assertBytes(fs.readFileSync(nativeOutput), sample.data, `${sample.name}/${level}: native decoded WASM incorrectly`);

        const wasmOutput = client.decompress(nativeBytes, {
          maxOutputSize: Math.max(1, sample.data.length),
        });
        assertBytes(wasmOutput, sample.data, `${sample.name}/${level}: WASM decoded native incorrectly`);
        assert.equal(client.lastFilename, sample.name);

        ++cases;
        console.log(`ok cross ${sample.name} [${level}] archive=${nativeBytes.length} bytes`);
      }
    }

    // A directory produces a multi-file archive in the original CLI. The
    // memory API must reject it before creating any output files.
    const multiDir = path.join(temp, 'multi');
    fs.mkdirSync(multiDir);
    fs.writeFileSync(path.join(multiDir, 'a.txt'), 'alpha'.repeat(100));
    fs.writeFileSync(path.join(multiDir, 'b.txt'), 'beta'.repeat(100));
    const multiArchive = path.join(temp, 'multi.mcmx');
    runNative(['-z0', multiDir, multiArchive]);
    expectCode(() => client.decompress(fs.readFileSync(multiArchive)), 2, 'multi-file archive');

    const text = samples.find((sample) => sample.name.startsWith('text-'));
    const valid = client.compress(text.data, { filename: text.name, level: 'z', memory: 0 });
    expectCode(() => client.decompress(valid.slice(0, valid.length - 1)), 4, 'truncated payload');
    const badLeb = valid.slice();
    badLeb.fill(0x80, 14, Math.min(24, badLeb.length));
    expectCode(() => client.decompress(badLeb), 4, 'invalid LEB128');
    assertBytes(client.decompress(valid), text.data, 'valid archive after malformed inputs');

    console.log(`PASS: ${cases} native/WASM cross cases plus archive validation`);
  } finally {
    fs.rmSync(temp, { recursive: true, force: true });
  }
})().catch((error) => {
  console.error(error.stack || error);
  process.exitCode = 1;
});
