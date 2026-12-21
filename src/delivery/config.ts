/**
 * Доставка контура: раскладка проекта → каталоги скиллов и MCP-записи.
 *
 * Чистые функции без Cordis: юнит-тесты проверяют их на временных деревьях,
 * а `index.ts` только монтирует результат. Источник адресов — проектный
 * `contour.json` с локальным оверлеем и `db-instances.yaml`; фактический
 * адрес 1c-db живёт в local-слое и принимается только как свой: совпал
 * realpath корня дерева и порт не занят живым чужим деревом (реестр
 * `proxies/<port>.json`).
 *
 * Раскладка одна — DSH (`.dsh/1c`); legacy-чтение ZCode снято после
 * перевода парка (Т10).
 * @module dsh-1c-contour/delivery/config
 */

import { accessSync, constants, lstatSync, readFileSync, statSync } from 'node:fs'
import { homedir } from 'node:os'
import { isAbsolute, join, normalize } from 'node:path'

import type { ContourProject } from '../contract.js'
import { LAYOUT_DIRS, resolvedPath, resolveProject } from '../paths.js'
import { readProxyOwner, treeIdentity } from '../tree.js'

/** Адрес 1c-db по умолчанию: локальный прокси тулкита. */
export const DEFAULT_DB_URL = 'http://127.0.0.1:6003/mcp'

/** Адрес станции правил обмена по умолчанию. */
export const DEFAULT_KD_URL = 'http://127.0.0.1:8060/mcp'

/** Имя инстанса 1c-db, годного в имя MCP-сервера и matcher гейта. */
const INSTANCE_NAME_RE = /^[a-z0-9_-]{1,64}$/

/** Канал изоляции прокси: 1c-mcp-toolkit уводит иное в default молча. */
const CHANNEL_RE = /^[A-Za-z0-9_-]{1,64}$/

/** Конфигурация одного MCP-сервера в терминах `@deepseek-ai/dsh-mcp-client`. */
export interface McpServerConfig {
  readonly serverName: string
  readonly transport: 'stdio' | 'streamable-http'
  readonly command?: string
  readonly args?: string[]
  readonly env?: Record<string, string>
  readonly url?: string
  readonly cwd?: string
  readonly startupTimeoutMs?: number
  readonly failOnStartupError?: boolean
  readonly reconnect?: ReconnectConfig
}

/**
 * Политика реконнекта: форма `@deepseek-ai/dsh-mcp-client` (неизвестный ключ
 * пакет отбивает исключением на монтировании, поэтому форма — копия, а не
 * вольная запись).
 */
export interface ReconnectConfig {
  readonly enabled?: boolean
  readonly initialDelayMs?: number
  readonly maxDelayMs?: number
  readonly maxAttempts?: number
}

/**
 * Бюджет ожидания поздней станции для HTTP-строк контура.
 *
 * Дефолт пакета — 10 попыток по 0.5–30 с (≈2,5 мин), затем `gave-up` и снятие
 * тулов; подъём стенда в типовом сценарии дольше. 120 попыток с потолком 30 с —
 * ≈57 мин при мгновенном отказе порта (до ≈88 мин, когда TCP молчит и каждая
 * попытка ждёт `startupTimeoutMs`). Мёртвый сервер всё равно снимается: вечных
 * «зомби»-тулов нет. Успешная связь живёт ≥`maxDelayMs` — счётчик попыток
 * сбрасывается, поэтому разрывы живой сессии переживаются.
 */
export const HTTP_RECONNECT: ReconnectConfig = Object.freeze({ maxAttempts: 120, maxDelayMs: 30_000 })

/** Строка доставки: идентификатор строки Loader и конфигурация сервера. */
export interface McpRow {
  readonly id: string
  readonly config: McpServerConfig
}

/** Окружение доставки: домашний каталог и подмены команд. */
export interface DeliveryEnv {
  /** Корень пакета контура: скрипты и скиллы. */
  readonly packageRoot: string
  /** Домашний каталог машины. */
  readonly home: string
  /**
   * Окружение процесса: `TESTPILOT_PYTHON` — интерпретатор testpilot,
   * `DSH_1C_TESTPILOT` — путь к скрипту testpilot.
   */
  readonly env?: NodeJS.ProcessEnv
}

/**
 * Каталог проектных данных контура — канон `.dsh/1c`.
 *
 * Проект на маркерах без конфига читается из того же каталога: отсутствующие
 * входы `readProject` пропускает, адреса берутся по умолчанию.
 * @param project - найденный проект контура.
 * @returns каталог, из которого читаются проектные файлы.
 */
export function dataDirOf(project: ContourProject): string {
  return join(project.root, '.dsh', '1c')
}

/** Чтение JSON-объекта; битый или отсутствующий файл — пустой объект. */
function readObject(text: string | null): Record<string, unknown> {
  if (text === null) return {}
  try {
    const parsed: unknown = JSON.parse(text)
    return typeof parsed === 'object' && parsed !== null && !Array.isArray(parsed)
      ? parsed as Record<string, unknown>
      : {}
  } catch {
    return {}
  }
}

/** Вложенный объект по ключу; не объект — пустой. */
function objectAt(source: Record<string, unknown>, key: string): Record<string, unknown> {
  const value = source[key]
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {}
}

/** Непустая строка из поля JSON. */
function stringAt(source: Record<string, unknown>, key: string): string | undefined {
  const value = source[key]
  return typeof value === 'string' && value !== '' ? value : undefined
}

