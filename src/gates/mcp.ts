/**
 * `mcp_gate` на DSH: изменяющие вызовы тест-контура в прод-контуре.
 *
 * Порт ZCode-гейта `mcp_gate`. Тест-контур (`1c-testpilot`, семейство
 * `1c-db`) даёт агенту доступ к живой базе: читающие инструменты безопасны,
 * меняющие данные или состояние сессии — нет. Прод-контур блокирует их до
 * эскалации, тест-контур пропускает, отсутствие признака считается продом.
 *
 * Контур проекта: явный маркер `contour` в раскладке (канон `.dsh/1c`,
 * затем промежуточная `.dsh`) со словом `test`/`prod`; при его отсутствии —
 * legacy-ключ `contour:` в `v8project*.yaml` (явный маркер совместимости);
 * иначе — локальность объявленной базы (файловая внутри дерева — `test`,
 * серверная или внешняя — `prod`). `db-share` делает контур строжайшим из
 * своего и владельца. Правило одно: гейт, doctor и стартер читают его зеркала.
 *
 * Второй гард — stand-замок: `launch_client` не поднимает второй клиент на
 * файловую базу профиля.
 * @module dsh-1c-contour/gates/mcp
 */

import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'

import type { ContourProject, GateCall, GateState, PreDecision } from '../contract.js'
import { contourPaths, mcpShortName } from '../contour.js'
import { readDbShare } from '../delivery/config.js'
import { describeHolder, resolveInfobaseConnection, withoutCredentials } from '../lock.js'
import { findLayoutFile, layoutDirOf, resolvedPath } from '../paths.js'

/** Имя правила в журнале решений. */
export const RULE = 'mcp-unsafe-gate'

/** Имя правила гарда stand-замка в журнале. */
export const STAND_RULE = 'stand-lock'

/** Опасные инструменты по умолчанию: сервер → короткие имена. */
export const DEFAULT_DANGEROUS: Readonly<Record<string, readonly string[]>> = {
  '1c-testpilot': [
    'tc_execute_code',
    'tc_execute_query',
    'tc_execute_custom_bsl_function',
    'tc_run_compatible_scenario',
  ],
  '1c-db': ['execute_code', 'submit_for_deanonymization', 'restart_1c_session', 'close_1c_session'],
}

