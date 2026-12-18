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

import { rmSync } from 'node:fs'

import { describe, expect, it } from 'vitest'

import type { DaemonProbe, ProcessSnapshot } from '../../src/unica-daemon.js'
import {
  createUnicaDaemonKeeper,
  daemonEnv,
  findMcpProcess,
  hostLocale,
  isUnicaTool,
  isUtf8Locale,
  parseCmdline,
  parseEnviron,
  planDaemon,
} from '../../src/unica-daemon.js'
import { apply } from '../../src/index.js'
import { createFixture } from '../helpers/fixture.js'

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

/** Минимальный контекст плагина: запоминает обработчики событий. */
interface FakeContext {
  readonly handlers: Map<string, ((...args: any[]) => any)[]>
  readonly ctx: unknown
}

/** Подменить хост: каталог сессии, логгер и подписка на события. */
function createFakeContext(cwd: string): FakeContext {
  const handlers = new Map<string, ((...args: any[]) => any)[]>()
  const ctx = {
    logger: {
      warn: () => undefined,
      info: () => undefined,
      debug: () => undefined,
    },
    on: (event: string, handler: (...args: any[]) => any) => {
      const list = handlers.get(event) ?? []
      list.push(handler)
      handlers.set(event, list)
      return () => handlers.set(event, (handlers.get(event) ?? []).filter((item) => item !== handler))
    },
    get: () => undefined,
    inject: (_deps: string[], callback: (inner: unknown) => void) => callback(ctx),
    workingDirectory: {
      get: () => cwd,
      ensure: async () => cwd,
    },
  }
  return { handlers, ctx }
}

/** Агент сессии для события pre-execute. */
function agentOf(): { session: { id: string; header: Record<string, never> } } {
  return { session: { id: 's1', header: {} } }
}