/**
 * Исход верификации фактического адреса 1c-db.
 *
 * `own` — local принадлежит этому дереву: монтируется фактический url.
 * Остальные исходы недействительны как факт, и монтаж идёт по желаемому
 * url из `contour.json`: `foreign` — чужой root, `no-fact` — local нет,
 * в нём нет root либо его `desired_url` разошёлся с желанием,
 * `port-foreign` — порт по реестру занят живым чужим деревом; `url` —
 * адрес, чей порт занят (факт либо желаемый).
 */
export type DbFact =
  | { readonly kind: 'own'; readonly url: string; readonly desired: string }
  | { readonly kind: 'foreign'; readonly desired: string; readonly owner: string }
  | { readonly kind: 'no-fact'; readonly desired: string }
  | { readonly kind: 'port-foreign'; readonly desired: string; readonly owner: string; readonly url: string }

/**
 * Порт из url: явный либо эффективный по протоколу (80/443). Та же
 * семантика в `_url_port` python-зеркала: реестр читается по одному порту.
 * `null` — порт не определить.
 */
function urlPort(url: string): number | null {
  try {
    const parsed = new URL(url)
    if (parsed.port !== '') return Number(parsed.port)
    if (parsed.protocol === 'http:') return 80
    if (parsed.protocol === 'https:') return 443
    return null
  } catch {
    return null
  }
}

/**
 * Фактический адрес 1c-db с верификацией по дереву и реестру порта.
 *
 * Факт — `contour.local.json` с `desired_url`, совпавшим с желаемым, — живёт
 * в дереве и на порту: `root` обязан совпасть с realpath корня, а запись
 * реестра `proxies/<port>.json` не должна называть живое чужое дерево.
 * Порядок исходов: чужой root факта — `foreign` (адрес чужого дерева не
 * трогаем); порт факта либо желаемый порт занят живым чужим деревом —
 * `port-foreign`; свой root без применимого факта — `no-fact`; иначе `own`.
 * Решение «монтировать/пропустить» принимает доставка (Т3).
 * @param contour - содержимое `contour.json`.
 * @param local - содержимое `contour.local.json` (или `null`).
 * @param root - корень дерева проекта.
 * @param stateDir - корень состояния контура: реестр владельцев порта.
 * @returns типизированный исход; `url` есть только у `own`.
 */
export function actualDbUrl(
  contour: Readonly<Record<string, unknown>>,
  local: Readonly<Record<string, unknown>> | null,
  root: string,
  stateDir: string,
): DbFact {
  const desired = stringAt(objectAt(contour, '1c_db'), 'url') ?? DEFAULT_DB_URL
  const layer = local === null ? {} : objectAt(local, '1c_db')
  const url = stringAt(layer, 'url')
  const fact = url !== undefined && stringAt(layer, 'desired_url') === desired ? url : null
  const tree = treeIdentity(root)
  const factRoot = stringAt(layer, 'root')
  if (factRoot !== undefined) {
    const owner = resolvedPath(factRoot)
    if (owner !== tree.root) return { kind: 'foreign', desired, owner }
  }
  const checked = fact ?? desired
  const portOwner = readProxyOwner(stateDir, urlPort(checked))
  if (portOwner !== null) {
    const owner = resolvedPath(portOwner.root)
    if (owner !== tree.root) return { kind: 'port-foreign', desired, owner, url: checked }
  }
  if (factRoot === undefined || fact === null) return { kind: 'no-fact', desired }
  return { kind: 'own', url: fact, desired }
}

/** Адрес станции правил обмена из `contour.json`. */
export function kdUrl(contour: Readonly<Record<string, unknown>>): string {
  return stringAt(objectAt(contour, '1c_kd'), 'url') ?? DEFAULT_KD_URL
}

/** Привязать MCP-сессию тулкита к каналу прокси. */
export function channelUrl(url: string, channel: string): string {
  const separator = url.includes('?') ? '&' : '?'
  return `${url}${separator}channel=${channel}`
}

/** Ключ интерпретатора testpilot в `contour.json`. */
export const TESTPILOT_PYTHON_KEY = '1c.testpilot.python'

/** Переменная интерпретатора testpilot: уступает проектному ключу. */
export const TESTPILOT_PYTHON_ENV = 'TESTPILOT_PYTHON'

/** Источник, когда ни ключ, ни переменная не заданы и стандартных путей нет. */
export const TESTPILOT_PYTHON_UNSET = 'не задано'

/** Подсказка установки интерпретатора testpilot. */
export const TESTPILOT_INSTALL_HINT = 'scripts/install_testpilot.sh'

/** Стандартный интерпретатор venv — кандидат по умолчанию при исчерпании. */
const TESTPILOT_VENV = '.local/venvs/1c-testpilot/bin/python'

/** Стандартные интерпретаторы venv и pipx в порядке приоритета. */
const TESTPILOT_SOURCES: readonly (readonly [string, string])[] = [
  ['venv', TESTPILOT_VENV],
  ['pipx', '.local/pipx/venvs/1c-testpilot/bin/python'],
]

/** Результат выбора интерпретатора testpilot: кандидат, источник и отказ. */
export interface TestpilotPython {
  /** Путь-кандидат; при отказе — тот путь, который назван источником. */
  readonly python: string
  /** Откуда взят кандидат: ключ с файлом, переменная, venv/pipx либо «не задано». */
  readonly source: string
  /** Кандидат существует и исполняется (и вход контура читается). */
  readonly ok: boolean
  /** Причина отказа либо `null`, когда выбор годен. */
  readonly reason: string | null
}

/** Ошибка разбора JSON с позицией отказа (0-based, как у `JSONDecodeError.pos`). */
class PythonJsonFailure {
  readonly pos: number
  constructor(pos: number) {
    this.pos = pos
  }
}

