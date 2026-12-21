/**
 * Доставка контура хост-плагином: монтирование скиллов и MCP в области агента.
 *
 * Правило одно: каталог сессии резолвится в проект 1С → доставка поверх
 * ЛЮБОГО пресета (standard, ролевой, без пресета). Вне 1С-проекта — ничего.
 * Unica в доставку не входит: её инструменты и скиллы поднимает
 * upstream-плагин в профиле DSH (docs/UNICA.md).
 * Отдельного пресета контура нет; выбор пресета доставку не включает и не
 * выключает.
 * spec: docs/plans/tree-base-isolation.md, «Готово» 4 — при skip не
 * монтируются `1c-db*` и `1c-testpilot`, `1c-kd` и скиллы остаются; заметка
 * через `agent.inject` называет порт/владельца и команду подъёма; при
 * own/desired заметки нет, при share — назван владелец.
 * invariant: заметка о стенде уходит один раз на создание агента.
 * @module tests/unit/delivery-mount.spec
 */

import { createHash } from 'node:crypto'
import { chmodSync, mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { applyDelivery } from '../../src/delivery/index.js'

/** Монтирование, перехваченное фальшивой областью агента. */
interface Mount {
  readonly spec: string
  readonly config: Record<string, unknown>
}

/** Стенд: фальшивые ctx/agent/services, настоящий applyDelivery. */
function harness(options: { cwd: string; services?: Record<string, unknown> }) {
  const mounts: Mount[] = []
  const injected: unknown[] = []
  const registered: unknown[] = []
  const listeners = new Map<string, ((...args: never[]) => unknown)[]>()
  const services: Record<string, unknown> = {
    loader: { import: async (spec: string) => ({ spec }) },
    workingDirectory: { ensure: async () => options.cwd },
    shellEnv: { register: (contributor: unknown) => { registered.push(contributor) } },
    ...options.services,
  }
  const injections: ((inner: unknown) => void)[] = []
  const ctx = {
    on(name: string, listener: (...args: never[]) => unknown) {
      const list = listeners.get(name) ?? []
      list.push(listener)
      listeners.set(name, list)
    },
    get(key: string) { return services[key] },
    inject(deps: string[], callback: (inner: unknown) => void) {
      if (deps.every((dep) => services[dep] !== undefined)) callback(ctx)
      else injections.push(callback)
    },
    logger: { warn() {} },
  }
  applyDelivery(ctx as never)
  const fireInjections = () => { for (const callback of injections) callback(ctx) }
  const emit = async (name: string, ...args: unknown[]): Promise<void> => {
    for (const listener of listeners.get(name) ?? []) {
      await (listener as (...values: unknown[]) => Promise<unknown>)(...args, async () => ({ kind: 'continue' }))
    }
  }
  const agent = (id: string, agentPreset?: string) => ({
    id,
    session: { header: agentPreset === undefined ? {} : { agentPreset } },
    inject: (message: unknown) => { injected.push(message) },
    ctx: {
      plugin: async (plugin: unknown, config: unknown) => {
        mounts.push({ spec: (plugin as { spec: string }).spec, config: config as Record<string, unknown> })
      },
    },
  })
  return { mounts, injected, registered, emit, agent, services, fireInjections }
}

/** Дождаться асинхронной доставки, запущенной без await (событие создания). */
async function settle(done: () => boolean): Promise<void> {
  for (let attempt = 0; attempt < 50; attempt += 1) {
    if (done()) return
    await new Promise((resolve) => setTimeout(resolve, 10))
  }
}

/** Каталог 1С-проекта с маркером. */
function projectTree(): { root: string; cleanup: () => void } {
  const root = mkdtempSync(join(tmpdir(), 'dsh-1c-mount-'))
  writeFileSync(join(root, 'v8project.yaml'), 'workPath: src\nsource-set:\n  - name: main\n    type: CONFIGURATION\n    path: src/cf\n')
  mkdirSync(join(root, 'src', 'cf'), { recursive: true })
  return { root, cleanup: () => rmSync(root, { recursive: true, force: true }) }
}

/** Каталог вне 1С-проекта. */
function bareTree(): { root: string; cleanup: () => void } {
  const root = mkdtempSync(join(tmpdir(), 'dsh-1c-bare-'))
  return { root, cleanup: () => rmSync(root, { recursive: true, force: true }) }
}

/** Тот же 1С-проект, но дерево помечено как git-ворктри: `.git` — файл. */
function worktreeTree(): { root: string; cleanup: () => void } {
  const tree = projectTree()
  writeFileSync(join(tree.root, '.git'), 'gitdir: /nonexistent\n')
  return tree
}

/** Слой факта urls: пишется после создания дерева, когда известен realpath. */
function writeLocal(root: string, layer: Readonly<Record<string, unknown>>): void {
  const dir = join(root, '.dsh', '1c')
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, 'contour.local.json'), JSON.stringify(layer))
}