/** Выполнить с подменённым корнем состояния контура. */
async function withStateDir<T>(dir: string, body: () => Promise<T> | T): Promise<T> {
  const previous = process.env['DSH_1C_STATE_DIR']
  process.env['DSH_1C_STATE_DIR'] = dir
  try {
    return await body()
  } finally {
    if (previous === undefined) delete process.env['DSH_1C_STATE_DIR']
    else process.env['DSH_1C_STATE_DIR'] = previous
  }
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
  it('эффективная локаль: LC_ALL перекрывает LC_CTYPE, LC_CTYPE — LANG', () => {
    expect(isUtf8Locale({ LANG: 'ru_RU.UTF-8' })).toBe(true)
    expect(isUtf8Locale({ LANG: 'ru_RU.utf8' })).toBe(true)
    expect(isUtf8Locale({ LC_ALL: 'C.UTF-8' })).toBe(true)
    expect(isUtf8Locale({ LC_CTYPE: 'C.UTF-8' })).toBe(true)
    expect(isUtf8Locale({ LANG: 'C' })).toBe(false)
    expect(isUtf8Locale({})).toBe(false)
    expect(isUtf8Locale({ LANG: 'ru_RU.UTF-8', LC_ALL: 'C' })).toBe(false)
    expect(isUtf8Locale({ LANG: 'C', LC_ALL: 'ru_RU.UTF-8' })).toBe(true)
    expect(isUtf8Locale({ LANG: 'ru_RU.UTF-8', LC_CTYPE: 'C' })).toBe(false)
    expect(isUtf8Locale({ LANG: 'C', LC_CTYPE: 'ru_RU.UTF-8', LC_ALL: 'C' })).toBe(false)
  })

  it('LANG хоста при UTF-8, иначе C.UTF-8', () => {
    expect(hostLocale({ LANG: 'ru_RU.UTF-8' })).toBe('ru_RU.UTF-8')
    expect(hostLocale({ LANG: 'en_US.utf8' })).toBe('en_US.utf8')
    expect(hostLocale({ LANG: 'C' })).toBe('C.UTF-8')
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

  it('управляющую локаль LC_CTYPE переопределяет, заданную UTF-8 не трогает', () => {
    const override = daemonEnv({ ...UNICA_ENV, LANG: 'ru_RU.UTF-8', LC_CTYPE: 'C' }, { LANG: 'ru_RU.UTF-8' })
    expect(override['LC_CTYPE']).toBe('ru_RU.UTF-8')
    expect(override['LANG']).toBe('ru_RU.UTF-8')
    const keep = daemonEnv({ ...UNICA_ENV, LANG: 'C', LC_CTYPE: 'en_US.UTF-8' }, { LANG: 'ru_RU.UTF-8' })
    expect(keep['LC_CTYPE']).toBe('en_US.UTF-8')
    expect(keep['LANG']).toBe('C')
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
  it('распознаются общим разбором имён: обе живые формы MCP', () => {
    expect(isUnicaTool('mcp__unica__unica_run_0123456789ab')).toBe(true)
    expect(isUnicaTool('mcp__unica__unica_view_8ba7af26408e')).toBe(true)
    expect(isUnicaTool('mcp__plugin_unica_unica__unica_view_8ba7af26408e')).toBe(true)
    expect(isUnicaTool('mcp__plugin_unica_unica__unica.run')).toBe(true)
    expect(isUnicaTool('mcp__unica__view')).toBe(true)
    expect(isUnicaTool('mcp__1c-db__execute_query')).toBe(false)
    expect(isUnicaTool('bash')).toBe(false)
  })
})

describe('адаптер плагина: проверка перед вызовом Unica', () => {
  it('вызывает ensure перед mcp__unica__*, но не для других инструментов', async () => {
    const fixture = createFixture()
    try {
      const calls: string[] = []
      const keeper = {
        ensure: async () => {
          calls.push('ensure')
          return { action: 'ok' as const }
        },
      }
      const fake = createFakeContext(fixture.tree)
      apply(fake.ctx as never, { unicaDaemon: keeper })
      const handler = fake.handlers.get('tools/pre-execute')?.[0] as
        | ((exec: unknown, next: () => unknown) => Promise<unknown>)
        | undefined
      if (handler === undefined) throw new Error('обработчик pre-execute не подключён')
      await withStateDir(fixture.stateDir, async () => {
        const next = () => {
          calls.push('next')
          return { kind: 'allow' }
        }
        const unica = await handler(
          { name: 'mcp__unica__unica_view_8ba7af26408e', arguments: {}, agent: agentOf() },
          next,
        )
        expect(unica).toEqual({ kind: 'allow' })
        expect(calls).toEqual(['ensure', 'next'])
        calls.length = 0

        const other = await handler(
          { name: 'write', arguments: { file_path: 'docs/readme.md', content: '' }, agent: agentOf() },
          next,
        )
        expect(other).toEqual({ kind: 'allow' })
        expect(calls).toEqual(['next'])
        calls.length = 0

        const otherMcp = await handler(
          { name: 'mcp__1c-db__execute_query', arguments: {}, agent: agentOf() },
          next,
        )
        expect(otherMcp).toEqual({ kind: 'allow' })
        expect(calls).toEqual(['next'])
      })
    } finally {
      rmSync(fixture.root, { recursive: true, force: true })
    }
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
  coreError: string
  spawnError: string
  hideSpawnedProcess: boolean
  nextPid: number
  ignoreTerm: boolean
  ignoreKill: boolean
}

/** Опции подменного окружения. */
interface FakeOptions {
  readonly runtime?: boolean
  readonly coreIdentity?: string | null
  readonly coreError?: string
  readonly spawnError?: string
  readonly hideSpawnedProcess?: boolean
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
    coreError: options.coreError ?? '',
    spawnError: options.spawnError ?? '',
    hideSpawnedProcess: options.hideSpawnedProcess ?? false,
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
      return {
        identity: world.coreIdentity,
        error: world.coreIdentity === null ? world.coreError : '',
      }
    },
    spawn: (binary, args, env) => {
      if (world.spawnError !== '') {
        return Promise.resolve({ pid: null, error: world.spawnError })
      }
      const pid = world.nextPid
      world.nextPid += 1
      const record = { binary, args: [...args], env: { ...env }, pid }
      world.spawned.push(record)
      world.live.add(pid)
      if (!world.hideSpawnedProcess) {
        world.processes.push(processOf(pid, 1, [binary, ...record.args], record.env))
      }
      return Promise.resolve({ pid, error: '' })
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
    const { world, probes } = createFakeWorld([MCP, LOCALE_LESS_DAEMON], {
      coreIdentity: null,
      coreError: 'spawn /opt/unica/bin/unica EACCES',
    })
    const keeper = createUnicaDaemonKeeper({ warn: (message) => warnings.push(message), probes })
    expect((await keeper.ensure()).action).toBe('unavailable')
    expect(warnings[0]).toContain('core-identity Unica не получен')
    expect(warnings[0]).toContain('EACCES')
    expect(world.signals).toHaveLength(0)
  })

  it('демон с UTF-8 локалью не трогается; проверяется перед каждым вызовом', async () => {
    const { world, probes } = createFakeWorld([MCP, UTF8_DAEMON])
    const keeper = createUnicaDaemonKeeper({ probes })
    const results = await Promise.all([keeper.ensure(), keeper.ensure()])
    expect(results.map((result) => result.action)).toEqual(['ok', 'ok'])
    expect(world.reads).toBe(1)
    expect(world.coreCalls).toHaveLength(1)
    expect(world.spawned).toHaveLength(0)
    expect(world.signals).toHaveLength(0)
    expect((await keeper.ensure()).action).toBe('ok')
    expect(world.reads).toBe(2)
    expect(world.coreCalls).toHaveLength(2)
    expect(world.spawned).toHaveLength(0)
    expect(world.signals).toHaveLength(0)
  })

  it('демон с LC_CTYPE UTF-8 не трогается', async () => {
    const daemon = processOf(300, 1, daemonArgv(), { ...UNICA_ENV, LANG: 'C', LC_CTYPE: 'C.UTF-8' })
    const { world, probes } = createFakeWorld([MCP, daemon])
    const keeper = createUnicaDaemonKeeper({ probes })
    expect((await keeper.ensure()).action).toBe('ok')
    expect(world.signals).toHaveLength(0)
    expect(world.spawned).toHaveLength(0)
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

  it('сбой запуска демона — предупреждение с причиной', async () => {
    const warnings: string[] = []
    const { world, probes } = createFakeWorld([MCP], { spawnError: 'spawn /opt/unica/bin/unica ENOENT' })
    const keeper = createUnicaDaemonKeeper({ warn: (message) => warnings.push(message), probes })
    expect((await keeper.ensure()).action).toBe('unavailable')
    expect(warnings[0]).toContain('не удалось запустить демон Unica')
    expect(warnings[0]).toContain('ENOENT')
    expect(world.spawned).toHaveLength(0)
  })

  it('таймаут появления демона — отказ, а не успех', async () => {
    const warnings: string[] = []
    const { world, probes } = createFakeWorld([MCP], { hideSpawnedProcess: true })
    const keeper = createUnicaDaemonKeeper({ warn: (message) => warnings.push(message), probes })
    expect((await keeper.ensure()).action).toBe('unavailable')
    expect(warnings[0]).toContain('демон Unica не поднялся после запуска')
    expect(world.spawned).toHaveLength(1)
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