/** Число JSON по грамматике python `NUMBER_RE`. */
const NUMBER_RE = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?/

/** Экранирование строки JSON — те же пары, что в python `json`. */
const JSON_ESCAPES: Readonly<Record<string, string>> = {
  '"': '"', '\\': '\\', '/': '/', b: '\b', f: '\f', n: '\n', r: '\r', t: '\t',
}

/**
 * Разбор JSON по правилам python `json.loads`.
 *
 * Нужен для паритета причины отказа: python отвергает BOM, сообщает
 * позицию первого отказа и принимает константы `NaN`/`Infinity`; `JSON.parse`
 * и `TextDecoder` ведут себя иначе. Возвращает значение либо бросает
 * {@link PythonJsonFailure} с позицией.
 * @param text - содержимое файла как строка.
 * @returns разобранное значение.
 */
function parsePythonJson(text: string): unknown {
  const length = text.length
  const fail = (pos: number): never => { throw new PythonJsonFailure(pos) }
  const isSpace = (char: string): boolean =>
    char === ' ' || char === '\t' || char === '\n' || char === '\r'
  const skipSpace = (start: number): number => {
    let index = start
    while (index < length && isSpace(text.charAt(index))) index += 1
    return index
  }
  const isHex = (char: string): boolean => /^[0-9A-Fa-f]$/.test(char)
  const parseString = (start: number): { value: string; end: number } => {
    let index = start + 1
    let value = ''
    for (;;) {
      if (index >= length) fail(start)
      const char = text.charAt(index)
      if (char === '"') return { value, end: index + 1 }
      if (char === '\\') {
        if (index + 1 >= length) fail(start)
        const escape = text.charAt(index + 1)
        if (escape === 'u') {
          for (let offset = 2; offset < 6; offset += 1) {
            if (!isHex(text.charAt(index + offset))) fail(index + 1)
          }
          value += String.fromCharCode(Number.parseInt(text.slice(index + 2, index + 6), 16))
          index += 6
          continue
        }
        const decoded = JSON_ESCAPES[escape]
        if (decoded === undefined) fail(index)
        value += decoded
        index += 2
        continue
      }
      if (text.charCodeAt(index) < 0x20) fail(index)
      value += char
      index += 1
    }
  }
  const parseValue = (start: number): { value: unknown; end: number } => {
    if (start >= length) fail(start)
    const char = text.charAt(start)
    if (char === '"') return parseString(start)
    if (char === '{') return parseObject(start + 1)
    if (char === '[') return parseArray(start + 1)
    if (text.startsWith('true', start)) return { value: true, end: start + 4 }
    if (text.startsWith('false', start)) return { value: false, end: start + 5 }
    if (text.startsWith('null', start)) return { value: null, end: start + 4 }
    const number = NUMBER_RE.exec(text.slice(start))
    if (number !== null) return { value: Number(number[0]), end: start + number[0].length }
    if (text.startsWith('NaN', start)) return { value: Number.NaN, end: start + 3 }
    if (text.startsWith('Infinity', start)) return { value: Number.POSITIVE_INFINITY, end: start + 8 }
    if (text.startsWith('-Infinity', start)) return { value: Number.NEGATIVE_INFINITY, end: start + 9 }
    return fail(start)
  }
  const parseObject = (start: number): { value: unknown; end: number } => {
    let index = skipSpace(start)
    const object = Object.create(null) as Record<string, unknown>
    if (text.charAt(index) === '}') return { value: object, end: index + 1 }
    if (text.charAt(index) !== '"') fail(index)
    for (;;) {
      const key = parseString(index)
      index = skipSpace(key.end)
      if (text.charAt(index) !== ':') fail(index)
      index = skipSpace(index + 1)
      const value = parseValue(index)
      object[key.value] = value.value
      index = skipSpace(value.end)
      if (text.charAt(index) === '}') return { value: object, end: index + 1 }
      if (text.charAt(index) !== ',') fail(index)
      const comma = index
      index = skipSpace(index + 1)
      if (text.charAt(index) === '}') fail(comma)
      if (text.charAt(index) !== '"') fail(index)
    }
  }
  const parseArray = (start: number): { value: unknown; end: number } => {
    let index = skipSpace(start)
    const array: unknown[] = []
    if (text.charAt(index) === ']') return { value: array, end: index + 1 }
    for (;;) {
      const value = parseValue(index)
      array.push(value.value)
      index = skipSpace(value.end)
      if (text.charAt(index) === ']') return { value: array, end: index + 1 }
      if (text.charAt(index) !== ',') fail(index)
      const comma = index
      index = skipSpace(index + 1)
      if (text.charAt(index) === ']') fail(comma)
    }
  }
  if (text.startsWith('\uFEFF')) fail(0)
  let index = skipSpace(0)
  const parsed = parseValue(index)
  index = skipSpace(parsed.end)
  if (index !== length) fail(index)
  return parsed.value
}

/** Строка и колонка позиции отказа — та же формула, что у `JSONDecodeError`. */
function jsonLineColumn(text: string, pos: number): { line: number; column: number } {
  let line = 1
  let lineStart = 0
  for (let index = 0; index < pos && index < text.length; index += 1) {
    if (text.charAt(index) === '\n') {
      line += 1
      lineStart = index + 1
    }
  }
  return { line, column: pos - lineStart + 1 }
}

