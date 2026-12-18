/**
 * Демон Unica с UTF-8 локалью (юнит unica-018-dsh-030, T6).
 *
 * spec: docs/plans/unica-018-dsh-030.md, Г10 и решение 9 — плагин Unica
 * отдаёт MCP-процессу окружение без LANG/LC_ALL, демон и ibcmd наследуют
 * его; контур сам держит демон с UTF-8 локалью, не правя пакет Unica.
 * Ожидаемые значения — из спеки и тикета
 * (tickets/unica-018-dsh-030/06-unica-daemon-locale.md), не из кода.
 *
 * Пробы процессов и окружения подменены: тесты не трогают живые процессы.
 * @module tests/unit/unica-daemon.spec
 */

import { describe, expect, it } from 'vitest'

import type { DaemonProbe, ProcessSnapshot } from '../../src/unica-daemon.js'
import {
  createUnicaDaemonKeeper,
  daemonEnv,
  FALLBACK_LOCALE,
  findMcpProcess,
  hostLocale,
  isUnicaTool,
  isUtf8Locale,
  parseCmdline,
  parseEnviron,
  planDaemon,
} from '../../src/unica-daemon.js'

/** Бинарь Unica из cmdline MCP-процесса. */
const BINARY = '/opt/unica/bin/unica'

/** Корень состояния провайдеров Unica из окружения MCP-процесса. */
const STATE_ROOT = '/home/user/.dsh/unica/provider-state'

/** Подтверждённый `core-identity` демона. */
const CORE_IDENTITY = 'a'.repeat(64)

/** pid процесса хоста DSH в снимках. */
const HOST_PID = 100

/** Окружение MCP-процесса Unica: без LANG/LC_ALL, как отдаёт плагин. */
const UNICA_ENV = {
  UNICA_RUNTIME_MANIFEST: '/home/user/.dsh/profiles/web/node_modules/@ingvarconsulting/unica/runtime-manifest.json',
  UNICA_PROVIDER_STATE_DIR: STATE_ROOT,
  UNICA_ARTIFACT_CACHE: '/home/user/.dsh/unica/runtimes',
  UNICA_RUNTIME_CACHE_DIR: '/home/user/.dsh/unica/runtimes',
} as const

/** Снимок процесса. */
function processOf(
  pid: number,
  ppid: number,
  argv: readonly string[],
  env: Readonly<Record<string, string>> = {},
): ProcessSnapshot {
  return { pid, ppid, argv, env }
}

/** Командная строка живого демона Unica. */
function daemonArgv(identity = CORE_IDENTITY, stateRoot = STATE_ROOT, idleGrace = '900000'): string[] {
  return [
    BINARY,
    '--daemon',
    '--state-root',
    stateRoot,
    '--core-identity',
    identity,
    '--idle-grace-ms',
    idleGrace,
  ]
}

/** MCP-процесс Unica: прямой ребёнок хоста. */
const MCP = processOf(200, HOST_PID, [BINARY], UNICA_ENV)

/** Демон того же state-root/core-identity с UTF-8 локалью. */
const UTF8_DAEMON = processOf(300, 1, daemonArgv(), { ...UNICA_ENV, LANG: 'ru_RU.UTF-8' })

/** Демон того же state-root/core-identity без локали. */
const LOCALE_LESS_DAEMON = processOf(300, 1, daemonArgv(), UNICA_ENV)

/** Решение о демоне по снимку. */
function planWith(
  processes: readonly ProcessSnapshot[],
  hostEnv: Readonly<Record<string, string>> = { LANG: 'ru_RU.UTF-8' },
): ReturnType<typeof planDaemon> {
  return planDaemon({ processes, mcp: MCP, hostEnv, coreIdentity: CORE_IDENTITY })
}

describe('снимок процессов /proc', () => {
  it('cmdline и environ режутся по NUL', () => {
    expect(parseCmdline('unica\0--daemon\0')).toEqual(['unica', '--daemon'])
    expect(parseCmdline('')).toEqual([])
    expect(parseEnviron('A=1\0B=x=y\0\0')).toEqual({ A: '1', B: 'x=y' })
  })
})

