(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const elements = {
    file: $('file-input'), dropzone: $('dropzone'), fileTitle: $('file-title'),
    fileSubtitle: $('file-subtitle'), fileMeta: $('file-meta'),
    compress: $('mode-compress'), decompress: $('mode-decompress'),
    level: $('level'), memory: $('memory'), limitField: $('limit-field'),
    maxOutput: $('max-output'), run: $('run'), runLabel: $('run-label'),
    status: $('status'), result: $('result'), resultName: $('result-name'),
    resultStats: $('result-stats'), download: $('download'),
  };

  const state = { client: null, file: null, mode: 'compress', busy: false, result: null, resultName: '' };
  const MiB = 1024 * 1024;

  function formatBytes(value) {
    if (value < 1024) return `${value} B`;
    const units = ['KiB', 'MiB', 'GiB'];
    let size = value;
    let unit = -1;
    do { size /= 1024; ++unit; } while (size >= 1024 && unit < units.length - 1);
    return `${size.toFixed(size >= 100 ? 1 : 2)} ${units[unit]}`;
  }

  function setStatus(message, kind = '') {
    elements.status.textContent = message;
    elements.status.className = `status ${kind}`.trim();
  }

  function clearResult() {
    state.result = null;
    state.resultName = '';
    elements.result.hidden = true;
    elements.download.onclick = null;
  }

  function updateFile() {
    const file = state.file;
    clearResult();
    if (!file) {
      elements.fileTitle.textContent = 'Перетащите файл сюда';
      elements.fileSubtitle.textContent = 'или нажмите, чтобы выбрать на устройстве';
      elements.fileMeta.textContent = '';
      elements.run.disabled = true;
      return;
    }
    elements.fileTitle.textContent = file.name;
    elements.fileSubtitle.textContent = 'Файл выбран · нажмите, чтобы заменить';
    elements.fileMeta.textContent = `${formatBytes(file.size)} · локально`;
    elements.run.disabled = !state.client || state.busy;
  }

  function setMode(mode) {
    if (state.busy) return;
    state.mode = mode;
    const compressing = mode === 'compress';
    elements.compress.classList.toggle('active', compressing);
    elements.decompress.classList.toggle('active', !compressing);
    elements.compress.setAttribute('aria-pressed', String(compressing));
    elements.decompress.setAttribute('aria-pressed', String(!compressing));
    elements.level.disabled = !compressing;
    elements.memory.disabled = !compressing;
    elements.limitField.classList.toggle('visible', !compressing);
    elements.runLabel.textContent = compressing ? 'Сжать файл' : 'Распаковать архив';
    clearResult();
    updateFile();
  }

  function chooseFile(file) {
    if (!file || state.busy) return;
    state.file = file;
    updateFile();
    if (state.client) setStatus(`Выбран ${file.name}. Можно запускать ${state.mode === 'compress' ? 'сжатие' : 'распаковку'}.`);
  }

  async function initialize() {
    try {
      if (typeof window.MCMXModule !== 'function' || !window.MCMX) {
        throw new Error('Не найдены dist/mcmx.js или js/mcmx-client.js. Сначала выполните npm run build:wasm.');
      }
      state.client = await window.MCMX.create(window.MCMXModule, {
        maxInputSize: 256 * MiB,
        maxOutputSize: 512 * MiB,
        locateFile: (file) => new URL(`../dist/${file}`, window.location.href).href,
        print: () => {},
        printErr: () => {},
      });
      elements.runLabel.textContent = state.mode === 'compress' ? 'Сжать файл' : 'Распаковать архив';
      elements.run.disabled = !state.file;
      setStatus('WASM готов. Выберите файл и запустите операцию.');
    } catch (error) {
      elements.run.disabled = true;
      elements.runLabel.textContent = 'WASM недоступен';
      setStatus(error.message || String(error), 'error');
    }
  }

  async function run() {
    if (!state.client || !state.file || state.busy) return;
    state.busy = true;
    clearResult();
    elements.run.disabled = true;
    elements.runLabel.textContent = state.mode === 'compress' ? 'Сжимаем…' : 'Распаковываем…';
    setStatus('Кодек работает в WebAssembly. Большие файлы могут занять некоторое время.', 'busy');
    const started = performance.now();
    try {
      const bytes = new Uint8Array(await state.file.arrayBuffer());
      let output;
      if (state.mode === 'compress') {
        output = state.client.compress(bytes, {
          filename: state.file.name,
          level: elements.level.value,
          memory: elements.memory.value,
        });
        state.resultName = `${state.file.name}.mcmx`;
      } else {
        output = state.client.decompress(bytes, { maxOutputSize: Number(elements.maxOutput.value) });
        const archivedName = state.client.lastFilename || state.file.name.replace(/\.mcmx$/i, '');
        state.resultName = archivedName || 'output.bin';
      }
      const elapsed = ((performance.now() - started) / 1000).toFixed(3);
      state.result = output;
      elements.resultName.textContent = state.resultName;
      const direction = state.mode === 'compress' ? '→' : '→';
      const ratio = bytes.length ? ` · ${(output.length / bytes.length * 100).toFixed(2)}%` : '';
      elements.resultStats.textContent = `${formatBytes(bytes.length)} ${direction} ${formatBytes(output.length)}${ratio} · ${elapsed}s`;
      elements.result.hidden = false;
      elements.download.onclick = downloadResult;
      setStatus(state.mode === 'compress' ? 'Архив создан и готов к скачиванию.' : 'Файл восстановлен и готов к скачиванию.');
    } catch (error) {
      setStatus(error.message || String(error), 'error');
    } finally {
      state.busy = false;
      elements.run.disabled = false;
      elements.runLabel.textContent = state.mode === 'compress' ? 'Сжать файл' : 'Распаковать архив';
    }
  }

  function downloadResult() {
    if (!state.result) return;
    const blob = new Blob([state.result], { type: 'application/octet-stream' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = state.resultName || 'mcmx-output.bin';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  elements.file.addEventListener('change', () => chooseFile(elements.file.files[0]));
  elements.compress.addEventListener('click', () => setMode('compress'));
  elements.decompress.addEventListener('click', () => setMode('decompress'));
  elements.run.addEventListener('click', run);
  for (const eventName of ['dragenter', 'dragover']) {
    elements.dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      if (!state.busy) elements.dropzone.classList.add('dragging');
    });
  }
  for (const eventName of ['dragleave', 'drop']) {
    elements.dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      elements.dropzone.classList.remove('dragging');
    });
  }
  elements.dropzone.addEventListener('drop', (event) => chooseFile(event.dataTransfer.files[0]));
  elements.dropzone.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      elements.file.click();
    }
  });

  setMode('compress');
  initialize();
})();