/** Разобранный `contour.json` по общей раскладке; `error` — причина отказа. */
function testpilotContourKey(root: string): { value: string; label: string | null; error: string | null } {
  let hit: { path: string; label: string } | null = null
  for (const dir of LAYOUT_DIRS) {
    const path = join(root, dir, 'contour.json')
    try {
      lstatSync(path)
    } catch {
      continue
    }
    hit = { path, label: `${dir}/contour.json` }
    break
  }
  if (hit === null) return { value: '', label: null, error: null }
  const { path, label } = hit
  let stats
  try {
    stats = statSync(path)
  } catch {
    return { value: '', label, error: `${label}: не читается` }
  }
  if (!stats.isFile()) return { value: '', label, error: `${label}: не читается` }
  let text: string
  try {
    // Строгое UTF-8: не-UTF8 вход — нечитаемый, а не подмена символов.
    // BOM сохраняется: python json.loads его отвергает, а TextDecoder
    // по умолчанию снял бы его молча.
    text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(readFileSync(path))
  } catch {
    return { value: '', label, error: `${label}: не читается` }
  }
  let parsed: unknown
  try {
    parsed = parsePythonJson(text)
  } catch (error: unknown) {
    if (!(error instanceof PythonJsonFailure)) throw error
    const { line, column } = jsonLineColumn(text, error.pos)
    return { value: '', label, error: `${label}: не разобран (${line}:${column})` }
  }
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    return { value: '', label, error: `${label}: не объект — ожидался словарь` }
  }
  const data = parsed as Record<string, unknown>
  const section = objectAt(objectAt(data, '1c'), 'testpilot')
  if ('python' in section && typeof section['python'] !== 'string') {
    return { value: '', label, error: `${label}: ${TESTPILOT_PYTHON_KEY}: значение не строка` }
  }
  const raw = section['python']
  return { value: typeof raw === 'string' ? raw.trim() : '', label, error: null }
}

/** Путь из ключа/переменной: `~` и `~/` раскрываются, относительный — от корня. */
function testpilotPath(value: string, root: string, home: string): string {
  const text = value.trim()
  const expanded = text === '~' || text.startsWith('~/') ? `${home}${text.slice(1)}` : text
  const path = isAbsolute(expanded) ? expanded : join(root, expanded)
  return normalize(path)
}

/** Причина негодности пути (не существует/не исполняется) либо `null`. */
function testpilotPathProblem(path: string): string | null {
  try {
    if (!statSync(path).isFile()) return 'путь не существует'
  } catch (error: unknown) {
    // `Path.is_file` молча даёт False для отсутствия/не-каталога/битой
    // ссылки/цикла; прочие OSError (нет доступа, слишком длинное имя)
    // пробрасываются наружу и становятся «путь не проверяется».
    const code = (error as NodeJS.ErrnoException).code
    if (code === 'ENOENT' || code === 'ENOTDIR' || code === 'EBADF' || code === 'ELOOP'
      || code === 'ERR_INVALID_ARG_VALUE') {
      return 'путь не существует'
    }
    const message = error instanceof Error ? error.message : String(error)
    return `путь не проверяется: ${message}`
  }
  try {
    accessSync(path, constants.X_OK)
  } catch {
    return 'файл не исполняется'
  }
  return null
}

/**
 * Правило выбора интерпретатора testpilot (Г2 спеки worktree-test-python).
 *
 * Повторяет `resolve_testpilot_python` из `scripts/contour_paths.py`: ключ
 * `1c.testpilot.python` из `contour.json` по раскладке `.dsh/1c` → `.dsh`,
 * затем `TESTPILOT_PYTHON`, затем существующие стандартные venv и pipx.
 * Поиска по `PATH` нет; пустое значение — «не задано». Явно заданный
 * негодный путь остаётся кандидатом и к следующему источнику не ведёт;
 * битый/нечитаемый `contour.json` — отказ с именем файла, кандидат — по
 * оставшимся источникам; исчерпание — подсказка `scripts/install_testpilot.sh`
 * и кандидат стандартного venv.
 * @param root - корень дерева проекта.
 * @param options - окружение процесса и домашний каталог.
 * @returns путь-кандидат, источник и причина отказа.
 */
export function resolveTestpilotPython(
  root: string,
  options: { readonly env?: NodeJS.ProcessEnv; readonly home?: string } = {},
): TestpilotPython {
  const environment = options.env ?? process.env
  const envHome = environment['HOME']
  const home = options.home ?? (typeof envHome === 'string' && envHome !== '' ? envHome : homedir())
  const standards = TESTPILOT_SOURCES.map(
    ([label, relative]) => [label, normalize(join(home, relative))] as const,
  )
  const defaultPython = normalize(join(home, TESTPILOT_VENV))

  const key = testpilotContourKey(root)
  if (key.label !== null && key.error === null && key.value !== '') {
    const source = `${key.label}: ${TESTPILOT_PYTHON_KEY}`
    const candidate = testpilotPath(key.value, root, home)
    const problem = testpilotPathProblem(candidate)
    if (problem === null) return { python: candidate, source, ok: true, reason: null }
    return {
      python: candidate,
      source,
      ok: false,
      reason: `${TESTPILOT_PYTHON_KEY}: ${problem}: ${candidate}`,
    }
  }

  const envRaw = environment[TESTPILOT_PYTHON_ENV]
  const envValue = typeof envRaw === 'string' ? envRaw.trim() : ''
  if (envValue !== '') {
    const candidate = testpilotPath(envValue, root, home)
    const problem = testpilotPathProblem(candidate)
    let reason = key.error
    if (problem !== null) {
      const envReason = `${TESTPILOT_PYTHON_ENV}: ${problem}: ${candidate}`
      reason = reason !== null ? `${reason}; ${envReason}` : envReason
    }
    if (reason !== null) return { python: candidate, source: TESTPILOT_PYTHON_ENV, ok: false, reason }
    return { python: candidate, source: TESTPILOT_PYTHON_ENV, ok: true, reason: null }
  }

  for (const [source, candidate] of standards) {
    if (testpilotPathProblem(candidate) !== null) continue
    if (key.error !== null) return { python: candidate, source, ok: false, reason: key.error }
    return { python: candidate, source, ok: true, reason: null }
  }

  const missing = `интерпретатор testpilot не найден — поставь: ${TESTPILOT_INSTALL_HINT}`
  return {
    python: defaultPython,
    source: TESTPILOT_PYTHON_UNSET,
    ok: false,
    reason: key.error !== null ? `${key.error}; ${missing}` : missing,
  }
}

