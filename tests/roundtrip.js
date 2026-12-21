#!/usr/bin/env node
'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const MCMX = require('../js/mcmx-client.js');
const { createSamples, randomBytes, assertBytes } = require('./samples.js');

const root = path.resolve(__dirname, '..');
if (!fs.existsSync(path.join(root, 'dist/mcmx.wasm'))) {
  throw new Error('dist/mcmx.wasm is missing; run npm run build:wasm first');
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
  const factory = require('../dist/mcmx.js');
  const client = await MCMX.create(factory, {
    maxInputSize: 0x7fffffff,
    maxOutputSize: 512 * 1024 * 1024,
    printErr: () => {},
  });
  assert.deepEqual(client.info(), {
    abiVersion: 1,
    formatVersion: 85,
    maxInputSize: 0x7fffffff,
    maxOutputSize: 512 * 1024 * 1024,
  });

  const full = process.env.MCMX_TEST_FULL === '1';
  const levels = full
    ? ['store', 'z', 't', 'f', 'm', 'h', 'x', 's']
    : ['z', 't', 'm'];
  const samples = createSamples().filter((sample) => full || !sample.fullOnly);
  let operations = 0;

  for (const sample of samples) {
    for (const level of levels) {
      const archive = client.compress(sample.data, {
        filename: sample.name,
        level,
        memory: 0,
      });
      assert.equal(client.lastFilename, sample.name);
      assert.ok(archive.length > 0, `${sample.name}/${level}: empty archive`);
      const restored = client.decompress(archive, {
        maxOutputSize: Math.max(1, sample.data.length),
      });
      assertBytes(restored, sample.data, `${sample.name}/${level} roundtrip`);
      assert.equal(client.lastFilename, sample.name);
      operations += 2;
      console.log(`ok ${sample.name} [${level}] ${sample.data.length} -> ${archive.length} -> ${restored.length}`);
    }
  }

  // Store is useful as a control even in the short test run.
  if (!full) {
    const sample = samples.find((item) => item.name.startsWith('text-'));
    const archive = client.compress(sample.data, { filename: sample.name, level: 'store', memory: 0 });
    assertBytes(client.decompress(archive), sample.data, 'store roundtrip');
    operations += 2;
  }

  const text = samples.find((item) => item.name.startsWith('text-'));
  const first = client.compress(text.data, { filename: text.name, level: 'z', memory: 0 });
  const snapshot = first.slice();
  const second = client.compress(text.data, { filename: text.name, level: 'z', memory: 0 });
  assertBytes(first, second, 'compression must be deterministic');
  client.compress(randomBytes(2048), { filename: 'other.bin', level: 'z', memory: 0 });
  assertBytes(first, snapshot, 'returned archive must not alias WASM memory');

  // ArrayBuffer input and safe basename handling.
  const arrayBuffer = first.buffer.slice(first.byteOffset, first.byteOffset + first.byteLength);
  assertBytes(client.decompress(arrayBuffer), text.data, 'ArrayBuffer decompression');
  const named = client.compress(text.data, { filename: '../outside.bin', level: 'z', memory: 0 });
  assert.equal(client.lastFilename, 'outside.bin');
  client.decompress(named);
  assert.equal(client.lastFilename, 'outside.bin');

  expectCode(() => client.decompress(Buffer.from('not an mcmx archive')), 2, 'bad magic');
  expectCode(() => client.decompress(new Uint8Array(0)), 2, 'empty input');
  expectCode(() => client.decompress(first.slice(0, 10)), 2, 'truncated header');
  expectCode(
    () => client.decompress(first, { maxOutputSize: text.data.length - 1 }),
    3,
    'output limit',
  );
  expectCode(() => client.decompress(first.slice(0, first.length - 1)), 4, 'truncated payload');

  // A corrupt range stream must not pad EOF with 0xff and run into a WASM
  // out-of-bounds trap. Use a fixed known Merge6 range-coded archive: Merge16's
  // oracle may legitimately select another codec or a different final flush
  // byte, so corrupting a newly selected archive would not test this path.
  // The valid control proves that the fixture itself decodes exactly.
  const rangeValid = fs.readFileSync(
    path.join(__dirname, 'fixtures', 'range-eof-valid.mcmx'),
  );
  const rangeCorrupted = fs.readFileSync(
    path.join(__dirname, 'fixtures', 'range-eof-corrupted.mcmx'),
  );
  assertBytes(
    client.decompress(rangeValid, { maxOutputSize: 65536 }),
    Buffer.from('fuzz test data\n'.repeat(30)),
    'range EOF valid control',
  );
  expectCode(() => client.decompress(rangeCorrupted, { maxOutputSize: 65536 }), 4, 'range decoder EOF');

  // Saved ASan reproducer: corrupt dictionary metadata previously caused an
  // out-of-bounds string access instead of a handled native error.
  const dictBoundsRegression = fs.readFileSync(
    path.join(__dirname, 'fixtures', 'dict-bounds-regression.mcmx'),
  );
  expectCode(
    () => client.decompress(dictBoundsRegression, { maxOutputSize: 65536 }),
    4,
    'dictionary bounds regression',
  );

  // Level 9 is syntactically valid, but its working set exceeds the
  // portable wasm32 budget and must fail before host OOM.
  expectCode(() => client.compress(text.data, { level: 'z', memory: 9 }), 5, 'portable memory budget');

  assert.throws(() => client.compress(text.data, { level: 'invalid' }), RangeError);
  assert.throws(() => client.compress(text.data, { memory: 10 }), RangeError);

  // The same module must remain usable after handled native errors.
  assertBytes(client.decompress(first), text.data, 'roundtrip after handled errors');
  console.log(`PASS: ${operations} codec operations plus API/error checks`);
})().catch((error) => {
  console.error(error.stack || error);
  process.exitCode = 1;
});
