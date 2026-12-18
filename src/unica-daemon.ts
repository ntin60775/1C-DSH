/**
 * Демон Unica с UTF-8 локалью: контур страхует окружение общего демона.
 *
 * Плагин Unica отдаёт своему MCP-процессу окружение без `LANG`/`LC_ALL`;
 * демон Unica и `v8-runner`/`ibcmd` наследуют его, и с кириллическим
 * пользователем базы `ibcmd` не аутентифицируется, а `unica.run fetch`
 * отвечает `provider_unavailable`. Контур не правит пакет Unica: перед
 * вызовом `mcp__unica__*` (и на старте сессии) он находит MCP-процесс
 * Unica, берёт его бинарь, окружение и `core-identity`, проверяет демон
 * того же `--state-root`/`--core-identity` и держит его запущенным с
 * UTF-8 локалью.
 *
 * Только Linux (`/proc`); остальные платформы — no-op. Недоступные MCP,
 * рантайм, манифест или демон не роняют сессию: предупреждение в лог и
 * вызов идёт как обычно.
 * @module dsh-1c-contour/gates/unica-daemon
 */

import { execFile, spawn } from 'node:child_process'
import { accessSync, constants, readdirSync, readFileSync, statSync } from 'node:fs'

/** Локаль, когда у хоста нет UTF-8 `LANG`. */
export const FALLBACK_LOCALE = 'C.UTF-8'

/** Сколько не проверять заново подтверждённый UTF-8 демон. */
const READY_TTL_MS = 30_000

/** Предел чтения `core-identity`. */
const CORE_IDENTITY_TIMEOUT_MS = 5_000

/** Сколько ждать мягкой остановки демона после `SIGTERM`. */
const STOP_TIMEOUT_MS = 2_000

/** Сколько ждать смерти демона после `SIGKILL`. */
const KILL_TIMEOUT_MS = 500

/** Сколько ждать появления нового демона. */
const START_TIMEOUT_MS = 5_000

/** Шаг опроса `/proc`. */
const POLL_MS = 50

/** Признак UTF-8 локали в значении `LANG`/`LC_ALL`. */
const UTF8_RE = /utf-?8/i

/** Снимок процесса из `/proc`: окружение и командная строка. */
export interface ProcessSnapshot {
  readonly pid: number
  readonly ppid: number
  readonly argv: readonly string[]
  readonly env: Readonly<Record<string, string>>
}

/** Разобрать `/proc/<pid>/cmdline`: аргументы через NUL. */
export function parseCmdline(raw: string): string[] {
  const parts = raw.split('\0')
  while (parts.length > 0 && parts[parts.length - 1] === '') parts.pop()
  return parts
}

/** Разобрать `/proc/<pid>/environ`: пары `KEY=VALUE` через NUL. */
export function parseEnviron(raw: string): Record<string, string> {
  const env: Record<string, string> = {}
  for (const item of raw.split('\0')) {
    if (item === '') continue
    const separator = item.indexOf('=')
    if (separator <= 0) continue
    env[item.slice(0, separator)] = item.slice(separator + 1)
  }
  return env
}

/** Значение локали содержит UTF-8. */
export function isUtf8LocaleValue(value: string | undefined): boolean {
  return value !== undefined && UTF8_RE.test(value)
}

/**
 * Эффективная локаль окружения в UTF-8.
 *
 * POSIX: непустой `LC_ALL` перекрывает `LANG`; пустой или отсутствующий
 * `LC_ALL` оставляет решать `LANG`. Незнакомая локаль — не UTF-8.
 */
export function isUtf8Locale(env: Readonly<Record<string, string | undefined>>): boolean {
  const lcAll = env['LC_ALL']
  if (lcAll !== undefined && lcAll !== '') return isUtf8LocaleValue(lcAll)
  return isUtf8LocaleValue(env['LANG'])
}

/** UTF-8 `LANG` хоста либо запасная `C.UTF-8`. */
export function hostLocale(env: Readonly<Record<string, string | undefined>>): string {
  const lang = env['LANG']
  return isUtf8LocaleValue(lang) && lang !== undefined ? lang : FALLBACK_LOCALE
}

/**
 * Окружение демона: наследство MCP-процесса плюс UTF-8 локаль.
 *
 * `UNICA_*` и остальные переменные MCP-процесса не портятся; уже заданная
 * UTF-8 локаль (`LANG`/`LC_ALL`) не перетирается. Если эффективная локаль
 * не UTF-8, переопределяется та переменная, которая ею управляет: непустой
 * `LC_ALL`, иначе `LANG`.
 */