/** Инстанс мультистенда: имя сервера и канал. */
export interface DbInstance {
  readonly name: string
  readonly channel: string
}

/** Разбор строки `key: value` минимального YAML. */
function yamlScalar(raw: string): string {
  const text = raw.trim()
  if (text === '') return ''
  if (text.length >= 2 && text.startsWith(text[0] ?? '') && (text[0] === "'" || text[0] === '"') && text.endsWith(text[0] ?? '')) {
    return text.slice(1, -1)
  }
  return text
}

/**
 * Разбор `db-instances.yaml` — минимальный строгий поднабор YAML.
 *
 * Повторяет `parse_instances_at` из `scripts/contour_paths.py`: блок
 * `instances:`, записи с отступом, скаляры. Имя или канал вне допустимого
 * набора — ошибка: сервер вне matcher гейта был бы тихим обходом
 * прод-блокировки.
 * @param text - содержимое файла.
 * @returns записи в порядке объявления.
 * @throws Error с путём и строкой, когда файл не разобран или имя негодно.
 */
export function parseDbInstances(text: string): DbInstance[] {
  const instances: { name: string; channel: string }[] = []
  let inBlock = false
  let current: { name: string; channel: string } | null = null
  for (const [index, line] of text.split('\n').entries()) {
    if (line.includes('\t')) throw new Error(`строка ${index + 1}: табуляция в YAML — отбивай пробелами`)
    if (line.trim() === '' || line.trimStart().startsWith('#')) continue
    const indent = line.length - line.trimStart().length
    const content = line.trim()
    if (indent === 0) {
      if (content === 'instances:') inBlock = true
      else if (inBlock) break
      continue
    }
    if (!inBlock) continue
    if (indent <= 2 && content.endsWith(':')) {
      current = { name: content.slice(0, -1).trim(), channel: '' }
      instances.push(current)
      continue
    }
    if (current !== null && content.includes(':')) {
      const [key = '', ...rest] = content.split(':')
      if (key.trim() === 'channel') current.channel = yamlScalar(rest.join(':'))
    }
  }
  return instances.map((instance) => {
    if (!INSTANCE_NAME_RE.test(instance.name)) {
      throw new Error(
        `имя инстанса ${JSON.stringify(instance.name)} вне [a-z0-9_-]{1,64} — `
        + 'сервер 1c-db-<имя> не попал бы в matcher mcp-гейта',
      )
    }
    const channel = instance.channel === '' ? instance.name : instance.channel
    if (!CHANNEL_RE.test(channel)) {
      throw new Error(`канал ${JSON.stringify(channel)} инстанса ${instance.name} вне [A-Za-z0-9_-]{1,64}`)
    }
    return { name: instance.name, channel }
  })
}

/**
 * Чтение файла как текста; отсутствующий или нечитаемый файл — `null`.
 * @param path - путь файла.
 * @returns содержимое либо `null`.
 */
export function readTextFile(path: string): string | null {
  try {
    return readFileSync(path, 'utf8')
  } catch {
    return null
  }
}

/** Объявленный шаринг базы: одна строка realpath в `.dsh/1c/db-share`. */
export type DbShare =
  | { readonly kind: 'absent' }
  | { readonly kind: 'owner'; readonly root: string }
  | { readonly kind: 'broken'; readonly reason: string; readonly root?: string }

/**
 * Разбор `db-share`: одна строка realpath корня дерева-владельца.
 *
 * Пустой файл, несколько строк и относительный путь — битый вход: решение
 * назовёт причину и не будет угадывать адрес.
 * @param text - содержимое файла либо `null`, когда файла нет.
 * @returns объявленный владелец либо причина негодности.
 */
function parseDbShare(text: string | null): DbShare {
  if (text === null) return { kind: 'absent' }
  const lines = text.split(/\r?\n/).map((line) => line.trim()).filter((line) => line !== '')
  if (lines.length === 0) return { kind: 'broken', reason: 'пустой файл' }
  if (lines.length > 1) {
    return { kind: 'broken', reason: `ожидалась одна строка realpath, строк: ${lines.length}` }
  }
  const line = lines[0] ?? ''
  if (!isAbsolute(line)) return { kind: 'broken', reason: 'ожидалась абсолютная строка realpath', root: line }
  return { kind: 'owner', root: resolvedPath(line) }
}

/**
 * Прочитать `db-share` с диска: нет файла — `absent`, прочая ошибка чтения
 * (каталог вместо файла, права) — `broken`, и решение пропустит строки.
 * @param path - путь `db-share`.
 * @returns объявленный владелец либо причина негодности.
 */
export function readDbShare(path: string): DbShare {
  let text: string
  try {
    text = readFileSync(path, 'utf8')
  } catch (error: unknown) {
    const code = (error as NodeJS.ErrnoException).code
    if (code === 'ENOENT') return { kind: 'absent' }
    const message = error instanceof Error ? error.message : String(error)
    return { kind: 'broken', reason: `не читается (${code ?? 'ошибка'}): ${message}` }
  }
  return parseDbShare(text)
}

