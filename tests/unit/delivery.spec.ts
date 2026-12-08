/**
 * Доставка контура: проектные входы → каталоги скиллов и MCP-записи.
 *
 * spec: issue #18 — Unica вне доставки: её MCP-инструменты и 50 скиллов
 * поднимает upstream-плагин в профиле DSH (docs/UNICA.md).
 * spec: bsp-api-index — контурных скиллов 16 (16-й, `1c-bsp-api`);
 * доставка несёт их, 3 команды, паки проекта и MCP 1c-testpilot/1c-db/1c-kd.
 * spec: docs/plans/tree-base-isolation.md, «Готово» 1 — факт 1c-db
 * принимается только со своим root и несвободным чужим портом (Т1).
 * invariant: в доставке нет строки `mcp-unica` и корня скиллов с машины.
 * @module tests/unit/delivery.spec
 */

import { createHash } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { afterEach, describe, expect, it } from 'vitest'

import type { ContourProject } from '../../src/contract.js'
import {
  actualDbUrl,
  DEFAULT_KD_URL,
  kdUrl,
  mcpRows,
  parseDbInstances,
  readProject,
  skillDirs,
} from '../../src/delivery/config.js'
import { planDelivery } from '../../src/delivery/index.js'

/** Временный каталог с файлами; возвращает корень и уборщик. */
function tempTree(files: Record<string, string>): { root: string; cleanup: () => void } {
  const root = mkdtempSync(join(tmpdir(), 'dsh-1c-delivery-'))
  for (const [name, text] of Object.entries(files)) {
    const path = join(root, name)
    mkdirSync(join(path, '..'), { recursive: true })
    writeFileSync(path, text)
  }
  return { root, cleanup: () => rmSync(root, { recursive: true, force: true }) }
}

/** Проект на новой раскладке без чтения с диска. */
function project(root: string): ContourProject {
  return { root, layout: 'dsh', contour: {} }
}

describe('parseDbInstances', () => {
  it('читает инстансы и подставляет имя каналом', () => {
    const text = [
      'instances:',
      '  base2:',
      '    connection: File=build/ib/base2',
      '    channel: second',
      '  base3:',
      '    connection: File=build/ib/base3',
    ].join('\n')
    expect(parseDbInstances(text)).toEqual([
      { name: 'base2', channel: 'second' },
      { name: 'base3', channel: 'base3' },
    ])
  })

  it('отбивает имя и канал вне набора matcher’а гейта', () => {
    expect(() => parseDbInstances('instances:\n  Base2:\n    channel: x\n')).toThrow(/вне \[a-z0-9_-\]/)
    expect(() => parseDbInstances('instances:\n  base2:\n    channel: "a b"\n')).toThrow(/канал/)
  })

  it('отбивает табуляцию: YAML не разобран бы молча', () => {
    expect(() => parseDbInstances('instances:\n\tbase2:\n')).toThrow(/табуляция/)
  })

  it('моно-режим: блок пуст или отсутствует', () => {
    expect(parseDbInstances('')).toEqual([])
    expect(parseDbInstances('# без блока\nother: 1\n')).toEqual([])
  })
})