export function daemonEnv(
  mcpEnv: Readonly<Record<string, string>>,
  hostEnv: Readonly<Record<string, string | undefined>>,
): Record<string, string> {
  const env: Record<string, string> = { ...mcpEnv }
  if (isUtf8Locale(env)) return env
  const locale = hostLocale(hostEnv)
  const lcAll = env['LC_ALL']
  if (lcAll !== undefined && lcAll !== '') env['LC_ALL'] = locale
  else env['LANG'] = locale
  return env
}

/** Значение флага `--flag value` или `--flag=value`; `null` — флага нет. */
export function flagValue(argv: readonly string[], flag: string): string | null {
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index]
    if (arg === undefined) continue
    if (arg === flag) {
      const next = argv[index + 1]
      return next === undefined ? null : next
    }
    if (arg.startsWith(`${flag}=`)) return arg.slice(flag.length + 1)
  }
  return null
}

/** Процесс — демон Unica (`--daemon` в cmdline). */
export function isDaemonProcess(process: ProcessSnapshot): boolean {
  return process.argv.includes('--daemon')
}

/** Бинарь процесса — бинарь Unica (по имени файла в cmdline). */
export function isUnicaBinary(argv: readonly string[]): boolean {
  const first = argv[0]
  if (first === undefined) return false
  const base = first.slice(first.lastIndexOf('/') + 1)
  return base.toLowerCase().includes('unica')
}

/**
 * Живой MCP-процесс Unica: прямой ребёнок текущего хоста с бинарём Unica,
 * не демон и с `UNICA_RUNTIME_MANIFEST` в окружении. Из нескольких — самый
 * свежий по pid.
 */
export function findMcpProcess(
  processes: readonly ProcessSnapshot[],
  hostPid: number,
): ProcessSnapshot | null {
  const candidates = processes.filter((process) =>
    process.pid !== hostPid &&
    process.ppid === hostPid &&
    !isDaemonProcess(process) &&
    isUnicaBinary(process.argv) &&
    (process.env['UNICA_RUNTIME_MANIFEST'] ?? '') !== '',
  )
  if (candidates.length === 0) return null
  return candidates.reduce((latest, candidate) => candidate.pid > latest.pid ? candidate : latest)
}

/** Демоны Unica с указанными `--state-root` и `--core-identity`. */
export function findDaemons(
  processes: readonly ProcessSnapshot[],
  stateRoot: string,
  coreIdentity: string,
): ProcessSnapshot[] {
  return processes.filter((process) =>
    isDaemonProcess(process) &&
    isUnicaBinary(process.argv) &&
    flagValue(process.argv, '--state-root') === stateRoot &&
    flagValue(process.argv, '--core-identity') === coreIdentity,
  )
}

/** Решение по снимку процессов: трогать демон или нет. */
export type DaemonPlan =
  | { readonly kind: 'unavailable'; readonly reason: string }
  | { readonly kind: 'ok'; readonly daemonPids: readonly number[] }
  | {
    readonly kind: 'start' | 'restart'
    readonly stop: readonly number[]
    readonly binary: string
    readonly args: readonly string[]
    readonly env: Record<string, string>
    readonly stateRoot: string
    readonly coreIdentity: string
    readonly mcpPid: number
  }

/** Вход решения о демоне. */
export interface DaemonPlanInput {
  readonly processes: readonly ProcessSnapshot[]
  readonly mcp: ProcessSnapshot
  readonly hostEnv: Readonly<Record<string, string | undefined>>
  readonly coreIdentity: string
}

/**
 * Решить по снимку процессов, что делать с общим демоном Unica.
 *
 * Демон(ы) того же `state-root`/`core-identity` с UTF-8 локалью — не
 * трогать; без UTF-8 — перезапустить с теми же `state-root`,
 * `core-identity` и `idle-grace`; демона нет — запустить (idle-grace из
 * уже существующего демона того же state-root либо дефолт Unica).
 */