/** Что прочитано из проекта: конфиг, оверлей, инстансы и объявленный шаринг. */
export interface ProjectReading {
  /** Каталог, из которого прочитаны входы: `mcpRows` берёт из него профили. */
  readonly dataDir: string
  readonly contour: Readonly<Record<string, unknown>>
  readonly local: Readonly<Record<string, unknown>> | null
  /** Инстансы мультистенда; пусто в моно-режиме. */
  readonly instances: readonly DbInstance[]
  /** Объявленный шаринг базы; `absent` — файла нет. */
  readonly share: DbShare
  /** Причины, по которым файл пропущен (для журнала и doctor). */
  readonly problems: readonly string[]
}

/**
 * Прочитать проектные входы через переданный доступ к файлам.
 *
 * Доступ подменяем, чтобы тесты не трогали диск и видели ровно нужный набор.
 * `db-share` читается с диска отдельно: только errno отличает отсутствие
 * файла (`absent`) от нечитаемого входа (`broken`), а подменённый ридер
 * отдаёт `null` на любую ошибку.
 * @param dataDir - каталог проектных данных.
 * @param read - чтение файла как текста либо `null`.
 * @returns разобранные входы и список проблем.
 */
export function readProject(
  dataDir: string,
  read: (path: string) => string | null,
): ProjectReading {
  const problems: string[] = []
  const contourText = read(join(dataDir, 'contour.json'))
  const contour = readObject(contourText)
  if (contourText !== null && Object.keys(contour).length === 0) {
    problems.push('contour.json: не разобран — адреса MCP взяты по умолчанию')
  }
  const localText = read(join(dataDir, 'contour.local.json'))
  const local = localText === null ? null : readObject(localText)
  const share = readDbShare(join(dataDir, 'db-share'))
  const instancesText = read(join(dataDir, 'db-instances.yaml'))
  let instances: DbInstance[] = []
  if (instancesText !== null) {
    try {
      instances = parseDbInstances(instancesText)
    } catch (error: unknown) {
      problems.push(`db-instances.yaml: ${error instanceof Error ? error.message : String(error)}`)
    }
  }
  const seen = new Set<string>()
  const unique = instances.filter((instance) => {
    if (seen.has(instance.name)) {
      problems.push(`db-instances.yaml: инстанс ${instance.name} объявлен дважды — второй пропущен`)
      return false
    }
    seen.add(instance.name)
    return true
  })
  return { dataDir, contour, local, instances: unique, share, problems }
}

/** Причина, по которой строки базы не монтируются. */
export type DbSkipCause = 'no-stand' | 'port-foreign' | 'foreign-local' | 'share-broken'

/** Решение доставки по строкам базы `1c-db*` одного дерева. */
export type DbDecision =
  | { readonly kind: 'own'; readonly url: string; readonly desired: string }
  | { readonly kind: 'share'; readonly url: string; readonly owner: string; readonly desired: string }
  | { readonly kind: 'desired'; readonly url: string }
  | {
      readonly kind: 'skip'
      readonly cause: DbSkipCause
      /** Адрес, который дерево ожидало: свой факт, url владельца либо желаемый. */
      readonly url: string
      /** Порт этого адреса; `null` — порт не определить. */
      readonly port: number | null
      /** Живой владелец порта по реестру; `null` — порт свободен. */
      readonly portOwner: string | null
      /** Дерево, названное причиной: чужой local, живой владелец порта или db-share. */
      readonly owner: string | null
      readonly reason: string
    }

/** Каталог существует и является каталогом. */
function isDirectory(path: string): boolean {
  try {
    return statSync(path).isDirectory()
  } catch {
    return false
  }
}

/** Живой владелец порта url по реестру; `null` — порт свободен. */
function livePortOwner(stateDir: string, url: string): string | null {
  const owner = readProxyOwner(stateDir, urlPort(url))
  return owner === null ? null : resolvedPath(owner.root)
}

/** Решение-пропуск: причина, ожидаемый адрес, порт и его живой владелец. */
function skipDecision(
  cause: DbSkipCause,
  url: string,
  reason: string,
  owner: string | null,
  stateDir: string,
): DbDecision {
  return {
    kind: 'skip',
    cause,
    url,
    port: urlPort(url),
    portOwner: livePortOwner(stateDir, url),
    owner,
    reason,
  }
}

/**
 * Решение по `db-share`: url владельца, если его факт или желание резолвится.
 *
 * Владелец обязан существовать и быть проектом 1С в точности своим корнем:
 * `db-share` пишется realpath'ом корня. Отказ называется причиной — битый
 * шаринг не превращается в догадку о желаемом url.
 * @param ownRoot - корень шарящего дерева.
 * @param ownDesired - желаемый url шарящего дерева (для skip-заметки).
 * @param shareRoot - realpath владельца из `db-share`.
 * @param stateDir - корень состояния: реестр владельцев порта.
 * @param read - чтение файлов владельца.
 * @returns шаринг с url владельца либо пропуск с причиной.
 */
