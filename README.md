# MCMX WASM

Порт [MCMX Compressor 0.85](https://github.com/MaximeCaty/MCMX-Compressor) на WebAssembly. Используется портированный C++17 mixed-context/arithmetic-coding core, а не подмена другим алгоритмом. Формат архива остаётся **MCMX 0.85** (`MCMARCHIVE`, version 0.85).

## Статус релиза `0.85.1-experimental.1`

Это experimental-упаковка текущего `actual-main`, а не прежнего варианта `policy45 + PGO`. В состав включён именно проверенный WASM с SHA-256 `f50dec0c459b67728ea3d91b6e5205351120efbe337ca3c855fb505ad29adf4f`. Версия `0.85.1-experimental.1` — версия пакета; формат архива по-прежнему MCMX 0.85, C ABI — 1.

На sealed 48-case holdout против original baseline суммарный размер архивов actual-main больше на **7 384 874 байта (+27,33%)**; timing смешанный и шумный. Обнаруженная корректность/cross-совместимость прошла: **192/192 directed decodes**, **2 040/2 040 self-roundtrips**, archive-hash mismatches **0**. Это результаты конкретного holdout, а не гарантия для произвольных данных. Подробности — в `RELEASE-NOTES.md`, `VALIDATION.md` и `validation/holdout-results.md`.

## Поддерживаемая область

- Сжатие и распаковка **одного файла** через memory API.
- **Single-threaded** WASM без pthreads.
- Временные файлы в MEMFS между C ABI и original core; API **не zero-copy**.
- Node.js 18+ и современные браузеры с WebAssembly.
- Уровни `store/z/t/f/m/h/x/s`, memory `auto` или `0..9`.

Многофайловые архивы отклоняются с `MCMX_ERROR_FORMAT`. Не заявляется полная совместимость с upstream multi-file, deduplication, внешними dictionary options или многопоточностью: эти возможности не реализованы и не проверены в данном memory API. Экспериментальные upstream `-memtest`/LZ4/LZSSE/VRolz paths не являются supported interface этого порта и не входят в validation scope; native binary предназначен только для reference/cross-тестов. `UPSTREAM.md` — справочный текст upstream, а не описание поддерживаемой здесь области.

## Что входит

- `core/` — портированный C++17 core и native reference CLI.
- `wasm/mcmx_wasm.h`, `wasm/mcmx_wasm.cpp` — C ABI memory → memory.
- `js/mcmx-client.js` — UMD-клиент для Node и браузера.
- `node/cli.js` — CLI `mcmx-wasm`.
- `web/` — локальный demo: выбор/drag-and-drop, сжатие, распаковка и скачивание.
- `tests/` — deterministic roundtrip, malformed-input regressions, native↔WASM cross-check и real Chromium E2E.

## Сборка

Требуются Node.js 18+, GCC с C++17 и Emscripten (`em++`). Активируйте SDK стандартным способом:

```bash
source /path/to/emsdk/emsdk_env.sh
npm run build:wasm
npm run build:native   # native reference CLI для cross-тестов
# или обе цели:
npm run build
```

Если SDK установлен в `/var/tmp/emsdk`, скрипт также проверит `/var/tmp/emsdk/emsdk_env.sh`. Иначе задайте переменную `EMSDK` или активируйте SDK самостоятельно.

Готовые файлы: `dist/mcmx.js`, `dist/mcmx.wasm`, `build/native/mcmx`. Native binary нужен только для reference/cross-тестов и не включается в npm tarball.

## Browser demo

```bash
npm run start
# откройте http://localhost:8080/web/
```

Можно задать `PORT` и `HOST`. Demo загружает WASM с того же origin; файлы обрабатываются в вкладке и не отправляются на сервер. HTTP server разрешает только GET/HEAD и отдаёт явно разрешённые файлы `web/`, `dist/mcmx.*` и `js/mcmx-client.js`, а не весь проект.

### Real browser E2E

Для этого опционального теста нужны Python 3 и Playwright for Python:

```bash
python3 -m pip install playwright
python3 -m playwright install chromium
npm run test:browser
```

Тест запускает отдельный временный server и настоящий headless Chromium, проверяет загрузку/MIME WASM, сжатие через UI, скачивание, точную распаковку, Unicode filename, совпадение архива с Node, обработку повреждённого входа и повторную работу после ошибки. HTTP 200 сам по себе не считается browser E2E.

## Node CLI

```bash
node node/cli.js -m0 input.bin output.mcmx
node node/cli.js d output.mcmx restored.bin
node node/cli.js --level high --memory auto input.bin output.mcmx
node node/cli.js --help
```

Уровни: `store=0`, `zip/z=1`, `turbo/t=2`, `fast/f=3`, `mid/m=4`, `high/h=5`, `max/x=6`, `simple/s=7`. Memory level: `auto` (`-1` в C ABI) или `0..9`; auto ограничен уровнем 6. `--max-output` задаёт hard limit распаковки, например `512MB`.

## JS API

```js
const fs = require('node:fs');
const MCMX = require('./js/mcmx-client.js');
const factory = require('./dist/mcmx.js');

const client = await MCMX.create(factory, {
  maxInputSize: 256 * 1024 * 1024,
  maxOutputSize: 512 * 1024 * 1024,
  // В браузере при другой раскладке файлов:
  // locateFile: (file) => new URL(`./dist/${file}`, import.meta.url).href,
});

const archive = client.compress(fs.readFileSync('input.bin'), {
  filename: 'input.bin',
  level: 'm',
  memory: 'auto',
});
const restored = client.decompress(archive, {
  maxOutputSize: 512 * 1024 * 1024,
});
console.log(client.lastFilename, restored.length);
```

`compress` и `decompress` принимают `Uint8Array`, `ArrayBuffer` или другой `ArrayBuffer` view и возвращают независимый `Uint8Array`. Ошибки native code превращаются в `MCMXError` с полем `code`:

| Code | Значение |
|---|---|
| 0 | `MCMX_OK` |
| 1 | Invalid argument |
| 2 | Invalid/unsupported archive |
| 3 | Configured size limit exceeded |
| 4 | Native runtime/format decoding error |
| 5 | Memory allocation or portable memory-budget error |

### C ABI

Заголовок: `wasm/mcmx_wasm.h`; ABI version — **1**, format version — **85**.

```c
int mcmx_compress(const uint8_t *input, size_t input_size,
                  const char *filename, int compression_level, int memory_level,
                  uint8_t **output, size_t *output_size);
int mcmx_decompress(const uint8_t *input, size_t input_size,
                    size_t max_output_size,
                    uint8_t **output, size_t *output_size);
void mcmx_free_buffer(uint8_t *buffer);
const char *mcmx_last_error(void);
const char *mcmx_last_filename(void);
unsigned mcmx_abi_version(void);
unsigned mcmx_format_version(void);
```

Возвращённый buffer принадлежит caller и освобождается через `mcmx_free_buffer`. Строки ошибок/имени действительны до следующего API call на том же thread. Пустой успешный result может иметь `output == NULL` и `output_size == 0`.

## Ресурсы и безопасность

- JS limits по умолчанию: input **256 MiB**, output **512 MiB**; их можно явно уменьшить. C ABI/wasm32 file limit — `0x7fffffff` bytes.
- Перед большими allocations кодек оценивает working set и применяет portable budget **1024 MiB**. Такой же cap применяется к filtered block size при распаковке. Например, типичный memory level 9 возвращает `MCMX_ERROR_MEMORY` вместо ожидаемого OOM-kill.
- Это conservative guard, а не гарантия для любого хоста: MEMFS, JS copies и codec working set занимают память одновременно. Для ограниченных устройств уменьшайте JS limits и memory level.
- Parser проверяет LEB128/EOF, payload bounds, metadata allocation counts, single-file segment coverage, dictionary headers/indices и filtered/output limits. Regression test сохраняет former ASan dictionary-crash reproducer.
- MCMX decoding **не аутентифицирует** архив. Структурные проверки не заменяют подпись/MAC; результат распаковки непроверенного архива следует считать недоверенным.

## Тесты

```bash
npm test                 # native unit/parser + short roundtrip + cross-check
npm run test:full        # все уровни, large fixture и API/error regressions
npm run test:native-unit:sanitize  # unit regressions с ASan/UBSan/LSan
npm run test:parser      # hostile metadata counts/prefixes и valid controls
npm run test:parser:sanitize  # те же parser tests с ASan/UBSan/LSan
npm run test:browser     # реальный Chromium; требует Playwright
```

Cross-check сравнивает native и WASM archives байт-в-байт, распаковывает архив каждой стороны другой стороной, проверяет deterministic output, basename handling, malformed/truncated input, multi-file rejection, output limits, range-decoder EOF, dictionary bounds regression и portable memory budget. Cross-check использует один и тот же портированный core с двух сторон, поэтому дополняется сохранёнными reference archives, а не считается самостоятельным доказательством совместимости с unchanged upstream.

`prepack` автоматически выполняет `npm run build && npm run test:full`, чтобы npm tarball не содержал stale WASM. Просмотр состава без запуска scripts:

```bash
npm pack --dry-run --ignore-scripts
```

## Портируемость и совместимость

Исправлены upstream-дефекты portability и reversible processing: fixed-width arithmetic, bounded stream seeks/reads, x86 markers, WAV16 detection/codec, unaligned loads и signed-shift UB. Defined-arithmetic Mixer change проверяется на byte identity архивов до/после изменения.

**WAV16 caveat:** upstream WAV16 был не reversible (sign bit/predictor не совпадали). Encoder и decoder здесь исправлены синхронно. Старые повреждённые WAV-архивы, созданные дефектной версией, не гарантированно восстанавливаются. Обычные MCMX 0.85 archives и сохранённые reference text fixtures проверяются на совместимость.

Build scripts не скрывают compiler diagnostics за `-w`; upstream-derived warning triage не следует принимать за утверждение о warning-free codebase.

## Лицензия

Исходные headers upstream объявляют **GPL version 3 or later**. См. `LICENSE` и сохранённые notices. При публикации сохраняйте уведомления и лицензию upstream.