describe('выбор UTF-8 локали', () => {
  it('эффективная локаль: непустой LC_ALL перекрывает LANG', () => {
    expect(isUtf8Locale({ LANG: 'ru_RU.UTF-8' })).toBe(true)
    expect(isUtf8Locale({ LANG: 'ru_RU.utf8' })).toBe(true)
    expect(isUtf8Locale({ LC_ALL: 'C.UTF-8' })).toBe(true)
    expect(isUtf8Locale({ LANG: 'C' })).toBe(false)
    expect(isUtf8Locale({})).toBe(false)
    expect(isUtf8Locale({ LANG: 'ru_RU.UTF-8', LC_ALL: 'C' })).toBe(false)
    expect(isUtf8Locale({ LANG: 'C', LC_ALL: 'ru_RU.UTF-8' })).toBe(true)
  })

  it('LANG хоста при UTF-8, иначе C.UTF-8', () => {
    expect(hostLocale({ LANG: 'ru_RU.UTF-8' })).toBe('ru_RU.UTF-8')
    expect(hostLocale({ LANG: 'en_US.utf8' })).toBe('en_US.utf8')
    expect(hostLocale({ LANG: 'C' })).toBe(FALLBACK_LOCALE)
    expect(hostLocale({})).toBe('C.UTF-8')
  })
})

describe('окружение демона', () => {
  it('сохраняет UNICA_* и остальное, добавляет UTF-8 LANG хоста', () => {
    const env = daemonEnv({ ...UNICA_ENV, PATH: '/usr/bin' }, { LANG: 'ru_RU.UTF-8' })
    expect(env).toMatchObject({ ...UNICA_ENV, PATH: '/usr/bin', LANG: 'ru_RU.UTF-8' })
    expect(env['LC_ALL']).toBeUndefined()
  })

  it('без UTF-8 LANG хоста ставит C.UTF-8', () => {
    expect(daemonEnv({ ...UNICA_ENV }, { LANG: 'C' })['LANG']).toBe('C.UTF-8')
    expect(daemonEnv({ ...UNICA_ENV }, {})['LANG']).toBe('C.UTF-8')
  })

  it('не перетирает уже заданную UTF-8 локаль', () => {
    expect(daemonEnv({ ...UNICA_ENV, LANG: 'de_DE.UTF-8' }, { LANG: 'ru_RU.UTF-8' })['LANG'])
      .toBe('de_DE.UTF-8')
    const withLcAll = daemonEnv({ ...UNICA_ENV, LC_ALL: 'en_US.UTF-8' }, { LANG: 'ru_RU.UTF-8' })
    expect(withLcAll['LC_ALL']).toBe('en_US.UTF-8')
    expect(withLcAll['LANG']).toBeUndefined()
  })

  it('не-UTF-8 локаль заменяет на UTF-8', () => {
    expect(daemonEnv({ ...UNICA_ENV, LANG: 'C' }, { LANG: 'ru_RU.UTF-8' })['LANG'])
      .toBe('ru_RU.UTF-8')
    expect(daemonEnv({ ...UNICA_ENV, LANG: 'ru_RU.UTF-8', LC_ALL: 'C' }, { LANG: 'ru_RU.UTF-8' })['LC_ALL'])
      .toBe('ru_RU.UTF-8')
  })
})

describe('поиск MCP-процесса Unica', () => {
  it('прямой ребёнок хоста с бинарём Unica и UNICA_RUNTIME_MANIFEST', () => {
    const processes = [
      processOf(HOST_PID, 1, ['node', 'host.js']),
      MCP,
      processOf(201, HOST_PID, [BINARY], {}),
      processOf(202, HOST_PID, [BINARY, '--daemon'], UNICA_ENV),
      processOf(203, 1, [BINARY], UNICA_ENV),
    ]
    expect(findMcpProcess(processes, HOST_PID)?.pid).toBe(MCP.pid)
  })

  it('нет подходящего ребёнка — null', () => {
    expect(findMcpProcess([processOf(201, HOST_PID, [BINARY], {})], HOST_PID)).toBeNull()
    expect(findMcpProcess([processOf(203, 1, [BINARY], UNICA_ENV)], HOST_PID)).toBeNull()
  })

  it('из нескольких берётся самый свежий по pid', () => {
    const processes = [processOf(200, HOST_PID, [BINARY], UNICA_ENV), processOf(250, HOST_PID, [BINARY], UNICA_ENV)]
    expect(findMcpProcess(processes, HOST_PID)?.pid).toBe(250)
  })
})