export function planDaemon(input: DaemonPlanInput): DaemonPlan {
  const { processes, mcp, hostEnv } = input
  const stateRoot = (mcp.env['UNICA_PROVIDER_STATE_DIR'] ?? '').trim()
  if (stateRoot === '') {
    return { kind: 'unavailable', reason: 'в окружении MCP-процесса Unica нет UNICA_PROVIDER_STATE_DIR' }
  }
  const coreIdentity = input.coreIdentity.trim()
  if (coreIdentity === '') return { kind: 'unavailable', reason: 'core-identity Unica пуст' }
  const binary = mcp.argv[0] ?? ''
  if (binary === '') return { kind: 'unavailable', reason: 'в cmdline MCP-процесса Unica нет бинаря' }

  const daemons = findDaemons(processes, stateRoot, coreIdentity)
  if (daemons.length > 0 && daemons.every((daemon) => isUtf8Locale(daemon.env))) {
    return { kind: 'ok', daemonPids: daemons.map((daemon) => daemon.pid) }
  }

  const idleSource = daemons.length > 0
    ? daemons
    : processes.filter((process) =>
      isDaemonProcess(process) &&
      isUnicaBinary(process.argv) &&
      flagValue(process.argv, '--state-root') === stateRoot,
    )
  const idleGrace = idleSource
    .map((process) => flagValue(process.argv, '--idle-grace-ms'))
    .find((value) => value !== null && value !== '') ?? null

  const args = ['--daemon', '--state-root', stateRoot, '--core-identity', coreIdentity]
  if (idleGrace !== null) args.push('--idle-grace-ms', idleGrace)

  return {
    kind: daemons.length > 0 ? 'restart' : 'start',
    stop: daemons.map((daemon) => daemon.pid),
    binary,
    args,
    env: daemonEnv(mcp.env, hostEnv),
    stateRoot,
    coreIdentity,
    mcpPid: mcp.pid,
  }
}

/** Пробы окружения и процессов — шов для юнит-тестов. */
export interface DaemonProbe {
  readonly platform: NodeJS.Platform
  readonly hostPid: number
  readonly hostEnv: NodeJS.ProcessEnv
  readProcesses(): readonly ProcessSnapshot[]
  runtimeAvailable(binary: string, manifest: string): boolean
  readCoreIdentity(binary: string, env: Readonly<Record<string, string>>): Promise<string | null>
  spawn(binary: string, args: readonly string[], env: Readonly<Record<string, string>>): number | null
  kill(pid: number, signal: NodeJS.Signals): void
  alive(pid: number): boolean
  sleep(ms: number): Promise<void>
  now(): number
}

/** Итог проверки демона. */
export interface EnsureResult {
  readonly action: 'ok' | 'started' | 'restarted' | 'skipped' | 'unavailable' | 'unsupported'
  readonly reason?: string
}

/** Настройки сторожа демона. */
export interface KeeperOptions {
  /** Канал предупреждений; по умолчанию молчит. */
  readonly warn?: (message: string) => void
  /** Подмена проб для тестов. */
  readonly probes?: Partial<DaemonProbe>
  /** Срок жизни подтверждённой UTF-8 локали; по умолчанию {@link READY_TTL_MS}. */
  readonly readyTtlMs?: number
}

/** Сторож общего демона Unica. */
export interface UnicaDaemonKeeper {
  ensure(): Promise<EnsureResult>
  invalidate(): void
}

/** Командная строка и окружение процесса по pid; `null` — не читается. */
function readProcess(pid: number): ProcessSnapshot | null {
  let argv: string[]
  try {
    argv = parseCmdline(readFileSync(`/proc/${pid}/cmdline`, 'utf8'))
  } catch {
    return null
  }
  if (argv.length === 0) return null
  const ppid = readPpid(pid)
  if (ppid === null) return null
  let env: Record<string, string>
  try {
    env = parseEnviron(readFileSync(`/proc/${pid}/environ`, 'utf8'))
  } catch {
    return null
  }
  return { pid, ppid, argv, env }
}

/** Родительский pid из `/proc/<pid>/stat`. */
function readPpid(pid: number): number | null {
  try {
    const stat = readFileSync(`/proc/${pid}/stat`, 'utf8')
    const fields = stat.slice(stat.lastIndexOf(')') + 1).trim().split(/\s+/)
    const ppid = Number(fields[1])
    return Number.isInteger(ppid) && ppid >= 0 ? ppid : null
  } catch {
    return null
  }
}

/** Живые процессы `/proc`, чей cmdline напоминает Unica. */
function defaultReadProcesses(): readonly ProcessSnapshot[] {
  let entries: string[]
  try {
    entries = readdirSync('/proc')
  } catch {
    return []
  }
  const processes: ProcessSnapshot[] = []
  for (const entry of entries) {
    if (!/^\d+$/.test(entry)) continue
    const pid = Number(entry)
    let argv: string[]
    try {
      argv = parseCmdline(readFileSync(`/proc/${pid}/cmdline`, 'utf8'))
    } catch {
      continue
    }
    if (argv.length === 0) continue
    if (!argv.some((arg) => arg.toLowerCase().includes('unica')) && !argv.includes('--daemon')) continue
    const process = readProcess(pid)
    if (process !== null) processes.push(process)
  }
  return processes
}

