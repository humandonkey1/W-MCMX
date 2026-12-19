'use strict';

function randomBytes(size, seed = 0x12345678) {
  const result = Buffer.allocUnsafe(size);
  let state = seed >>> 0;
  for (let i = 0; i < size; ++i) {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    result[i] = state & 0xff;
  }
  return result;
}

function makeWav(frames = 8000) {
  const sampleRate = 8000;
  const channels = 2;
  const bitsPerSample = 16;
  const blockAlign = channels * bitsPerSample / 8;
  const dataSize = frames * blockAlign;
  const wav = Buffer.alloc(44 + dataSize);
  wav.write('RIFF', 0, 'ascii');
  wav.writeUInt32LE(36 + dataSize, 4);
  wav.write('WAVE', 8, 'ascii');
  wav.write('fmt ', 12, 'ascii');
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20); // PCM
  wav.writeUInt16LE(channels, 22);
  wav.writeUInt32LE(sampleRate, 24);
  wav.writeUInt32LE(sampleRate * blockAlign, 28);
  wav.writeUInt16LE(blockAlign, 32);
  wav.writeUInt16LE(bitsPerSample, 34);
  wav.write('data', 36, 'ascii');
  wav.writeUInt32LE(dataSize, 40);
  for (let i = 0; i < frames; ++i) {
    const envelope = Math.min(1, i / 100, (frames - i - 1) / 100);
    const left = Math.round(envelope * 11000 * Math.sin(2 * Math.PI * 440 * i / sampleRate));
    const right = Math.round(envelope * 9000 * Math.sin(2 * Math.PI * 660 * i / sampleRate));
    wav.writeInt16LE(left, 44 + i * blockAlign);
    wav.writeInt16LE(right, 46 + i * blockAlign);
  }
  return wav;
}

function createSamples() {
  const text = Buffer.from(
    'MCMX mixed-context compression: the quick brown fox jumps over the lazy dog.\n' +
    'Смешанный контекст, arithmetic coding и WebAssembly — проверка UTF-8.\n'.repeat(90),
    'utf8',
  );
  const repeated = Buffer.alloc(16384);
  for (let i = 0; i < repeated.length; ++i) repeated[i] = (i * 37 + i / 251) & 0xff;

  const binary = randomBytes(32768, 0x91e10da5);
  for (let i = 0; i + 5 < binary.length; i += 97) {
    binary[i] = 0xe8; // x86 call rel32
    binary.writeInt32LE((i * 7) | 0, i + 1);
    binary[i + 5] = 0x90;
  }

  const largeText = Buffer.from(
    'buffer-boundary/0123456789/alpha-beta-gamma/ MC MX Wasm\n'.repeat(9000),
    'utf8',
  );

  return [
    { name: 'empty.bin', data: Buffer.alloc(0) },
    { name: 'tiny.bin', data: Buffer.from([0]) },
    { name: 'text-λ-测试.txt', data: text },
    { name: 'repeat.bin', data: repeated },
    { name: 'random.bin', data: randomBytes(16384, 0xdeadbeef) },
    { name: 'x86.bin', data: binary },
    { name: 'stereo.wav', data: makeWav() },
    { name: 'large.txt', data: largeText, fullOnly: true },
  ];
}

function assertBytes(actual, expected, message) {
  const a = Buffer.from(actual.buffer, actual.byteOffset, actual.byteLength);
  const b = Buffer.from(expected.buffer, expected.byteOffset, expected.byteLength);
  if (a.length !== b.length || !a.equals(b)) {
    let offset = 0;
    while (offset < Math.min(a.length, b.length) && a[offset] === b[offset]) ++offset;
    throw new Error(`${message}: lengths ${a.length}/${b.length}, first difference ${offset}`);
  }
}

module.exports = { createSamples, randomBytes, makeWav, assertBytes };