describe('решение о демоне по снимку процессов', () => {
  it('демон с UTF-8 локалью — не трогать', () => {
    expect(planWith([MCP, UTF8_DAEMON])).toEqual({ kind: 'ok', daemonPids: [300] })
  })

  it('демон без локали — перезапуск с теми же аргументами и UTF-8 окружением', () => {
    const decision = planWith([MCP, LOCALE_LESS_DAEMON])
    expect(decision).toMatchObject({
      kind: 'restart',
      stop: [300],
      binary: BINARY,
      args: [
        '--daemon',
        '--state-root',
        STATE_ROOT,
        '--core-identity',
        CORE_IDENTITY,
        '--idle-grace-ms',
        '900000',
      ],
      stateRoot: STATE_ROOT,
      coreIdentity: CORE_IDENTITY,
      mcpPid: MCP.pid,
    })
    if (decision.kind !== 'restart') throw new Error('ожидался restart')
    expect(decision.env).toMatchObject({ ...UNICA_ENV, LANG: 'ru_RU.UTF-8' })
  })

  it('хоста без UTF-8 LANG — демону C.UTF-8', () => {
    const decision = planWith([MCP, LOCALE_LESS_DAEMON], { LANG: 'C' })
    if (decision.kind !== 'restart') throw new Error('ожидался restart')
    expect(decision.env['LANG']).toBe('C.UTF-8')
    expect(decision.env).toMatchObject(UNICA_ENV)
  })

  it('демона нет — запуск с state-root и core-identity', () => {
    const decision = planWith([MCP])
    expect(decision).toMatchObject({
      kind: 'start',
      stop: [],
      binary: BINARY,
      args: ['--daemon', '--state-root', STATE_ROOT, '--core-identity', CORE_IDENTITY],
      mcpPid: MCP.pid,
    })
    if (decision.kind !== 'start') throw new Error('ожидался start')
    expect(decision.env).toMatchObject({ ...UNICA_ENV, LANG: 'ru_RU.UTF-8' })
  })

  it('демоны другого state-root или core-identity не трогаются', () => {
    const otherState = processOf(301, 1, daemonArgv(CORE_IDENTITY, '/other/state'), {
      ...UNICA_ENV,
      LANG: 'ru_RU.UTF-8',
    })
    const otherIdentity = processOf(302, 1, daemonArgv('b'.repeat(64)), {
      ...UNICA_ENV,
      LANG: 'ru_RU.UTF-8',
    })
    const decision = planWith([MCP, otherState, otherIdentity])
    expect(decision).toMatchObject({ kind: 'start', stop: [] })
  })

  it('idle-grace для нового демона берётся из демона того же state-root', () => {
    const old = processOf(301, 1, daemonArgv('b'.repeat(64)), { ...UNICA_ENV, LANG: 'ru_RU.UTF-8' })
    const decision = planWith([MCP, old])
    expect(decision).toMatchObject({
      kind: 'start',
      stop: [],
      args: ['--daemon', '--state-root', STATE_ROOT, '--core-identity', CORE_IDENTITY, '--idle-grace-ms', '900000'],
    })
  })

  it('при смеси UTF-8 и не-UTF-8 демонов перезапускаются оба того же identity', () => {
    const nonUtf8 = processOf(301, 1, daemonArgv(), UNICA_ENV)
    const decision = planWith([MCP, UTF8_DAEMON, nonUtf8])
    expect(decision).toMatchObject({ kind: 'restart', stop: [300, 301] })
  })

  it('MCP без state-root — unavailable', () => {
    const mcpWithoutState = processOf(200, HOST_PID, [BINARY], {
      UNICA_RUNTIME_MANIFEST: UNICA_ENV.UNICA_RUNTIME_MANIFEST,
    })
    expect(planDaemon({
      processes: [mcpWithoutState],
      mcp: mcpWithoutState,
      hostEnv: {},
      coreIdentity: CORE_IDENTITY,
    })).toMatchObject({ kind: 'unavailable' })
  })
})

describe('инструменты Unica', () => {
  it('распознаются по префиксу MCP-имени', () => {
    expect(isUnicaTool('mcp__unica__unica_run_0123456789ab')).toBe(true)
    expect(isUnicaTool('mcp__unica__view')).toBe(true)
    expect(isUnicaTool('mcp__1c-db__execute_query')).toBe(false)
    expect(isUnicaTool('bash')).toBe(false)
  })
})

/** Подменное окружение пробы: процессы, сигналы, запуск, время. */
interface FakeWorld {
  processes: ProcessSnapshot[]
  live: Set<number>
  signals: { pid: number; signal: NodeJS.Signals }[]
  spawned: { binary: string; args: string[]; env: Record<string, string>; pid: number }[]
  coreCalls: { binary: string; env: Readonly<Record<string, string>> }[]
  reads: number
  time: number
  hostEnv: Readonly<Record<string, string>>
  runtime: boolean
  coreIdentity: string | null
  nextPid: number
  ignoreTerm: boolean
  ignoreKill: boolean
}