/** `contour.json` проекта: ключ интерпретатора и прочие входы. */
function writeContour(root: string, contour: Readonly<Record<string, unknown>>): void {
  const dir = join(root, '.dsh', '1c')
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, 'contour.json'), JSON.stringify(contour))
}

/** Фейковый исполняемый интерпретатор: файл с битом исполнения. */
function writePython(path: string): void {
  mkdirSync(join(path, '..'), { recursive: true })
  writeFileSync(path, '#!/bin/sh\nexit 0\n')
  chmodSync(path, 0o755)
}

/** Запись реестра портов: pid — живой процесс теста, treeKey считает тест. */
function writeProxy(port: number, root: string): void {
  const real = realpathSync(root)
  const treeKey = createHash('sha1').update(real, 'utf8').digest('hex').slice(0, 8)
  mkdirSync(join(stateDir, 'proxies'), { recursive: true })
  writeFileSync(join(stateDir, 'proxies', `${port}.json`), JSON.stringify({
    root: real,
    treeKey,
    pid: process.pid,
    url: `http://127.0.0.1:${port}/mcp`,
  }))
}

/** Имена реально смонтированных MCP-серверов. */
function mountNames(stand: { mounts: Mount[] }): string[] {
  return stand.mounts
    .filter((mount) => mount.spec === '@deepseek-ai/dsh-mcp-client')
    .map((mount) => String(mount.config['serverName']))
}

/** Текст заметки, ушедшей в контекст сессии. */
function messageText(message: unknown): string {
  const content = (message as { content?: Array<{ type: string; text?: string }> }).content ?? []
  return content.map((block) => block.text ?? '').join('\n')
}

/** Корень состояния на тест: реестр портов не зависит от машины. */
let stateDir = ''
let previousState: string | undefined

beforeEach(() => {
  stateDir = mkdtempSync(join(tmpdir(), 'dsh-1c-mount-state-'))
  previousState = process.env['DSH_1C_STATE_DIR']
  process.env['DSH_1C_STATE_DIR'] = stateDir
})

afterEach(() => {
  if (previousState === undefined) delete process.env['DSH_1C_STATE_DIR']
  else process.env['DSH_1C_STATE_DIR'] = previousState
  rmSync(stateDir, { recursive: true, force: true })
})

/** Состав монтирования: провайдер скиллов и три MCP-сервера (без Unica). */
const DELIVERY_SPECS = [
  '@deepseek-ai/dsh-skill-filesystem',
  '@deepseek-ai/dsh-mcp-client',
  '@deepseek-ai/dsh-mcp-client',
  '@deepseek-ai/dsh-mcp-client',
]