/** Ключ `contour:` в файлах проекта. */
const CONTOUR_KEY_RE = /^\s*contour\s*:\s*['"]?([A-Za-zА-Яа-я]+)/m

/** REST-toolkit в bash: порт умолчания либо путь `/mcp` / `/api`. */
const TOOLKIT_REST_RE = /(:6003|\/api\b|\/mcp\b)/

/** Нативный вызов сервера семейства `1c-db` (включая инстансы). */
const TOOLKIT_MCP_RE = /^mcp__(1c-db(?:-[a-z0-9_-]+?)?)__(.+)$/

/** Чтение файла как текста; отсутствующий файл — `null`. */
function readText(path: string): string | null {
  try {
    return readFileSync(path, 'utf8')
  } catch {
    return null
  }
}

/**
 * Первый найденный файл раскладки: канон `.dsh/1c`, промежуточная `.dsh`.
 * @param root - корень дерева.
 * @param relative - путь внутри каталога раскладки.
 * @returns содержимое, путь файла и подпись раскладки либо `null`.
 */
function readLayoutFile(root: string, relative: string): { text: string | null; path: string; label: string } | null {
  return findLayoutFile(root, relative, readText)
}

/** Источник контура: явный маркер, legacy-ключ, локальность базы, db-share. */
export type ContourSource = 'marker' | 'legacy' | 'locality' | 'share'

/** Решение правила контура: вид, источник и база, на которой он выведен. */
export interface ContourInfo {
  readonly kind: 'test' | 'prod'
  readonly source: ContourSource
  /** Эффективная строка подключения; `null` — база не объявлена. */
  readonly connection: string | null
  /** Корень дерева, чьё подключение в `connection`: свой или владельца share. */
  readonly root: string | null
  /** Носитель источника: файл маркера/legacy либо корень владельца db-share. */
  readonly detail: string | null
}

/** Файлы, где legacy-ключ `contour:` читается при отсутствии маркера. */
const LEGACY_CONTOUR_FILES: readonly string[] = [
  'v8project.local.yaml',
  'v8project.test.local.yaml',
  'v8project.yaml',
]

/**
 * Путь файловой базы из строки подключения; `null` — база не файловая.
 * @param connection - строка подключения.
 * @returns путь из `File=` либо `null`.
 */
function filePathOf(connection: string): string | null {
  const text = connection.trim()
  if (!text.toLowerCase().startsWith('file=')) return null
  const rest = text.slice('file='.length)
  let path: string
  if (rest.startsWith('"') || rest.startsWith("'")) {
    const quote = rest[0] as string
    const end = rest.indexOf(quote, 1)
    path = end < 0 ? rest.slice(1) : rest.slice(1, end)
  } else {
    path = rest.split(';', 1)[0] ?? ''
  }
  path = path.trim()
  if (path === '') return null
  if (path === '~') return homedir()
  if (path.startsWith('~/')) return join(homedir(), path.slice(2))
  // `~user` не раскрывается: чужой домашний каталог не база этого дерева.
  if (path.startsWith('~')) return null
  return path
}

/**
 * Путь для проверки локальности: realpath, а для ещё не созданной цели —
 * разрешённый предок (`resolvedPath`). Цикл символических ссылок (`ELOOP`)
 * не разрешается: `null` — локальность не доказана (fail-closed).
 * @param path - путь для разрешения.
 * @returns абсолютный путь либо `null` при цикле ссылок.
 */
function resolvedForLocality(path: string): string | null {
  const absolute = resolve(path)
  try {
    return realpathSync.native(absolute)
  } catch (error: unknown) {
    if ((error as NodeJS.ErrnoException).code === 'ELOOP') return null
    try {
      // Ссылка есть, но цель не разрешается (битая ссылка) — не локальная.
      lstatSync(absolute)
      return null
    } catch {
      // Цели ещё нет — разрешаем существующего предка, как python resolve.
      return resolvedPath(absolute)
    }
  }
}

/**
 * Файловая база внутри дерева: `File=` под корнем.
 *
 * Единственное правило локальности: относительный `File=` от корня или
 * абсолютный под корнем — своя база (`test`); `Srvr=` и файловая вне
 * дерева — не локальные (`prod`, fail-closed). Зеркало —
 * `connection_is_local_file` в `scripts/contour_paths.py`.
 * @param connection - строка подключения либо `null`.
 * @param root - корень дерева.
 * @returns истина для локальной файловой базы дерева.
 */
export function connectionIsLocalFile(connection: string | null, root: string): boolean {
  if (connection === null) return false
  const path = filePathOf(connection)
  if (path === null) return false
  const base = resolvedForLocality(root)
  if (base === null) return false
  const target = resolvedForLocality(isAbsolute(path) ? path : join(base, path))
  if (target === null) return false
  const rest = relative(base, target)
  // `..` внутри имени (`..data`) — не traversal; наружу отсекает сегмент `..`.
  return rest === '' || (!isAbsolute(rest) && !rest.split(sep).includes('..'))
}

/**
 * Контур без db-share: маркер, legacy-ключ, локальность — по приоритету.
 * @param root - корень дерева.
 * @returns вид контура, источник и эффективное подключение.
 */
function baseContour(root: string): ContourInfo {
  const connection = resolveInfobaseConnection(root)
  const marker = findLayoutFile(root, 'contour', readText)
  if (marker !== null) {
    // Маркер существует: нечитаемый, пустой или с неизвестным словом — prod
    // без fallback (fail-closed). Явный маркер сильнее legacy и локальности.
    const value = marker.text === null ? '' : marker.text.trim().toLowerCase()
    return {
      kind: value === 'test' ? 'test' : 'prod',
      source: 'marker',
      connection,
      root: resolvedPath(root),
      detail: marker.label,
    }
  }
  for (const name of LEGACY_CONTOUR_FILES) {
    const text = readText(join(root, name))
    if (text === null) continue
    const match = CONTOUR_KEY_RE.exec(text)
    if (match?.[1] === undefined) continue
    const value = match[1].toLowerCase()
    if (value.startsWith('test')) {
      return { kind: 'test', source: 'legacy', connection, root: resolvedPath(root), detail: name }
    }
    if (value.startsWith('prod')) {
      return { kind: 'prod', source: 'legacy', connection, root: resolvedPath(root), detail: name }
    }
  }
  return {
    kind: connectionIsLocalFile(connection, root) ? 'test' : 'prod',
    source: 'locality',
    connection,
    root: resolvedPath(root),
    detail: null,
  }
}

/**
 * Контур проекта: `test` либо `prod`, источник и база решения.
 *
 * Приоритет: файл-маркер `.dsh/1c/contour`; legacy-ключ `contour:` в
 * `v8project*.yaml` только без маркера; локальность базы. Объявленный
 * `db-share` делает контур строжайшим из своего и владельца: контур
 * владельца считается тем же правилом без его собственного share
 * (цепочек нет), битый share оставляет свой контур.
 * @param project - проект контура.
 * @returns вид контура, источник и эффективное подключение.
 */
export function contourOf(project: ContourProject | null): ContourInfo {
  if (project === null) {
    return { kind: 'prod', source: 'locality', connection: null, root: null, detail: null }
  }
  const own = baseContour(project.root)
  const share = readDbShare(join(project.root, layoutDirOf(), 'db-share'))
  if (share.kind !== 'owner' || share.root === resolvedPath(project.root)) return own
  const owner = baseContour(share.root)
  return {
    kind: own.kind === 'test' && owner.kind === 'test' ? 'test' : 'prod',
    source: 'share',
    connection: owner.connection,
    root: owner.root,
    detail: share.root,
  }
}

/**
 * Опасные инструменты с учётом override из `contour.json`.
 * @param project - проект контура.
 * @returns карта «сервер → опасные имена».
 */
export function dangerousTools(project: ContourProject | null): Map<string, Set<string>> {
  const tools = new Map<string, Set<string>>()
  for (const [server, names] of Object.entries(DEFAULT_DANGEROUS)) tools.set(server, new Set(names))
  const gate = project?.contour['mcp_gate']
  if (typeof gate !== 'object' || gate === null || Array.isArray(gate)) return tools
  const override = (gate as Record<string, unknown>)['dangerous']
  if (typeof override !== 'object' || override === null || Array.isArray(override)) return tools
  for (const [server, names] of Object.entries(override as Record<string, unknown>)) {
    if (!Array.isArray(names)) continue
    tools.set(server, new Set(names.map((name) => String(name))))
  }
  return tools
}

/**
 * Разрешённые короткие имена из allowlist эскалаций.
 * @param project - проект контура.
 * @returns разрешённые имена и признак «разрешено всё».
 */
export function escalations(project: ContourProject | null): {
  allowed: Set<string>
  allTools: boolean
  /** Фактически прочитанный файл разрешений; `null` — разрешений нет. */
  label: string | null
} {
  const allowed = new Set<string>()
  let allTools = false
  if (project === null) return { allowed, allTools, label: null }
  const found = readLayoutFile(project.root, 'mcp-write-allow.txt')
  // Нет файла или канон не читается — разрешений нет: отказ безопаснее.
  if (found?.text === null || found === null) return { allowed, allTools, label: null }
  for (const raw of found.text.split('\n')) {
    const line = raw.split('#', 1)[0]?.trim() ?? ''
    if (line === '') continue
    if (line === '*') allTools = true
    else allowed.add(line)
  }
  return { allowed, allTools, label: found.label }
}

/**
 * Опасный инструмент из нативного вызова MCP.
 * @param toolName - имя инструмента.
 * @param project - проект контура.
 * @returns сервер и короткое имя либо `null`.
 */
export function mutatingViaMcp(toolName: string, project: ContourProject | null): [string, string] | null {
  for (const [server, names] of dangerousTools(project)) {
    let hitServer = server
    let short: string
    if (server === '1c-db') {
      const match = TOOLKIT_MCP_RE.exec(toolName)
      if (match?.[1] === undefined || match[2] === undefined) continue
      hitServer = match[1]
      short = match[2]
    } else {
      short = mcpShortName(toolName, server)
    }
    if (short !== '' && names.has(short)) return [hitServer, short]
  }
  return null
}

/**
 * Опасный вызов REST-toolkit через bash.
 * @param command - командная строка.
 * @param project - проект контура.
 * @returns сервер и короткое имя либо `null`.
 */
export function mutatingViaBash(command: string, project: ContourProject | null): [string, string] | null {
  const tokens = dangerousTools(project).get('1c-db')
  if (tokens === undefined || tokens.size === 0) return null
  if (!TOOLKIT_REST_RE.test(command)) return null
  for (const short of tokens) {
    if (new RegExp(`\\b${short.replaceAll(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`).test(command)) {
      return ['1c-db', short]
    }
  }
  return null
}

/**
 * Строка `File=` из `base` вызова; относительный путь — от корня дерева.
 * @param root - корень дерева.
 * @param base - путь базы из аргументов.
 * @returns строка подключения файловой базы.
 */
function fileConnection(root: string, base: string): string {
  // Символические ссылки снимаются: ключ stand-замка совпадает с тем, что
  // положил стартер, даже если до базы шли через ссылку.
  return base.startsWith('/') ? `File=${resolvedPath(base)}` : `File=${resolvedPath(join(root, base))}`
}

/** Поля профиля testpilot, нужные гейту. */
interface ProfileRead {
  readonly base: string
  readonly server: boolean
  readonly desktop: string
  readonly found: boolean
  readonly unreadable: boolean
}

/**
 * Разбор одного профиля `profiles.yaml` (общий для base и desktop).
 *
 * Формат — `profiles:` → имя (отступ 2) → поля (отступ 4). Inline-комментарий
 * снимается только после пробела, `#` в значении остаётся; нечитаемый файл
 * и неизвестное имя различаются флагами — вызывающий решает fail-closed.
 * @param project - проект контура.
 * @param profile - имя профиля.
 * @returns поля профиля либо флаги отсутствия/нечитаемости.
 */
function readProfile(project: ContourProject, profile: string): ProfileRead {
  const found = readLayoutFile(project.root, 'testpilot/profiles.yaml')
  if (found === null || found.text === null) {
    return { base: '', server: false, desktop: '', found: false, unreadable: true }
  }
  let inProfiles = false
  let current = ''
  let matched = false
  let base = ''
  let server = false
  let desktop = ''
  for (const line of found.text.split('\n')) {
    const stripped = line.replace(/\s+#.*$/, '').trimEnd()
    if (stripped.trim() === '') continue
    const first = line.slice(0, 1)
    if (first !== ' ' && first !== '\t') {
      inProfiles = stripped === 'profiles:'
      current = ''
      continue
    }
    if (!inProfiles) continue
    const indent = line.length - line.trimStart().length
    if (indent === 2 && stripped.endsWith(':') && !stripped.slice(0, -1).includes(':')) {
      current = stripped.slice(0, -1).trim().replace(/^['"]|['"]$/g, '')
      if (current === profile) matched = true
      continue
    }
    if (indent !== 4 || current !== profile) continue
    const separator = stripped.indexOf(':')
    const key = (separator < 0 ? stripped : stripped.slice(0, separator)).trim()
    const value = (separator < 0 ? '' : stripped.slice(separator + 1)).trim()
      .replace(/^['"]|['"]$/g, '')
    if (key === 'base') base = value
    else if (key === 'server') server = ['true', 'yes', '1'].includes(value.toLowerCase())
    else if (key === 'desktop') desktop = value
  }
  return { base, server, desktop, found: matched, unreadable: false }
}

/**
 * Строка `File=` профиля из `profiles.yaml`.
 *
 * Серверный профиль (`server: true`) не разрешается: адрес сервера в профиле
 * не живёт, гард файловой базы его не видит.
 * @param project - проект контура.
 * @param profile - имя профиля.
 * @returns строка подключения либо `null`.
 */
export function profileConnection(project: ContourProject | null, profile: string): string | null {
  if (profile === '' || project === null) return null
  const read = readProfile(project, profile)
  if (!read.found || read.unreadable || read.base === '' || read.server) return null
  // Относительный `base` считается от каталога фактического файла профилей, а
  // не от жёсткой раскладки: иначе разъедется ключ замка.
  const found = readLayoutFile(project.root, 'testpilot/profiles.yaml')
  if (found === null) return null
  const absolute = read.base.startsWith('/') ? read.base : join(dirname(found.path), read.base)
  return `File=${resolvedPath(absolute)}`
}

/** Эффективный desktop: явный аргумент > профиль > `default`. */
function effectiveDesktop(
  call: GateCall,
  project: ContourProject,
): { desktop?: string; error?: string } {
  const args = call.args as Record<string, unknown>
  const explicit = typeof args['desktop'] === 'string' ? args['desktop'].trim() : ''
  if (explicit !== '') return { desktop: explicit }
  const profile = String(args['profile'] ?? '').trim()
  if (profile === '') return { desktop: 'default' }
  const read = readProfile(project, profile)
  if (read.unreadable) {
    return { error: `profiles.yaml не читается в ${project.root}: эффективный desktop неизвестен` }
  }
  if (!read.found) {
    return { error: `профиль «${profile}» не найден в testpilot/profiles.yaml` }
  }
  return { desktop: read.desktop || 'default' }
}

/** Причина отказа видимого тест-клиента. */
function visibleDesktopMessage(
  call: GateCall,
  desktop: string | undefined,
  error: string | undefined,
): string {
  const args = call.args as Record<string, unknown>
  const profile = String(args['profile'] ?? '').trim()
  if (error !== undefined) {
    return [
      'Тест-клиент запрещён на видимом экране (visible-desktop):',
      `  ${error}.`,
      '  Профиль e2e обязан нести desktop: isolated; нечитаемый профиль — отказ.',
    ].join('\n')
  }
  const where = profile !== ''
    ? `профиль «${profile}»`
    : 'вызов без профиля и явного desktop'
  return [
    'Тест-клиент запрещён на видимом экране (visible-desktop):',
    `  ${where} даёт desktop=${desktop ?? 'default'}, а нужен isolated.`,
    '  Добавь `desktop: isolated` в testpilot/profiles.yaml или передай',
    '  desktop: isolated явно; иначе клиент поднимется на экране владельца.',
  ].join('\n')
}

/**
 * Живой stand-замок на базу вызова `tc_session(action="launch_client")`.
 *
 * Явные `base`/`server` перекрывают профиль; относительный `base`
 * разрешается от корня дерева.
 * @param call - вызов инструмента.
 * @param project - проект контура.
 * @param state - замки.
 * @returns запись замка либо `null`.
 */
export function standLockHit(
  call: GateCall,
  project: ContourProject | null,
  state: GateState,
): ReturnType<GateState['standLockStatus']> {
  const connection = connectionOf(call, project)
  if (connection === null || project === null) return null
  return state.standLockStatus({ tree: project.root, connection })
}

/**
 * Строка подключения базы, на которую нацелен `launch_client`.
 *
 * Явные `base`/`server` перекрывают профиль; относительный `base`
 * разрешается от корня дерева, относительный `base` профиля — от каталога
 * фактического файла профилей.
 * @param call - вызов инструмента.
 * @param project - проект контура.
 * @returns строка подключения либо `null`, когда база не файловая.
 */
export function connectionOf(call: GateCall, project: ContourProject | null): string | null {
  if (project === null) return null
  const args = typeof call.args === 'object' && call.args !== null && !Array.isArray(call.args)
    ? call.args as Record<string, unknown>
    : {}
  if (args['action'] !== 'launch_client') return null
  const base = String(args['base'] ?? '').trim()
  if (base !== '') {
    return args['server'] === true || args['server'] === 'true' ? null : fileConnection(project.root, base)
  }
  return profileConnection(project, String(args['profile'] ?? ''))
}

/**
 * Строка базы для блокирующего сообщения: подключение и его класс.
 * @param info - решение правила контура.
 * @param root - корень дерева.
 * @returns текст без учётных данных.
 */
function baseText(info: ContourInfo, root: string): string {
  if (info.connection === null) return 'не объявлена'
  const connection = withoutCredentials(info.connection)
  const lower = connection.trim().toLowerCase()
  if (lower.startsWith('file=')) {
    return connectionIsLocalFile(connection, info.root ?? root)
      ? `${connection} — локальная файловая база дерева`
      : `${connection} — файловая база вне дерева`
  }
  if (lower.startsWith('srvr=')) return `${connection} — серверная база`
  return `${connection} — внешняя база`
}

/**
 * Блокирующее сообщение изменяющего вызова в прод-контуре.
 * @param server - сервер MCP.
 * @param short - короткое имя инструмента.
 * @param project - проект контура.
 * @param info - решение правила контура.
 * @returns текст причины.
 */
function blockMessage(
  server: string,
  short: string,
  project: ContourProject,
  info: ContourInfo,
): string {
  const layout = contourPaths().layoutDir
  const source = info.detail === null ? info.source : `${info.source} (${info.detail})`
  return [
    `Инструмент ${short} (сервер ${server}) меняет данные/состояние базы,`,
    `а контур проекта — ${info.kind} (mcp-unsafe-gate).`,
    '',
    `Проект: ${project.root}`,
    `База: ${baseText(info, project.root)}`,
    `Контур: ${info.kind}, источник: ${source}`,
    '',
    'Что делать:',
    `  • если это тестовая база — объяви контур файлом ${layout}/contour`,
    '    со словом test (локальная файловая база дерева без маркера уже',
    '    считается test; ключ `contour:` в v8project.local.yaml не писать:',
    '    v8-runner 0.15 его отвергает);',
    `  • разовое разрешение — строка «${short}» в ${layout}/mcp-write-allow.txt`,
    '    (каждое разрешение пишется в журнал аудита);',
    '  • на проде безопаснее читать: execute_query, get_metadata,',
    '    get_event_log, find_references_to_object, get_access_rights.',
  ].join('\n')
}

/**
 * Блокирующее сообщение гарда stand-замка.
 * @param holder - запись замка.
 * @returns текст причины.
 */
function standBlockMessage(holder: NonNullable<ReturnType<GateState['standLockStatus']>>): string {
  return [
    'launch_client (tc_session) не поднимает второй клиент: база занята',
    '  stand-замком (гард файловой базы, stand-lock).',
    `  Держатель: ${describeHolder(holder)}`,
    '  Живой стенд гасится start_1c_db.sh --stop в дереве держателя;',
    '  connect и stop_client клиент не поднимают — не блокируются.',
  ].join('\n')
}

/**
 * Решение до вызова инструмента.
 * @param call - вызов инструмента.
 * @param project - проект контура.
 * @param state - журнал и замки.
 * @returns разрешение либо отказ изменяющего вызова.
 */
export function evaluatePre(
  call: GateCall,
  project: ContourProject | null,
  state: GateState,
): PreDecision {
  if (typeof call.args !== 'object' || call.args === null || Array.isArray(call.args)) {
    return { kind: 'allow', code: 'none' }
  }
  if (project === null) return { kind: 'allow', code: 'none' }

  if (mcpShortName(call.tool, '1c-testpilot') === 'tc_session') {
    const action = (call.args as Record<string, unknown>)['action']
    if (action === 'launch_client') {
      const desktop = effectiveDesktop(call, project)
      if (desktop.error !== undefined || desktop.desktop !== 'isolated') {
        state.audit(
          'visible-desktop',
          `launch_client ${String((call.args as Record<string, unknown>)['profile'] ?? '')}`,
          `desktop=${desktop.desktop ?? 'unknown'}`,
        )
        return {
          kind: 'deny',
          code: 'visible-desktop',
          reason: visibleDesktopMessage(call, desktop.desktop, desktop.error),
        }
      }
      const holder = standLockHit(call, project, state)
      if (holder !== null) {
        const args = call.args as Record<string, unknown>
        const what = String(args['profile'] ?? args['base'] ?? '?')
        state.audit(
          STAND_RULE,
          `launch_client ${what} (${project.root})`,
          `база занята stand-замком, держатель pid ${String(holder.pid ?? '?')}`,
        )
        return { kind: 'deny', code: 'stand-lock', reason: standBlockMessage(holder) }
      }
    }
  }

  let hit: [string, string] | null = null
  if (call.tool === 'bash') {
    hit = mutatingViaBash(String((call.args as Record<string, unknown>)['command'] ?? ''), project)
  } else if (call.tool.startsWith('mcp__')) {
    hit = mutatingViaMcp(call.tool, project)
  }
  if (hit === null) return { kind: 'allow', code: 'none' }

  const [server, short] = hit
  const info = contourOf(project)
  if (info.kind === 'test') {
    state.audit(RULE, `${short} (${server}, ${project.root})`, 'тест-контур: изменяющий вызов разрешён', 'confirmed')
    return { kind: 'allow', code: 'none' }
  }
  const { allowed, allTools, label } = escalations(project)
  if (allTools || allowed.has(short)) {
    state.audit(
      RULE,
      `${short} (${server}, ${project.root})`,
      `эскалация из ${label ?? `${contourPaths().layoutDir}/mcp-write-allow.txt`}`,
      'confirmed',
    )
    return { kind: 'allow', code: 'none' }
  }
  state.audit(RULE, `${short} (${server}, ${project.root})`, `${info.kind}-контур: изменяющий вызов без эскалации`)
  return { kind: 'deny', code: 'mcp-unsafe', reason: blockMessage(server, short, project, info) }
}