/** Опции подменного окружения. */
interface FakeOptions {
  readonly runtime?: boolean
  readonly coreIdentity?: string | null
  readonly hostEnv?: Readonly<Record<string, string>>
  readonly ignoreTerm?: boolean
  readonly ignoreKill?: boolean
}

/** Собрать подменные пробы без реальных процессов. */
function createFakeWorld(
  processes: readonly ProcessSnapshot[],
  options: FakeOptions = {},
): { world: FakeWorld; probes: Partial<DaemonProbe> } {
  const world: FakeWorld = {
    processes: [...processes],
    live: new Set(processes.map((process) => process.pid)),
    signals: [],
    spawned: [],
    coreCalls: [],
    reads: 0,
    time: 1_000,
    hostEnv: options.hostEnv ?? { LANG: 'ru_RU.UTF-8' },
    runtime: options.runtime ?? true,
    coreIdentity: options.coreIdentity === undefined ? CORE_IDENTITY : options.coreIdentity,
    nextPid: 500,
    ignoreTerm: options.ignoreTerm ?? false,
    ignoreKill: options.ignoreKill ?? false,
  }
  const probes: Partial<DaemonProbe> = {
    platform: 'linux',
    hostPid: HOST_PID,
    hostEnv: { ...world.hostEnv },
    readProcesses: () => {
      world.reads += 1
      return [...world.processes]
    },
    runtimeAvailable: () => world.runtime,
    readCoreIdentity: async (binary, env) => {
      world.coreCalls.push({ binary, env })
      return world.coreIdentity
    },
    spawn: (binary, args, env) => {
      const pid = world.nextPid
      world.nextPid += 1
      const record = { binary, args: [...args], env: { ...env }, pid }
      world.spawned.push(record)
      world.live.add(pid)
      world.processes.push(processOf(pid, 1, [binary, ...record.args], record.env))
      return pid
    },
    kill: (pid, signal) => {
      world.signals.push({ pid, signal })
      if (signal === 'SIGTERM' && world.ignoreTerm) return
      if (signal === 'SIGKILL' && world.ignoreKill) return
      world.live.delete(pid)
      world.processes = world.processes.filter((process) => process.pid !== pid)
    },
    alive: (pid) => world.live.has(pid),
    sleep: async (ms) => {
      world.time += ms
    },
    now: () => world.time,
  }
  return { world, probes }
}