/** Бинарь исполняется, манифест — файл. */
function defaultRuntimeAvailable(binary: string, manifest: string): boolean {
  try {
    accessSync(binary, constants.X_OK)
    return statSync(manifest).isFile()
  } catch {
    return false
  }
}

/** `unica --print-core-identity` с окружением MCP-процесса. */
function defaultReadCoreIdentity(
  binary: string,
  env: Readonly<Record<string, string>>,
): Promise<string | null> {
  return new Promise((resolve) => {
    try {
      execFile(
        binary,
        ['--print-core-identity'],
        {
          env: { ...env },
          encoding: 'utf8',
          timeout: CORE_IDENTITY_TIMEOUT_MS,
          maxBuffer: 64 * 1024,
          windowsHide: true,
        },
        (error, stdout) => {
          if (error !== null) {
            resolve(null)
            return
          }
          const id = stdout.trim()
          resolve(id === '' ? null : id)
        },
      )
    } catch {
      resolve(null)
    }
  })
}

/** Detached-запуск демона с заданным окружением. */
function defaultSpawn(
  binary: string,
  args: readonly string[],
  env: Readonly<Record<string, string>>,
): number | null {
  try {
    const child = spawn(binary, [...args], {
      env: { ...env },
      detached: true,
      stdio: 'ignore',
    })
    child.on('error', () => undefined)
    child.unref()
    return child.pid ?? null
  } catch {
    return null
  }
}

/** Сигнал процессу; исчезнувший или чужой — не ошибка сторожа. */
function defaultKill(pid: number, signal: NodeJS.Signals): void {
  try {
    process.kill(pid, signal)
  } catch {
    // Уже нет (ESRCH) или нет прав (EPERM) — живость решит следующая проба.
  }
}

/** Процесс жив по `/proc/<pid>/stat`; зомби и ENOENT — мёртв. */
function defaultAlive(pid: number): boolean {
  if (!Number.isInteger(pid) || pid <= 0) return false
  try {
    const stat = readFileSync(`/proc/${pid}/stat`, 'utf8')
    const state = stat.slice(stat.lastIndexOf(')') + 1).trim().split(/\s+/)[0] ?? ''
    return state !== '' && state !== 'Z'
  } catch (error: unknown) {
    return (error as NodeJS.ErrnoException).code !== 'ENOENT'
  }
}

/** Пауза опроса. */
function defaultSleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

/** Пробы по умолчанию: реальные `/proc` и процессы этой машины. */
const DEFAULT_PROBE: DaemonProbe = {
  platform: process.platform,
  hostPid: process.pid,
  hostEnv: process.env,
  readProcesses: defaultReadProcesses,
  runtimeAvailable: defaultRuntimeAvailable,
  readCoreIdentity: defaultReadCoreIdentity,
  spawn: defaultSpawn,
  kill: defaultKill,
  alive: defaultAlive,
  sleep: defaultSleep,
  now: () => Date.now(),
}

/** Дождаться смерти списка pid; `false` — остался жив к сроку. */
async function waitStopped(
  pids: readonly number[],
  timeoutMs: number,
  probe: DaemonProbe,
): Promise<boolean> {
  const deadline = probe.now() + timeoutMs
  for (;;) {
    if (pids.every((pid) => !probe.alive(pid))) return true
    if (probe.now() >= deadline) return false
    await probe.sleep(POLL_MS)
  }
}

/** Остановить демоны: `SIGTERM`, затем `SIGKILL` для упрямых. */
async function stopDaemons(pids: readonly number[], probe: DaemonProbe): Promise<boolean> {
  for (const pid of pids) probe.kill(pid, 'SIGTERM')
  if (await waitStopped(pids, STOP_TIMEOUT_MS, probe)) return true
  for (const pid of pids.filter((candidate) => probe.alive(candidate))) probe.kill(pid, 'SIGKILL')
  return waitStopped(pids, KILL_TIMEOUT_MS, probe)
}

