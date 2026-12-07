/**
 * Доставка контура: проектные входы → каталоги скиллов и MCP-записи.
 *
 * spec: issue #18 — Unica вне доставки: её MCP-инструменты и 50 скиллов
 * поднимает upstream-плагин в профиле DSH (docs/UNICA.md).
 * spec: bsp-api-index — контурных скиллов 16 (16-й, `1c-bsp-api`);
 * доставка несёт их, 3 команды, паки проекта и MCP 1c-testpilot/1c-db/1c-kd.
 * invariant: в доставке нет строки `mcp-unica` и корня скиллов с машины.
 * @module tests/unit/delivery.spec
 */

import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

import { describe, expect, it } from 'vitest'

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

describe('actualDbUrl и kdUrl', () => {
  it('умолчания совпадают с прокси тулкита и станцией КД', () => {
    expect(actualDbUrl({}, null)).toBe('http://127.0.0.1:6003/mcp')
    expect(kdUrl({})).toBe('http://127.0.0.1:8060/mcp')
  })

  it('локальный оверлей применяется только при совпавшем desired_url', () => {
    const contour = { '1c_db': { url: 'http://127.0.0.1:6100/mcp' } }
    expect(actualDbUrl(contour, { '1c_db': { url: 'http://127.0.0.1:6101/mcp', desired_url: 'http://127.0.0.1:6100/mcp' } }))
      .toBe('http://127.0.0.1:6101/mcp')
    expect(actualDbUrl(contour, { '1c_db': { url: 'http://127.0.0.1:6101/mcp', desired_url: 'http://127.0.0.1:6200/mcp' } }))
      .toBe('http://127.0.0.1:6100/mcp')
  })

  it('адрес станции КД берётся из contour.json', () => {
    expect(kdUrl({ '1c_kd': { url: 'http://127.0.0.1:9060/mcp' } })).toBe('http://127.0.0.1:9060/mcp')
  })
})

describe('readProject и mcpRows', () => {
  it('собирает три базовые записи и инстанс мультистенда', () => {
    const tree = tempTree({
      '.dsh/1c/contour.json': JSON.stringify({ '1c_db': { url: 'http://127.0.0.1:6100/mcp' }, '1c_kd': { url: 'http://127.0.0.1:9060/mcp' } }),
      '.dsh/1c/contour.local.json': JSON.stringify({ '1c_db': { url: 'http://127.0.0.1:6101/mcp', desired_url: 'http://127.0.0.1:6100/mcp' } }),
      '.dsh/1c/db-instances.yaml': 'instances:\n  base2:\n    channel: second\n',
    })
    try {
      const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => readFileSync(path, 'utf8'))
      expect(reading.problems).toEqual([])
      const rows = mcpRows(project(tree.root), reading, { packageRoot: '/pkg', home: '/home/tester' })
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
      const rows = mcpRows(project(tree.root), reading, { packageRoot: '/pkg', home: '/home/tester' })
      expect(rows[0]?.config.command).toBe('/home/tester/.local/bin/1c-testpilot')
      const overridden = mcpRows(project(tree.root), reading, {
        packageRoot: '/pkg',
        home: '/home/tester',
        env: { DSH_1C_TESTPILOT: '/opt/testpilot/bin/1c-testpilot' },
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
      const delivery = planDelivery(markers, { root: '/pkg', home: '/home/tester' })
      expect(delivery.mcp[0]?.config.serverName).toBe('1c-testpilot')
      expect(delivery.mcp[1]?.config.url).toBe('http://127.0.0.1:6100/mcp')
      expect(delivery.problems).toEqual([])
    } finally {
      tree.cleanup()
    }
  })
})