describe('сторож демона Unica', () => {
  it('без MCP-процесса — предупреждение и вызов не падает', async () => {
    const warnings: string[] = []
    const { world, probes } = createFakeWorld([processOf(HOST_PID, 1, ['node', 'host.js'])])
    const keeper = createUnicaDaemonKeeper({ warn: (message) => warnings.push(message), probes })
    const result = await keeper.ensure()
    expect(result.action).toBe('unavailable')
    expect(warnings).toHaveLength(1)
    expect(warnings[0]).toContain('не найден MCP-процесс Unica')
    expect(world.spawned).toHaveLength(0)
    expect(world.signals).toHaveLength(0)
  })

  it('не Linux — no-op без предупреждения', async () => {
    const warnings: string[] = []
    const { world, probes } = createFakeWorld([MCP, UTF8_DAEMON])
    const keeper = createUnicaDaemonKeeper({
      warn: (message) => warnings.push(message),
      probes: { ...probes, platform: 'darwin' },
    })
    expect(await keeper.ensure()).toEqual({ action: 'unsupported' })
    expect(world.reads).toBe(0)
    expect(warnings).toHaveLength(0)
  })

  it('нет рантайма или манифеста — предупреждение, без запуска', async () => {
    const warnings: string[] = []
    const { world, probes } = createFakeWorld([MCP, LOCALE_LESS_DAEMON], { runtime: false })
    const keeper = createUnicaDaemonKeeper({ warn: (message) => warnings.push(message), probes })
    expect((await keeper.ensure()).action).toBe('unavailable')
    expect(warnings[0]).toContain('рантайм или манифест Unica')
    expect(world.spawned).toHaveLength(0)
    expect(world.signals).toHaveLength(0)
  })

  it('core-identity не получен — предупреждение, без сигналов', async () => {
    const warnings: string[] = []
    const { world, probes } = createFakeWorld([MCP, LOCALE_LESS_DAEMON], { coreIdentity: null })
    const keeper = createUnicaDaemonKeeper({ warn: (message) => warnings.push(message), probes })
    expect((await keeper.ensure()).action).toBe('unavailable')
    expect(warnings[0]).toContain('core-identity Unica не получен')
    expect(world.signals).toHaveLength(0)
  })

  it('демон с UTF-8 локалью не трогается, повторные вызовы кэшируются', async () => {
    const { world, probes } = createFakeWorld([MCP, UTF8_DAEMON])
    const keeper = createUnicaDaemonKeeper({ probes })
    const results = await Promise.all([keeper.ensure(), keeper.ensure()])
    expect(results.map((result) => result.action)).toEqual(['ok', 'ok'])
    expect(world.reads).toBe(1)
    expect(world.coreCalls).toHaveLength(1)
    expect(world.spawned).toHaveLength(0)
    expect(world.signals).toHaveLength(0)
    expect((await keeper.ensure()).action).toBe('skipped')
    expect(world.reads).toBe(1)
  })

  it('перезапускает демон без локали с окружением MCP и LANG хоста', async () => {
    const { world, probes } = createFakeWorld([MCP, LOCALE_LESS_DAEMON])
    const keeper = createUnicaDaemonKeeper({ probes })
    expect((await keeper.ensure()).action).toBe('restarted')
    expect(world.signals).toEqual([{ pid: 300, signal: 'SIGTERM' }])
    expect(world.coreCalls[0]?.binary).toBe(BINARY)
    expect(world.coreCalls[0]?.env).toEqual(UNICA_ENV)
    expect(world.spawned).toHaveLength(1)
    const spawned = world.spawned[0]
    if (spawned === undefined) throw new Error('демон не запущен')
    expect(spawned.binary).toBe(BINARY)
    expect(spawned.args).toEqual([
      '--daemon',
      '--state-root',
      STATE_ROOT,
      '--core-identity',
      CORE_IDENTITY,
      '--idle-grace-ms',
      '900000',
    ])
    expect(spawned.env).toMatchObject({ ...UNICA_ENV, LANG: 'ru_RU.UTF-8' })
  })

  it('запускает отсутствующий демон и не трогает демон своего state-root', async () => {
    const oldIdentity = processOf(301, 1, daemonArgv('b'.repeat(64)), { ...UNICA_ENV, LANG: 'ru_RU.UTF-8' })
    const { world, probes } = createFakeWorld([MCP, oldIdentity], { hostEnv: { LANG: 'C' } })
    const keeper = createUnicaDaemonKeeper({ probes })
    expect((await keeper.ensure()).action).toBe('started')
    expect(world.signals).toHaveLength(0)
    expect(world.live.has(301)).toBe(true)
    const spawned = world.spawned[0]
    if (spawned === undefined) throw new Error('демон не запущен')
    expect(spawned.args).toEqual([
      '--daemon',
      '--state-root',
      STATE_ROOT,
      '--core-identity',
      CORE_IDENTITY,
      '--idle-grace-ms',
      '900000',
    ])
    expect(spawned.env['LANG']).toBe('C.UTF-8')
    expect(spawned.env).toMatchObject(UNICA_ENV)
  })

  it('добивает демон SIGKILL, если он не ушёл после SIGTERM', async () => {
    const { world, probes } = createFakeWorld([MCP, LOCALE_LESS_DAEMON], { ignoreTerm: true })
    const keeper = createUnicaDaemonKeeper({ probes })
    expect((await keeper.ensure()).action).toBe('restarted')
    expect(world.signals.map((item) => item.signal)).toEqual(['SIGTERM', 'SIGKILL'])
    expect(world.spawned).toHaveLength(1)
  })

  it('демон не остановился — предупреждение, новый не запускается', async () => {
    const warnings: string[] = []
    const { world, probes } = createFakeWorld([MCP, LOCALE_LESS_DAEMON], {
      ignoreTerm: true,
      ignoreKill: true,
    })
    const keeper = createUnicaDaemonKeeper({ warn: (message) => warnings.push(message), probes })
    expect((await keeper.ensure()).action).toBe('unavailable')
    expect(warnings[0]).toContain('не остановился')
    expect(world.signals.map((item) => item.signal)).toEqual(['SIGTERM', 'SIGKILL'])
    expect(world.spawned).toHaveLength(0)
  })
})
