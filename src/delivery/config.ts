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

import { homedir } from 'node:os'
import { join } from 'node:path'

import type { ContourProject } from '../contract.js'
import { resolvedPath } from '../paths.js'
import { defaultStateDir } from '../state.js'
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
  /** Окружение процесса: подмена команды testpilot — `DSH_1C_TESTPILOT`. */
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
 * `port-foreign` — порт по реестру занят живым чужим деревом.
 */
export type DbFact =
  | { readonly kind: 'own'; readonly url: string; readonly desired: string }
  | { readonly kind: 'foreign'; readonly desired: string; readonly owner: string }
  | { readonly kind: 'no-fact'; readonly desired: string }
  | { readonly kind: 'port-foreign'; readonly desired: string; readonly owner: string }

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
  const portOwner = readProxyOwner(stateDir, urlPort(fact ?? desired))
  if (portOwner !== null) {
    const owner = resolvedPath(portOwner.root)
    if (owner !== tree.root) return { kind: 'port-foreign', desired, owner }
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

/** Что прочитано из проекта: конфиг, оверлей и инстансы. */
export interface ProjectReading {
  /** Каталог, из которого прочитаны входы: `mcpRows` берёт из него профили. */
  readonly dataDir: string
  readonly contour: Readonly<Record<string, unknown>>
  readonly local: Readonly<Record<string, unknown>> | null
  /** Инстансы мультистенда; пусто в моно-режиме. */
  readonly instances: readonly DbInstance[]
  /** Причины, по которым файл пропущен (для журнала и doctor). */
  readonly problems: readonly string[]
}

/**
 * Прочитать проектные входы через переданный доступ к файлам.
 *
 * Доступ подменяем, чтобы тесты не трогали диск и видели ровно нужный набор.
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
  return { dataDir, contour, local, instances: unique, problems }
}

/**
 * MCP-записи доставки для проекта.
 *
 * Состав: `1c-testpilot` (stdio, профили проекта), `1c-db` (HTTP, адрес
 * проекта) и `1c-kd` (HTTP). Мультистенд добавляет `1c-db-<имя>` с
 * `?channel=…`; запись `1c-db` остаётся за main, дубля `1c-db-main` нет.
 * Unica сюда не входит: её MCP-инструменты поднимает upstream-плагин в
 * профиле DSH (docs/UNICA.md).
 * @param project - найденный проект контура.
 * @param reading - прочитанные проектные входы.
 * @param env - домашний каталог и подмены команд.
 * @returns строки доставки в стабильном порядке.
 */
export function mcpRows(
  project: ContourProject,
  reading: ProjectReading,
  env: DeliveryEnv,
): McpRow[] {
  const home = env.home
  const processEnv = env.env ?? {}
  // Абсолютный путь установки testpilot: PATH хоста может не содержать
  // ~/.local/bin (systemd user service), команда по имени не стартует.
  // Подмена команды — DSH_1C_TESTPILOT.
  const testpilot = processEnv['DSH_1C_TESTPILOT'] ?? join(home, '.local', 'bin', '1c-testpilot')
  const fact = actualDbUrl(reading.contour, reading.local, project.root, defaultStateDir(processEnv))
  // Монтаж как до Т3: свой факт — фактический url, прочие исходы —
  // желаемый. Пропуск строк и заметка в сессию — следующий тикет.
  const db = fact.kind === 'own' ? fact.url : fact.desired
  const kd = kdUrl(reading.contour)
  const profiles = join(reading.dataDir, 'testpilot', 'profiles.yaml')

  const rows: McpRow[] = [
    {
      id: 'mcp-1c-testpilot',
      config: {
        serverName: '1c-testpilot',
        transport: 'stdio',
        command: testpilot,
        cwd: project.root,
        env: {
          TC1C_TRANSPORT: 'stdio',
          TC1C_PROFILES_FILE: profiles,
          TC1C_CODE_EXECUTION: 'false',
          TC1C_QUERY_EXECUTION: 'false',
          TC1C_METADATA: 'false',
          TC1C_FUNCTIONS: 'false',
        },
        startupTimeoutMs: 15_000,
      },
    },
    {
      id: 'mcp-1c-db',
      config: { serverName: '1c-db', transport: 'streamable-http', url: db, startupTimeoutMs: 15_000, reconnect: HTTP_RECONNECT },
    },
    {
      id: 'mcp-1c-kd',
      config: { serverName: '1c-kd', transport: 'streamable-http', url: kd, startupTimeoutMs: 15_000, reconnect: HTTP_RECONNECT },
    },
  ]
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