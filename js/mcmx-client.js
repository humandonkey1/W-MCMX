(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.MCMX = api;
})(typeof self !== 'undefined' ? self : globalThis, function () {
  'use strict';

  const ABI_VERSION = 1;
  const MAX_WASM_FILE = 0x7fffffff;
  const Levels = Object.freeze({
    store: 0,
    zip: 1, z: 1,
    turbo: 2, t: 2,
    fast: 3, f: 3,
    mid: 4, m: 4, medium: 4,
    high: 5, h: 5,
    max: 6, x: 6, maximum: 6,
    simple: 7, s: 7,
  });
  const Status = Object.freeze({
    0: 'OK',
    1: 'Invalid argument',
    2: 'Invalid archive',
    3: 'Size limit exceeded',
    4: 'Native runtime error',
    5: 'WASM memory allocation failed',
  });

  class MCMXError extends Error {
    constructor(code, message) {
      super(message || Status[code] || `MCMX error ${code}`);
      this.name = 'MCMXError';
      this.code = code;
    }
  }

  function asBytes(value) {
    if (value instanceof Uint8Array) return value;
    if (value instanceof ArrayBuffer) return new Uint8Array(value);
    if (ArrayBuffer.isView(value)) {
      return new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
    }
    throw new TypeError('Expected a Uint8Array, ArrayBuffer, or ArrayBuffer view');
  }

  function normalizeLevel(level) {
    if (level === undefined || level === null) return Levels.mid;
    if (typeof level === 'number' && Number.isInteger(level) && level >= 0 && level <= 7) {
      return level;
    }
    if (typeof level === 'string') {
      const key = level.toLowerCase().replace(/^-/, '');
      if (Object.prototype.hasOwnProperty.call(Levels, key)) return Levels[key];
    }
    throw new RangeError(`Unknown compression level: ${level}`);
  }

  function normalizeMemory(memory) {
    if (memory === undefined || memory === null || memory === 'auto') return -1;
    const value = typeof memory === 'string' && /^\d+$/.test(memory) ? Number(memory) : memory;
    if (!Number.isInteger(value) || value < 0 || value > 9) {
      throw new RangeError('Memory level must be "auto" or an integer from 0 to 9');
    }
    return value;
  }

  function normalizeLimit(value, fallback, name) {
    const result = value === undefined ? fallback : value;
    if (!Number.isInteger(result) || result < 0 || result > MAX_WASM_FILE) {
      throw new RangeError(`${name} must be an integer from 0 to ${MAX_WASM_FILE}`);
    }
    return result;
  }

  class Client {
    constructor(module, options = {}) {
      if (!module || typeof module._mcmx_compress !== 'function') {
        throw new TypeError('A initialized Emscripten MCMX module is required');
      }
      const abi = module._mcmx_abi_version();
      if (abi !== ABI_VERSION) {
        throw new Error(`MCMX WASM ABI mismatch: expected ${ABI_VERSION}, got ${abi}`);
      }
      this.module = module;
      this.maxInputSize = normalizeLimit(options.maxInputSize, 256 * 1024 * 1024, 'maxInputSize');
      this.maxOutputSize = normalizeLimit(options.maxOutputSize, 512 * 1024 * 1024, 'maxOutputSize');
      this.lastFilename = '';
    }

    info() {
      return {
        abiVersion: this.module._mcmx_abi_version(),
        formatVersion: this.module._mcmx_format_version(),
        maxInputSize: this.maxInputSize,
        maxOutputSize: this.maxOutputSize,
      };
    }

    _validateInput(value) {
      const bytes = asBytes(value);
      if (bytes.byteLength > this.maxInputSize) {
        throw new RangeError(`Input is ${bytes.byteLength} bytes; configured limit is ${this.maxInputSize}`);
      }
      return bytes;
    }

    _allocateBytes(bytes) {
      const pointer = this.module._malloc(Math.max(1, bytes.byteLength));
      if (!pointer) throw new MCMXError(5, 'Could not allocate the WASM input buffer');
      if (bytes.byteLength) this.module.HEAPU8.set(bytes, pointer);
      return pointer;
    }

    _allocateString(value) {
      const bytes = new TextEncoder().encode(value);
      const pointer = this.module._malloc(bytes.byteLength + 1);
      if (!pointer) throw new MCMXError(5, 'Could not allocate the WASM filename buffer');
      this.module.HEAPU8.set(bytes, pointer);
      this.module.HEAPU8[pointer + bytes.byteLength] = 0;
      return pointer;
    }

    _allocateOutputParams() {
      const pointer = this.module._malloc(8); // wasm32: pointer + size_t, four bytes each.
      if (!pointer) throw new MCMXError(5, 'Could not allocate WASM output parameters');
      this.module.HEAPU32[pointer >>> 2] = 0;
      this.module.HEAPU32[(pointer >>> 2) + 1] = 0;
      return pointer;
    }

    _readString(pointer) {
      if (!pointer) return '';
      return this.module.UTF8ToString(pointer);
    }

    _error(code) {
      const pointer = this.module._mcmx_last_error();
      const detail = this._readString(pointer);
      return new MCMXError(code, detail || Status[code] || `MCMX error ${code}`);
    }

    _output(params) {
      const word = params >>> 2;
      return {
        pointer: this.module.HEAPU32[word],
        size: this.module.HEAPU32[word + 1],
      };
    }

    _copyOutput(output) {
      if (!output.size) return new Uint8Array(0);
      if (!output.pointer) throw new MCMXError(4, 'Native code returned a null output pointer');
      return this.module.HEAPU8.slice(output.pointer, output.pointer + output.size);
    }

    _freeOutput(output) {
      if (output && output.pointer) this.module._mcmx_free_buffer(output.pointer);
    }

    compress(value, options = {}) {
      const bytes = this._validateInput(value);
      const level = normalizeLevel(options.level);
      const memory = normalizeMemory(options.memory);
      const filename = String(options.filename || 'input.bin');
      const m = this.module;
      let inputPointer = 0;
      let filenamePointer = 0;
      let params = 0;
      let output = null;
      this.lastFilename = '';
      try {
        inputPointer = this._allocateBytes(bytes);
        filenamePointer = this._allocateString(filename);
        params = this._allocateOutputParams();
        const code = m._mcmx_compress(
          inputPointer, bytes.byteLength, filenamePointer, level, memory, params, params + 4,
        );
        output = this._output(params);
        if (code !== 0) throw this._error(code);
        const result = this._copyOutput(output);
        this.lastFilename = this._readString(m._mcmx_last_filename());
        return result;
      } finally {
        this._freeOutput(output);
        if (params) m._free(params);
        if (filenamePointer) m._free(filenamePointer);
        if (inputPointer) m._free(inputPointer);
      }
    }

    decompress(value, options = {}) {
      const bytes = this._validateInput(value);
      const maxOutputSize = normalizeLimit(options.maxOutputSize, this.maxOutputSize, 'maxOutputSize');
      const m = this.module;
      let inputPointer = 0;
      let params = 0;
      let output = null;
      this.lastFilename = '';
      try {
        inputPointer = this._allocateBytes(bytes);
        params = this._allocateOutputParams();
        const code = m._mcmx_decompress(
          inputPointer, bytes.byteLength, maxOutputSize, params, params + 4,
        );
        output = this._output(params);
        if (code !== 0) throw this._error(code);
        const result = this._copyOutput(output);
        this.lastFilename = this._readString(m._mcmx_last_filename());
        return result;
      } finally {
        this._freeOutput(output);
        if (params) m._free(params);
        if (inputPointer) m._free(inputPointer);
      }
    }
  }

  async function create(moduleFactory, options = {}) {
    if (typeof moduleFactory !== 'function') {
      throw new TypeError('create() expects the modularized Emscripten factory');
    }
    const moduleOptions = Object.assign({
      print: options.print || function () {},
      printErr: options.printErr || function (text) { console.error(text); },
    }, options.moduleOptions || {});
    if (options.locateFile) moduleOptions.locateFile = options.locateFile;
    const module = await moduleFactory(moduleOptions);
    return new Client(module, options);
  }

  return { Client, MCMXError, Levels, Status, create, normalizeLevel, normalizeMemory };
});