describe('actualDbUrl: четыре исхода верификации факта', () => {
  const desired = 'http://127.0.0.1:6100/mcp'
  const fact = 'http://127.0.0.1:6101/mcp'
  const contour = { '1c_db': { url: desired } }
  const trees: Array<{ root: string; cleanup: () => void }> = []

  /** Дерево-фикстура; уборка после каждого теста. */
  function tree(): { root: string; cleanup: () => void } {
    const created = tempTree({})
    trees.push(created)
    return created
  }

  /** Реестр владельцев порта: файлы `<port>.json` в каталоге состояния. */
  function stateDir(records: Record<string, unknown> = {}): { state: string; cleanup: () => void } {
    const state = mkdtempSync(join(tmpdir(), 'dsh-1c-state-'))
    mkdirSync(join(state, 'proxies'), { recursive: true })
    for (const [port, record] of Object.entries(records)) {
      writeFileSync(join(state, 'proxies', `${port}.json`), JSON.stringify(record))
    }
    return { state, cleanup: () => rmSync(state, { recursive: true, force: true }) }
  }

  /** Запись реестра: treeKey считается тестом по sha1(realpath), не реализацией. */
  function ownerRecord(root: string, pid: number): Record<string, unknown> {
    const real = realpathSync(root)
    const treeKey = createHash('sha1').update(real, 'utf8').digest('hex').slice(0, 8)
    return { root: real, treeKey, pid, url: fact }
  }

  /** pid завершившегося и собранного процесса — независимый источник «мёртв». */
  function deadPid(): number {
    const result = spawnSync('sh', ['-c', 'echo $$'], { encoding: 'utf8' })
    const pid = Number(result.stdout.trim())
    expect(Number.isInteger(pid) && pid > 0).toBe(true)
    return pid
  }

  afterEach(() => {
    for (const item of trees.splice(0)) item.cleanup()
  })

  it('умолчание без contour: no-fact, монтаж по желаемому url', () => {
    const state = stateDir()
    try {
      expect(actualDbUrl({}, null, tree().root, state.state))
        .toMatchObject({ kind: 'no-fact', desired: 'http://127.0.0.1:6003/mcp' })
      expect(kdUrl({})).toBe('http://127.0.0.1:8060/mcp')
    } finally {
      state.cleanup()
    }
  })

  it('own: local.root совпал с деревом — фактический url', () => {
    const state = stateDir()
    const own = tree()
    try {
      const local = { '1c_db': { url: fact, desired_url: desired, root: realpathSync(own.root) } }
      expect(actualDbUrl(contour, local, own.root, state.state))
        .toMatchObject({ kind: 'own', url: fact, desired })
    } finally {
      state.cleanup()
    }
  })

  it('foreign: чужой root — факт недействителен, монтаж по желаемому url', () => {
    const state = stateDir()
    const own = tree()
    const localRoot = tree().root
    try {
      const local = { '1c_db': { url: fact, desired_url: desired, root: realpathSync(localRoot) } }
      expect(actualDbUrl(contour, local, own.root, state.state))
        .toMatchObject({ kind: 'foreign', owner: realpathSync(localRoot), desired })
    } finally {
      state.cleanup()
    }
  })

  it('no-fact: local нет или в нём нет root', () => {
    const state = stateDir()
    const own = tree()
    try {
      expect(actualDbUrl(contour, null, own.root, state.state))
        .toMatchObject({ kind: 'no-fact', desired })
      const withoutRoot = { '1c_db': { url: fact, desired_url: desired } }
      expect(actualDbUrl(contour, withoutRoot, own.root, state.state))
        .toMatchObject({ kind: 'no-fact', desired })
    } finally {
      state.cleanup()
    }
  })

  it('port-foreign: порт факта держит живое чужое дерево', () => {
    const foreign = tree()
    const own = tree()
    const state = stateDir({ '6101': ownerRecord(foreign.root, process.pid) })
    try {
      const local = { '1c_db': { url: fact, desired_url: desired, root: realpathSync(own.root) } }
      expect(actualDbUrl(contour, local, own.root, state.state))
        .toMatchObject({ kind: 'port-foreign', owner: realpathSync(foreign.root), desired })
    } finally {
      state.cleanup()
    }
  })

  it('port-foreign: желаемый порт занят чужим деревом даже без факта', () => {
    const foreign = tree()
    const own = tree()
    const state = stateDir({ '6100': ownerRecord(foreign.root, process.pid) })
    try {
      expect(actualDbUrl(contour, null, own.root, state.state))
        .toMatchObject({ kind: 'port-foreign', owner: realpathSync(foreign.root), desired })
    } finally {
      state.cleanup()
    }
  })

  it('port-foreign: неявный порт url — эффективный 80, как в python-зеркале', () => {
    const foreign = tree()
    const own = tree()
    const state = stateDir({ '80': ownerRecord(foreign.root, process.pid) })
    try {
      const implicit = { '1c_db': { url: 'http://127.0.0.1/mcp' } }
      expect(actualDbUrl(implicit, null, own.root, state.state))
        .toMatchObject({ kind: 'port-foreign', owner: realpathSync(foreign.root), desired: 'http://127.0.0.1/mcp' })
    } finally {
      state.cleanup()
    }
  })

  it('запись реестра с мёртвым pid владельцем не считается', () => {
    const foreign = tree()
    const own = tree()
    const state = stateDir({ '6101': ownerRecord(foreign.root, deadPid()) })
    try {
      const local = { '1c_db': { url: fact, desired_url: desired, root: realpathSync(own.root) } }
      expect(actualDbUrl(contour, local, own.root, state.state))
        .toMatchObject({ kind: 'own', url: fact, desired })
    } finally {
      state.cleanup()
    }
  })

  it('смена желаемого url снимает устаревший факт (no-fact)', () => {
    const state = stateDir()
    const own = tree()
    try {
      const local = {
        '1c_db': { url: fact, desired_url: 'http://127.0.0.1:6200/mcp', root: realpathSync(own.root) },
      }
      expect(actualDbUrl(contour, local, own.root, state.state))
        .toMatchObject({ kind: 'no-fact', desired })
    } finally {
      state.cleanup()
    }
  })

  it('адрес станции КД берётся из contour.json', () => {
    expect(kdUrl({ '1c_kd': { url: 'http://127.0.0.1:9060/mcp' } })).toBe('http://127.0.0.1:9060/mcp')
  })
})