/** Дождаться появления демона с UTF-8 локалью; живой pid к сроку — успех. */
async function waitForDaemon(
  stateRoot: string,
  coreIdentity: string,
  pid: number,
  probe: DaemonProbe,
): Promise<boolean> {
  const deadline = probe.now() + START_TIMEOUT_MS
  for (;;) {
    const ready = probe.readProcesses().some((process) =>
      isDaemonProcess(process) &&
      isUnicaBinary(process.argv) &&
      flagValue(process.argv, '--state-root') === stateRoot &&
      flagValue(process.argv, '--core-identity') === coreIdentity &&
      isUtf8Locale(process.env),
    )
    if (ready) return true
    if (!probe.alive(pid)) return false
    if (probe.now() >= deadline) return true
    await probe.sleep(POLL_MS)
  }
}

/**
 * Создать сторожа демона Unica.
 *
 * `ensure()` безопасен для повторных и параллельных вызовов: подтверждённая
 * UTF-8 локаль держится {@link READY_TTL_MS}, одновременные проверки
 * сходятся в одну. Любая недоступность — предупреждение и `unavailable`,
 * без исключения.
 */
export function createUnicaDaemonKeeper(options: KeeperOptions = {}): UnicaDaemonKeeper {
  const warn = options.warn ?? (() => undefined)
  const probe: DaemonProbe = { ...DEFAULT_PROBE, ...options.probes }
  const readyTtl = options.readyTtlMs ?? READY_TTL_MS
  let readyUntil = 0
  let inFlight: Promise<EnsureResult> | null = null

  const unavailable = (reason: string): EnsureResult => {
    warn(`dsh-1c-contour: демон Unica с UTF-8 локалью не обеспечен: ${reason}; вызов продолжается как обычно`)
    return { action: 'unavailable', reason }
  }

  async function runEnsure(): Promise<EnsureResult> {
    if (probe.platform !== 'linux') return { action: 'unsupported' }
    const processes = probe.readProcesses()
    const mcp = findMcpProcess(processes, probe.hostPid)
    if (mcp === null) {
      return unavailable('не найден MCP-процесс Unica (прямой ребёнок хоста с UNICA_RUNTIME_MANIFEST)')
    }
    const manifest = (mcp.env['UNICA_RUNTIME_MANIFEST'] ?? '').trim()
    const stateRoot = (mcp.env['UNICA_PROVIDER_STATE_DIR'] ?? '').trim()
    const binary = mcp.argv[0] ?? ''
    if (manifest === '' || stateRoot === '' || binary === '') {
      return unavailable('в окружении или cmdline MCP-процесса Unica нет манифеста, состояния или бинаря')
    }
    if (!probe.runtimeAvailable(binary, manifest)) {
      return unavailable('рантайм или манифест Unica недоступны')
    }
    const coreIdentity = await probe.readCoreIdentity(binary, mcp.env)
    if (coreIdentity === null || coreIdentity.trim() === '') {
      return unavailable('core-identity Unica не получен')
    }
    const plan = planDaemon({ processes, mcp, hostEnv: probe.hostEnv, coreIdentity })
    if (plan.kind === 'unavailable') return unavailable(plan.reason)
    if (plan.kind === 'ok') {
      readyUntil = probe.now() + readyTtl
      return { action: 'ok' }
    }
    if (plan.stop.length > 0 && !(await stopDaemons(plan.stop, probe))) {
      return unavailable('демон Unica не остановился после сигналов')
    }
    const pid = probe.spawn(plan.binary, plan.args, plan.env)
    if (pid === null) return unavailable('не удалось запустить демон Unica')
    if (!(await waitForDaemon(plan.stateRoot, plan.coreIdentity, pid, probe))) {
      return unavailable('демон Unica не поднялся после запуска')
    }
    readyUntil = probe.now() + readyTtl
    return { action: plan.kind === 'restart' ? 'restarted' : 'started' }
  }

  async function run(): Promise<EnsureResult> {
    try {
      return await runEnsure()
    } catch (error: unknown) {
      return unavailable(`ошибка проверки: ${String(error)}`)
    }
  }

  return {
    ensure(): Promise<EnsureResult> {
      if (probe.now() < readyUntil) return Promise.resolve({ action: 'skipped' })
      if (inFlight !== null) return inFlight
      const task = run()
      inFlight = task
      void task.then(
        () => {
          if (inFlight === task) inFlight = null
        },
        () => {
          if (inFlight === task) inFlight = null
        },
      )
      return task
    },
    invalidate(): void {
      readyUntil = 0
    },
  }
}

/** Инструмент принадлежит Unica: `mcp__unica__*`. */
export function isUnicaTool(tool: string): boolean {
  return tool.startsWith('mcp__unica__')
}