function resolveShare(
  ownRoot: string,
  ownDesired: string,
  shareRoot: string,
  stateDir: string,
  read: (path: string) => string | null,
): DbDecision {
  if (shareRoot === ownRoot) {
    return skipDecision('share-broken', ownDesired, 'db-share указывает на само дерево', shareRoot, stateDir)
  }
  if (!isDirectory(shareRoot)) {
    return skipDecision(
      'share-broken',
      ownDesired,
      `db-share: владелец ${shareRoot} не существует`,
      shareRoot,
      stateDir,
    )
  }
  const ownerProject = resolveProject(shareRoot)
  if (ownerProject === null || ownerProject.root !== shareRoot) {
    return skipDecision('share-broken', ownDesired, `db-share: ${shareRoot} не проект 1С`, shareRoot, stateDir)
  }
  const ownerReading = readProject(dataDirOf(ownerProject), read)
  const fact = actualDbUrl(ownerReading.contour, ownerReading.local, shareRoot, stateDir)
  if (fact.kind === 'own') return { kind: 'share', url: fact.url, owner: shareRoot, desired: ownDesired }
  if (fact.kind === 'no-fact') {
    if (treeIdentity(shareRoot).kind === 'worktree') {
      return skipDecision(
        'share-broken',
        fact.desired,
        `db-share: владелец-ворктри ${shareRoot} без действительного факта`,
        shareRoot,
        stateDir,
      )
    }
    return { kind: 'share', url: fact.desired, owner: shareRoot, desired: ownDesired }
  }
  if (fact.kind === 'foreign') {
    return skipDecision(
      'share-broken',
      fact.desired,
      `db-share: local владельца ${shareRoot} принадлежит дереву ${fact.owner}`,
      fact.owner,
      stateDir,
    )
  }
  return skipDecision(
    'share-broken',
    fact.url,
    `db-share: порт владельца ${shareRoot} занят живым стендом дерева ${fact.owner}`,
    fact.owner,
    stateDir,
  )
}

/**
 * Решение по строкам базы на агента: own → share → desired → skip.
 *
 * Порядок закреплён спекой: свой верифицированный факт сильнее шаринга;
 * `db-share` — явное объявление и даёт url владельца; основное дерево без
 * факта монтирует желаемый url, только если порт свободен или принадлежит
 * этому дереву; ворктри без своего стенда и любой чужой живой порт —
 * пропуск с причиной. Битый вход (`db-share`, foreign local) пропускается,
 * а не угадывается.
 * @param project - найденный проект контура.
 * @param reading - прочитанные проектные входы.
 * @param stateDir - корень состояния: реестр владельцев порта.
 * @param read - чтение файлов владельца из `db-share` (по умолчанию с диска).
 * @returns типизированное решение; url есть у каждого исхода.
 */
export function resolveDb(
  project: ContourProject,
  reading: ProjectReading,
  stateDir: string,
  read: (path: string) => string | null = readTextFile,
): DbDecision {
  const tree = treeIdentity(project.root)
  const fact = actualDbUrl(reading.contour, reading.local, project.root, stateDir)
  const desired = fact.desired
  if (fact.kind === 'own') return { kind: 'own', url: fact.url, desired }
  if (reading.share.kind === 'broken') {
    return skipDecision(
      'share-broken',
      desired,
      `db-share: ${reading.share.reason}`,
      reading.share.root ?? null,
      stateDir,
    )
  }
  if (reading.share.kind === 'owner') {
    return resolveShare(tree.root, desired, reading.share.root, stateDir, read)
  }
  if (fact.kind === 'port-foreign') {
    return skipDecision(
      'port-foreign',
      fact.url,
      `порт ${urlPort(fact.url) ?? '?'} занят живым стендом дерева ${fact.owner}`,
      fact.owner,
      stateDir,
    )
  }
  if (tree.kind === 'worktree') {
    if (fact.kind === 'foreign') {
      return skipDecision(
        'foreign-local',
        desired,
        `local принадлежит дереву ${fact.owner}, а не этому`,
        fact.owner,
        stateDir,
      )
    }
    return skipDecision('no-stand', desired, 'ворктри без своего стенда и без db-share', null, stateDir)
  }
  // Основное дерево/отдельный проект с чужим local: факт не принят, но
  // реестр проверяем отдельно — желаемый url мог занять чужой стенд.
  if (fact.kind === 'foreign') {
    const portOwner = livePortOwner(stateDir, desired)
    if (portOwner !== null && portOwner !== tree.root) {
      return skipDecision(
        'port-foreign',
        desired,
        `порт ${urlPort(desired) ?? '?'} занят живым стендом дерева ${portOwner}`,
        portOwner,
        stateDir,
      )
    }
  }
  return { kind: 'desired', url: desired }
}

/**
 * Заметка в контекст сессии о базе: пропуск строк или шаринг.
 *
 * При own/desired заметки нет. Пропуск называет дерево (подпись
 * `treeIdentity`), ожидаемый url/корень, живого владельца порта по реестру
 * либо «порт свободен» и команду подъёма `start_1c_db.sh <корень дерева>`;
 * поднять стенд может оператор или агент вручную — доставка станции не
 * поднимает. При share — чей стенд используется и что свой поднятый стенд
 * выводит дерево из шаринга со следующей сессии.
 * @param decision - решение по строкам базы.
 * @param root - корень дерева.
 * @returns текст заметки либо `null`, когда сообщать нечего.
 */
export function standNote(decision: DbDecision, root: string): string | null {
  if (decision.kind === 'own' || decision.kind === 'desired') return null
  const tree = treeIdentity(root)
  if (decision.kind === 'share') {
    const owner = treeIdentity(decision.owner)
    return [
      `База 1С взята по шарингу: ${tree.label} ${tree.root} использует стенд ${owner.label} ${owner.root}.`,
      `Адрес стенда владельца: ${decision.url}.`,
      `Свой поднятый стенд выводит дерево из шаринга со следующей сессии: start_1c_db.sh ${tree.root}.`,
      'Свой стенд оператор или агент поднимает вручную; доставка станции не поднимает.',
    ].join('\n')
  }
  const port = decision.port === null ? 'порт не определён' : `порт ${decision.port}`
  const occupied = decision.portOwner === null
    ? `${port} свободен`
    : decision.portOwner === tree.root
      ? `${port} держит прокси этого дерева`
      : `${port} занят живым стендом дерева ${decision.portOwner}`
  return [
    `Строки базы 1С не смонтированы: ${tree.label} ${tree.root}.`,
    `Причина: ${decision.reason}.`,
    `Ожидался ${decision.url}; ${occupied}.`,
    `Поднять свой стенд — start_1c_db.sh ${tree.root}; это делает оператор или агент вручную; `
      + 'доставка станции не поднимает.',
  ].join('\n')
}