describe('доставка контура', () => {
  it('в 1С-проекте монтирует провайдер скиллов и три MCP-сервера', async () => {
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      await settle(() => stand.mounts.length === 4)
      expect(stand.mounts.map((mount) => mount.spec)).toEqual(DELIVERY_SPECS)
      const skills = stand.mounts[0]?.config
      expect(skills?.['includeDefaultRoots']).toBe(false)
      expect(skills?.['providerName']).toBe('1c-contour')
      expect((skills?.['customSkillDirs'] as string[])[0]).toMatch(/\/skills$/)
      expect(stand.mounts[1]?.config['serverName']).toBe('1c-testpilot')
      expect(stand.mounts[1]?.config['cwd']).toBe(tree.root)
      expect(stand.mounts[2]?.config['serverName']).toBe('1c-db')
      // spec: docs/plans/1c-db-tools-recovery.md, «Готово» 1 — конфиг,
      // реально переданный пакету, несёт политику и не держит старт сессии.
      for (const mount of stand.mounts.slice(2)) {
        expect(mount.config['reconnect']).toEqual({ maxAttempts: 120, maxDelayMs: 30_000 })
        expect(mount.config['failOnStartupError']).toBe(false)
      }
      expect(stand.mounts[1]?.config['reconnect']).toBeUndefined()
      expect(stand.registered).toHaveLength(1)
    } finally {
      tree.cleanup()
    }
  })

  it('agent/created возвращается после монтажа: первый шаг уже с тулами', async () => {
    // spec: issue #27 — набор тулов резолвится до agent/pre-step, поэтому
    // доставка обязана завершиться к объявлению агента, иначе субагент
    // (создаётся на каждое сообщение) не видит MCP никогда.
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(stand.mounts).toHaveLength(4)
    } finally {
      tree.cleanup()
    }
  })

  it('повторное создание агента (resume) доставляет MCP заново', async () => {
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(stand.mounts).toHaveLength(8)
    } finally {
      tree.cleanup()
    }
  })

  it('пресет не важен: standard, ролевой и отсутствие пресета дают доставку', async () => {
    const tree = projectTree()
    try {
      for (const [index, preset] of ['standard', '1c-executor', undefined].entries()) {
        const stand = harness({ cwd: tree.root })
        await stand.emit('agent/created', { agent: stand.agent(`s${index}`, preset) })
        await settle(() => stand.mounts.length === 4)
        expect(stand.mounts.map((mount) => mount.spec)).toEqual(DELIVERY_SPECS)
      }
    } finally {
      tree.cleanup()
    }
  })

  it('повторное событие не дублирует доставку', async () => {
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root })
      const agent = stand.agent('s1', 'standard')
      await stand.emit('agent/created', { agent })
      await stand.emit('agent/pre-step', { agent })
      await stand.emit('agent/created', { agent })
      await settle(() => stand.mounts.length === 4)
      expect(stand.mounts).toHaveLength(4)
    } finally {
      tree.cleanup()
    }
  })

  it('вне 1С-проекта не монтирует ни скиллов, ни MCP', async () => {
    const tree = bareTree()
    try {
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      await stand.emit('agent/pre-step', { agent: stand.agent('s1', 'standard') })
      expect(stand.mounts).toEqual([])
    } finally {
      tree.cleanup()
    }
  })

  it('pre-step догоняет доставку до первого шага', async () => {
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/pre-step', { agent: stand.agent('s1', 'standard') })
      expect(stand.mounts).toHaveLength(4)
    } finally {
      tree.cleanup()
    }
  })

  it('DSH_1C_ROOT регистрируется, когда shellEnv поднимается позже', async () => {
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root, services: { shellEnv: undefined } })
      expect(stand.registered).toHaveLength(0)
      stand.services['shellEnv'] = { register: (contributor: unknown) => { stand.registered.push(contributor) } }
      stand.fireInjections()
      expect(stand.registered).toHaveLength(1)
    } finally {
      tree.cleanup()
    }
  })

  it('без сервиса каталога доставка молча не монтируется', async () => {
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root, services: { workingDirectory: undefined } })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(stand.mounts).toEqual([])
    } finally {
      tree.cleanup()
    }
  })

  it('skip: ворктри без стенда — только 1c-kd и скиллы, заметка один раз', async () => {
    const tree = worktreeTree()
    try {
      const dir = join(tree.root, '.dsh', '1c')
      mkdirSync(dir, { recursive: true })
      writeFileSync(join(dir, 'db-instances.yaml'), 'instances:\n  base2:\n    channel: second\n')
      const stand = harness({ cwd: tree.root })
      const agent = stand.agent('s1', 'standard')
      await stand.emit('agent/created', { agent })
      await stand.emit('agent/pre-step', { agent })
      expect(stand.mounts.map((mount) => mount.spec)).toEqual([
        '@deepseek-ai/dsh-skill-filesystem',
        '@deepseek-ai/dsh-mcp-client',
      ])
      expect(mountNames(stand)).toEqual(['1c-kd'])
      expect(stand.injected).toHaveLength(1)
      const note = messageText(stand.injected[0])
      expect(note).toContain('свободен')
      expect(note).toContain(`start_1c_db.sh ${realpathSync(tree.root)}`)
      expect(note).toContain('оператор')
      expect(note).toContain('доставка станции не поднимает')
    } finally {
      tree.cleanup()
    }
  })

  it('skip: resume нового агента с тем же id даёт заметку снова', async () => {
    const tree = worktreeTree()
    try {
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(stand.injected).toHaveLength(2)
      expect(mountNames(stand)).toEqual(['1c-kd', '1c-kd'])
    } finally {
      tree.cleanup()
    }
  })

  it('skip: чужой порт — заметка называет владельца и команду своего дерева', async () => {
    const foreign = projectTree()
    const tree = worktreeTree()
    try {
      writeProxy(6003, foreign.root)
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(mountNames(stand)).toEqual(['1c-kd'])
      expect(stand.injected).toHaveLength(1)
      const note = messageText(stand.injected[0])
      expect(note).toContain(realpathSync(foreign.root))
      expect(note).toContain('занят')
      expect(note).toContain(`start_1c_db.sh ${realpathSync(tree.root)}`)
    } finally {
      tree.cleanup()
      foreign.cleanup()
    }
  })

  it('own: заметки о стенде нет', async () => {
    const tree = projectTree()
    try {
      writeLocal(tree.root, {
        '1c_db': {
          url: 'http://127.0.0.1:6101/mcp',
          desired_url: 'http://127.0.0.1:6003/mcp',
          root: realpathSync(tree.root),
        },
      })
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(mountNames(stand)).toEqual(['1c-testpilot', '1c-db', '1c-kd'])
      expect(stand.injected).toEqual([])
    } finally {
      tree.cleanup()
    }
  })

  it('desired: заметки о стенде нет', async () => {
    const tree = projectTree()
    try {
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(mountNames(stand)).toEqual(['1c-testpilot', '1c-db', '1c-kd'])
      expect(stand.injected).toEqual([])
    } finally {
      tree.cleanup()
    }
  })

  it('share: монтирует url владельца, заметка называет его', async () => {
    const owner = projectTree()
    const tree = worktreeTree()
    try {
      writeLocal(owner.root, {
        '1c_db': {
          url: 'http://127.0.0.1:6201/mcp',
          desired_url: 'http://127.0.0.1:6003/mcp',
          root: realpathSync(owner.root),
        },
      })
      const dir = join(tree.root, '.dsh', '1c')
      mkdirSync(dir, { recursive: true })
      writeFileSync(join(dir, 'db-share'), `${realpathSync(owner.root)}\n`)
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(mountNames(stand)).toEqual(['1c-testpilot', '1c-db', '1c-kd'])
      const db = stand.mounts.find((mount) => mount.config['serverName'] === '1c-db')
      expect(db?.config['url']).toBe('http://127.0.0.1:6201/mcp')
      expect(stand.injected).toHaveLength(1)
      const note = messageText(stand.injected[0])
      expect(note).toContain(realpathSync(owner.root))
      expect(note).toMatch(/шаринг/)
      // spec: docs/plans/tree-base-isolation.md, «Модель» п. 2 — свой
      // поднятый стенд выводит дерево из шаринга со следующей сессии.
      expect(note).toContain('из шаринга со следующей сессии')
      expect(note).toContain(`start_1c_db.sh ${realpathSync(tree.root)}`)
    } finally {
      tree.cleanup()
      owner.cleanup()
    }
  })

  it('1c-testpilot: command — выбранный Python из ключа, args — скрипт testpilot', async () => {
    // spec: docs/plans/worktree-test-python.md, Г2 — MCP-запись монтируется
    // как «Python + скрипт»: интерпретатор выбирает ключ contour.json, shebang
    // скрипта его не выбирает.
    const tree = projectTree()
    const previous = process.env['DSH_1C_TESTPILOT']
    try {
      const python = join(tree.root, 'tools', 'python')
      writePython(python)
      writeContour(tree.root, { '1c': { testpilot: { python } } })
      const script = '/opt/testpilot/bin/1c-testpilot'
      process.env['DSH_1C_TESTPILOT'] = script
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      await settle(() => stand.mounts.length === 4)
      const mount = stand.mounts.find((item) => item.config['serverName'] === '1c-testpilot')
      expect(mount?.config['command']).toBe(python)
      expect(mount?.config['command']).not.toBe(script)
      expect(mount?.config['args']).toEqual([script])
    } finally {
      if (previous === undefined) delete process.env['DSH_1C_TESTPILOT']
      else process.env['DSH_1C_TESTPILOT'] = previous
      tree.cleanup()
    }
  })

  it('skip: ключ интерпретатора не добавляет 1c-testpilot в пропущенном ворктри', async () => {
    // spec: docs/plans/worktree-test-python.md, Г2 — при stand-skip строка
    // 1c-testpilot не монтируется целиком даже при заданном ключе.
    const tree = worktreeTree()
    try {
      const python = join(tree.root, 'tools', 'python')
      writePython(python)
      writeContour(tree.root, { '1c': { testpilot: { python } } })
      const stand = harness({ cwd: tree.root })
      await stand.emit('agent/created', { agent: stand.agent('s1', 'standard') })
      expect(mountNames(stand)).toEqual(['1c-kd'])
      expect(stand.mounts.some((item) => item.config['command'] !== undefined)).toBe(false)
    } finally {
      tree.cleanup()
    }
  })
})