describe('readProject и mcpRows', () => {
  it('собирает три базовые записи и инстанс мультистенда', () => {
    const tree = tempTree({
      '.dsh/1c/contour.json': JSON.stringify({ '1c_db': { url: 'http://127.0.0.1:6100/mcp' }, '1c_kd': { url: 'http://127.0.0.1:9060/mcp' } }),
      '.dsh/1c/db-instances.yaml': 'instances:\n  base2:\n    channel: second\n',
    })
    writeFileSync(join(tree.root, '.dsh/1c/contour.local.json'), JSON.stringify({
      '1c_db': {
        url: 'http://127.0.0.1:6101/mcp',
        desired_url: 'http://127.0.0.1:6100/mcp',
        root: realpathSync(tree.root),
      },
    }))
    const env = { DSH_1C_STATE_DIR: join(tree.root, 'state') }
    try {
      const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => readFileSync(path, 'utf8'))
      expect(reading.problems).toEqual([])
      const rows = mcpRows(project(tree.root), reading, { packageRoot: '/pkg', home: '/home/tester', env })
      expect(rows.map((row) => row.config.serverName)).toEqual(['1c-testpilot', '1c-db', '1c-kd', '1c-db-base2'])
      expect(rows[0]?.config.env?.['TC1C_PROFILES_FILE']).toBe(join(tree.root, '.dsh', '1c', 'testpilot', 'profiles.yaml'))
      expect(rows[1]?.config.url).toBe('http://127.0.0.1:6101/mcp')
      expect(rows[2]?.config.url).toBe('http://127.0.0.1:9060/mcp')
      expect(rows[3]?.config.url).toBe('http://127.0.0.1:6101/mcp?channel=second')
      // spec: docs/plans/1c-db-tools-recovery.md, «Готово» 1 — бюджет
      // реконнекта на HTTP-строках, stdio остаётся на дефолте пакета.
      const policy = { maxAttempts: 120, maxDelayMs: 30_000 }
      expect(rows[1]?.config.reconnect).toEqual(policy)
      expect(rows[2]?.config.reconnect).toEqual(policy)
      expect(rows[3]?.config.reconnect).toEqual(policy)
      expect(rows[0]?.config.reconnect).toBeUndefined()
    } finally {
      tree.cleanup()
    }
  })

  it('команда 1c-testpilot — абсолютный путь установки, подмена — DSH_1C_TESTPILOT', () => {
    // target: хост как systemd user service несёт PATH без ~/.local/bin —
    // MCP-команда по имени не стартует. Абсолютный путь установки
    // (scripts/install_testpilot.sh).
    const tree = tempTree({ '.dsh/1c/contour.json': '{}' })
    try {
      const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
        try {
          return readFileSync(path, 'utf8')
        } catch {
          return null
        }
      })
      const env = { DSH_1C_STATE_DIR: join(tree.root, 'state') }
      const rows = mcpRows(project(tree.root), reading, { packageRoot: '/pkg', home: '/home/tester', env })
      expect(rows[0]?.config.command).toBe('/home/tester/.local/bin/1c-testpilot')
      const overridden = mcpRows(project(tree.root), reading, {
        packageRoot: '/pkg',
        home: '/home/tester',
        env: { ...env, DSH_1C_TESTPILOT: '/opt/testpilot/bin/1c-testpilot' },
      })
      expect(overridden[0]?.config.command).toBe('/opt/testpilot/bin/1c-testpilot')
    } finally {
      tree.cleanup()
    }
  })

  it('битый db-instances не роняет доставку, проблема названа', () => {
    const tree = tempTree({ '.dsh/1c/db-instances.yaml': 'instances:\n  Bad Name:\n' })
    try {
      const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
        try {
          return readFileSync(path, 'utf8')
        } catch {
          return null
        }
      })
      expect(reading.instances).toEqual([])
      expect(reading.problems[0]).toMatch(/db-instances\.yaml/)
    } finally {
      tree.cleanup()
    }
  })
})

describe('раскладка и скиллы', () => {
  it('корни скиллов: пакет контура и команды', () => {
    expect(skillDirs('/pkg')).toEqual([
      '/pkg/skills',
      '/pkg/commands',
    ])
  })

  it('корни скиллов с проектом: вендоренные паки после пакета', () => {
    expect(skillDirs('/pkg', '/proj/.dsh/1c/skills')).toEqual([
      '/pkg/skills',
      '/pkg/commands',
      '/proj/.dsh/1c/skills',
    ])
  })

  it('planDelivery читает канон .dsh/1c у проекта на маркерах', () => {
    const tree = tempTree({ '.dsh/1c/contour.json': JSON.stringify({ '1c_db': { url: 'http://127.0.0.1:6100/mcp' } }) })
    try {
      const markers: ContourProject = { root: tree.root, layout: 'markers', contour: {} }
      const delivery = planDelivery(markers, {
        root: '/pkg',
        home: '/home/tester',
        env: { DSH_1C_STATE_DIR: join(tree.root, 'state') },
      })
      expect(delivery.mcp[0]?.config.serverName).toBe('1c-testpilot')
      expect(delivery.mcp[1]?.config.url).toBe('http://127.0.0.1:6100/mcp')
      expect(delivery.problems).toEqual([])
    } finally {
      tree.cleanup()
    }
  })
})