/**
 * MCP-записи доставки для проекта.
 *
 * Состав: `1c-testpilot` (stdio, профили проекта), `1c-db` (HTTP, адрес
 * проекта) и `1c-kd` (HTTP). Мультистенд добавляет `1c-db-<имя>` с
 * `?channel=…`; запись `1c-db` остаётся за main, дубля `1c-db-main` нет.
 * `1c-testpilot` запускается выбранным интерпретатором testpilot с путём
 * скрипта аргументом: shebang интерпретатор не выбирает. При отказе
 * резолвера команда — его путь-кандидат без подмены.
 * При `skip` не монтируются `1c-db*` и `1c-testpilot` (его профиль смотрит
 * в базу дерева), `1c-kd` остаётся. Unica сюда не входит: её MCP-инструменты
 * поднимает upstream-плагин в профиле DSH (docs/UNICA.md).
 * @param project - найденный проект контура.
 * @param reading - прочитанные проектные входы.
 * @param env - домашний каталог и подмены команд.
 * @param decision - решение по строкам базы из {@link resolveDb}.
 * @returns строки доставки в стабильном порядке.
 */
export function mcpRows(
  project: ContourProject,
  reading: ProjectReading,
  env: DeliveryEnv,
  decision: DbDecision,
): McpRow[] {
  const home = env.home
  const processEnv = env.env ?? {}
  // Абсолютный путь установки testpilot: PATH хоста может не содержать
  // ~/.local/bin (systemd user service), команда по имени не стартует.
  // Подмена команды — DSH_1C_TESTPILOT.
  const testpilot = processEnv['DSH_1C_TESTPILOT'] ?? join(home, '.local', 'bin', '1c-testpilot')
  // Интерпретатор — тем же правилом, что run_e2e.sh: ключ contour.json,
  // TESTPILOT_PYTHON, стандартные venv/pipx; отказ оставляет кандидата.
  const testpilotPython = resolveTestpilotPython(project.root, { env: processEnv, home })
  // Helper HTML-полей testpilot: путь Testpilot.epf задаёт только окружение
  // хоста; исполнение кода, запросов, метаданных и функций остаётся выключенным.
  const codeEpf = processEnv['TC1C_CODE_EPF']
  const db = decision.url
  const kd = kdUrl(reading.contour)
  const profiles = join(reading.dataDir, 'testpilot', 'profiles.yaml')
  const mountDb = decision.kind !== 'skip'

  const rows: McpRow[] = []
  if (mountDb) {
    rows.push({
      id: 'mcp-1c-testpilot',
      config: {
        serverName: '1c-testpilot',
        transport: 'stdio',
        command: testpilotPython.python,
        args: [testpilot],
        cwd: project.root,
        env: {
          TC1C_TRANSPORT: 'stdio',
          TC1C_PROFILES_FILE: profiles,
          TC1C_CODE_EXECUTION: 'false',
          TC1C_QUERY_EXECUTION: 'false',
          TC1C_METADATA: 'false',
          TC1C_FUNCTIONS: 'false',
          TC1C_FORM_DETAILS: 'true',
          ...(codeEpf ? { TC1C_CODE_EPF: codeEpf } : {}),
        },
        startupTimeoutMs: 15_000,
      },
    })
    rows.push({
      id: 'mcp-1c-db',
      config: { serverName: '1c-db', transport: 'streamable-http', url: db, startupTimeoutMs: 15_000, reconnect: HTTP_RECONNECT },
    })
  }
  rows.push({
    id: 'mcp-1c-kd',
    config: { serverName: '1c-kd', transport: 'streamable-http', url: kd, startupTimeoutMs: 15_000, reconnect: HTTP_RECONNECT },
  })
  if (mountDb) {
    for (const instance of reading.instances) {
      rows.push({
        id: `mcp-1c-db-${instance.name}`,
        config: {
          serverName: `1c-db-${instance.name}`,
          transport: 'streamable-http',
          url: channelUrl(db, instance.channel),
          startupTimeoutMs: 15_000,
          reconnect: HTTP_RECONNECT,
        },
      })
    }
  }
  return rows
}

/**
 * Каталоги скиллов доставки.
 *
 * Контурные скиллы и три команды живут в пакете контура, вендоренные паки
 * проекта (стиль) — в раскладке `.dsh/1c/skills`. Скиллы Unica сюда не
 * входят: их монтирует upstream-плагин в профиле DSH.
 * @param packageRoot - корень пакета контура.
 * @param projectSkills - каталог вендоренных паков проекта; без него — только пакет.
 * @returns абсолютные корни для провайдера скиллов.
 */
export function skillDirs(packageRoot: string, projectSkills?: string): string[] {
  const dirs = [join(packageRoot, 'skills'), join(packageRoot, 'commands')]
  if (projectSkills !== undefined) dirs.push(projectSkills)
  return dirs
}

/** Домашний каталог по умолчанию (выделено для тестов). */
export function defaultHome(): string {
  return homedir()
}
