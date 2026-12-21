/**
 * Доставка контура: проектные входы → каталоги скиллов и MCP-записи.
 *
 * spec: issue #18 — Unica вне доставки: её MCP-инструменты и 50 скиллов
 * поднимает upstream-плагин в профиле DSH (docs/UNICA.md).
 * spec: bsp-api-index — контурных скиллов 16 (16-й, `1c-bsp-api`);
 * доставка несёт их, 3 команды, паки проекта и MCP 1c-testpilot/1c-db/1c-kd.
 * spec: docs/plans/tree-base-isolation.md, «Готово» 1 — факт 1c-db
 * принимается только со своим root и несвободным чужим портом (Т1).
 * spec: docs/plans/tree-base-isolation.md, «Модель» (резолв 1–4) и
 * «Готово» 4 — доставка монтирует только свою базу: own сильнее шаринга,
 * share даёт url владельца, основное дерево без факта — желаемый url,
 * ворктри без стенда/чужой порт/битый share — skip с причиной (Т3).
 * spec: docs/plans/worktree-db-url.md, Г1 — владелец db-share годен, только
 * если это основное дерево или дерево с действительным фактом (Т1).
 * invariant: в доставке нет строки `mcp-unica` и корня скиллов с машины.
 * @module tests/unit/delivery.spec
 */

import { createHash } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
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
  resolveTestpilotPython,
  resolveDb,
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

/** Фейковый исполняемый интерпретатор: файл с битом исполнения. */
function fakePython(path: string): string {
  mkdirSync(join(path, '..'), { recursive: true })
  writeFileSync(path, '#!/bin/sh\nexit 0\n')
  chmodSync(path, 0o755)
  return path
}

/** Фейковый неисполняемый файл. */
function noexecFile(path: string): string {
  mkdirSync(join(path, '..'), { recursive: true })
  writeFileSync(path, '#!/bin/sh\nexit 0\n')
  chmodSync(path, 0o644)
  return path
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

/**
 * Правило выбора интерпретатора testpilot в доставке совпадает с Г1
 * (`scripts/contour_paths.py`, `tests/test_testpilot_python.py`).
 *
 * spec: docs/plans/worktree-test-python.md, Г2 и «Модель выбора
 * интерпретатора» — ключ `1c.testpilot.python` из contour.json по
 * раскладке `.dsh/1c` → `.dsh`, затем TESTPILOT_PYTHON, затем
 * существующие стандартные venv/pipx; явно заданный негодный путь не
 * подменяется; битый contour.json — отказ с именем файла, кандидат по
 * оставшимся источникам; поиска по PATH нет.
 * invariant: TS- и python-резолверы дают один путь, источник и отказ;
 * пустое значение ключа или переменной — «не задано».
 */
describe('resolveTestpilotPython: матрица резолвера Т1', () => {
  const KEY = '1c.testpilot.python'
  const ENV = 'TESTPILOT_PYTHON'
  const cleans: Array<() => void> = []

  afterEach(() => {
    for (const cleanup of cleans.splice(0)) cleanup()
  })

  /** Временный корень для деревьев и домашних каталогов сценария. */
  function base(): string {
    const dir = mkdtempSync(join(tmpdir(), 'dsh-1c-testpilot-'))
    cleans.push(() => rmSync(dir, { recursive: true, force: true }))
    return dir
  }

  /** Дерево с contour.json (ключ, байты или отсутствие файла). */
  function makeTree(
    root: string,
    name: string,
    options: { readonly key?: unknown; readonly layout?: string; readonly bytes?: Buffer } = {},
  ): string {
    const tree = join(root, 'trees', name)
    mkdirSync(tree, { recursive: true })
    const layout = options.layout ?? '.dsh/1c'
    if (options.bytes !== undefined) {
      const path = join(tree, layout, 'contour.json')
      mkdirSync(join(path, '..'), { recursive: true })
      writeFileSync(path, options.bytes)
    } else if ('key' in options) {
      const path = join(tree, layout, 'contour.json')
      mkdirSync(join(path, '..'), { recursive: true })
      writeFileSync(path, JSON.stringify({ '1c': { testpilot: { python: options.key } } }))
    }
    return tree
  }

  /** Домашний каталог с фейковыми стандартными интерпретаторами. */
  function makeHome(
    root: string,
    name: string,
    options: { readonly venv?: boolean; readonly pipx?: boolean } = {},
  ): string {
    const home = join(root, 'homes', name)
    mkdirSync(home, { recursive: true })
    if (options.venv === true) fakePython(venvOf(home))
    if (options.pipx === true) fakePython(pipxOf(home))
    return home
  }

  const venvOf = (home: string): string => join(home, '.local', 'venvs', '1c-testpilot', 'bin', 'python')
  const pipxOf = (home: string): string => join(home, '.local', 'pipx', 'venvs', '1c-testpilot', 'bin', 'python')
  const run = (root: string, home: string, env: Record<string, string> = {}) =>
    resolveTestpilotPython(root, { env, home })

  it('ключ JSON-формы важнее TESTPILOT_PYTHON', () => {
    const root = base()
    const keyPy = fakePython(join(root, 'pythons', 'key-python'))
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'key-form', { key: keyPy })
    expect(run(tree, home, { [ENV]: envPy })).toEqual({
      python: keyPy,
      source: `.dsh/1c/contour.json: ${KEY}`,
      ok: true,
      reason: null,
    })
  })

  it('env без contour.json выбирается, источник TESTPILOT_PYTHON', () => {
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'env-no-contour')
    expect(run(tree, home, { [ENV]: envPy })).toEqual({
      python: envPy,
      source: ENV,
      ok: true,
      reason: null,
    })
  })

  it('пустой ключ уступает TESTPILOT_PYTHON', () => {
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'empty-key-env', { key: '' })
    expect(run(tree, home, { [ENV]: envPy })).toEqual({
      python: envPy,
      source: ENV,
      ok: true,
      reason: null,
    })
  })

  it('пустой ключ и пустая переменная — «не задано»', () => {
    const root = base()
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'empty-values', { key: '' })
    const got = run(tree, home, { [ENV]: '' })
    expect(got.ok).toBe(false)
    expect(got.source).toBe('не задано')
    expect(got.python).toBe(venvOf(home))
    expect(got.reason).toContain('scripts/install_testpilot.sh')
  })

  it('исчерпание источников: подсказка install_testpilot и стандартный venv', () => {
    const root = base()
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'exhausted')
    const got = run(tree, home)
    expect(got.ok).toBe(false)
    expect(got.python).toBe(venvOf(home))
    expect(got.source).toBe('не задано')
    expect(got.reason).toContain('scripts/install_testpilot.sh')
  })

  it('стандартный venv раньше pipx; пустой env не мешает', () => {
    const root = base()
    const home = makeHome(root, 'both', { venv: true, pipx: true })
    const tree = makeTree(root, 'std-both')
    const got = run(tree, home, { [ENV]: '' })
    expect(got.ok).toBe(true)
    expect(got.python).toBe(venvOf(home))
    expect(got.source).toBe('venv')
  })

  it('pipx подхватывается, когда стандартного venv нет', () => {
    const root = base()
    const home = makeHome(root, 'pipx-only', { pipx: true })
    const tree = makeTree(root, 'std-pipx')
    const got = run(tree, home)
    expect(got.ok).toBe(true)
    expect(got.python).toBe(pipxOf(home))
    expect(got.source).toBe('pipx')
  })

  it('стандартный venv выбран без ключа и env', () => {
    const root = base()
    const home = makeHome(root, 'venv-only', { venv: true })
    const tree = makeTree(root, 'std-venv')
    const got = run(tree, home)
    expect(got.ok).toBe(true)
    expect(got.python).toBe(venvOf(home))
    expect(got.source).toBe('venv')
  })

  it('неисполняемый стандартный venv не даёт ok — выбран pipx', () => {
    const root = base()
    const home = makeHome(root, 'noexec-venv', { pipx: true })
    noexecFile(venvOf(home))
    const tree = makeTree(root, 'std-noexec-venv')
    const got = run(tree, home)
    expect(got.ok).toBe(true)
    expect(got.python).toBe(pipxOf(home))
    expect(got.source).toBe('pipx')
  })

  it('неисполняемый единственный стандартный venv — отказ, кандидат venv', () => {
    const root = base()
    const home = makeHome(root, 'noexec-only')
    noexecFile(venvOf(home))
    const tree = makeTree(root, 'std-noexec-only')
    const got = run(tree, home)
    expect(got.ok).toBe(false)
    expect(got.python).toBe(venvOf(home))
    expect(got.source).toBe('не задано')
    expect(got.reason).toContain('scripts/install_testpilot.sh')
  })

  it('относительный путь ключа считается от корня дерева', () => {
    const root = base()
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'relative', { key: 'tools/rel-python' })
    const rel = fakePython(join(tree, 'tools', 'rel-python'))
    const got = run(tree, home)
    expect(got.ok).toBe(true)
    expect(got.python).toBe(rel)
  })

  it('~ в ключе раскрывается в домашний каталог', () => {
    const root = base()
    const home = makeHome(root, 'tilde')
    const tilde = fakePython(join(home, 'fake', 'py'))
    const tree = makeTree(root, 'tilde-key', { key: '~/fake/py' })
    const got = run(tree, home)
    expect(got.ok).toBe(true)
    expect(got.python).toBe(tilde)
    expect(got.source).toMatch(new RegExp(`${KEY}$`))
  })

  it('~/ в TESTPILOT_PYTHON раскрывается', () => {
    const root = base()
    const home = makeHome(root, 'tilde')
    const tilde = fakePython(join(home, 'fake', 'py'))
    const tree = makeTree(root, 'tilde-env')
    const got = run(tree, home, { [ENV]: '~/fake/py' })
    expect(got.ok).toBe(true)
    expect(got.python).toBe(tilde)
    expect(got.source).toBe(ENV)
  })

  it('~user не раскрывается — литерал от корня дерева', () => {
    const root = base()
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'tilde-user', { key: '~__no_such_user__/python' })
    const got = run(tree, home)
    expect(got.ok).toBe(false)
    expect(got.python).toBe(join(tree, '~__no_such_user__', 'python'))
  })

  it('по PATH интерпретатор не ищется', () => {
    const root = base()
    const pathBin = join(root, 'path-bin')
    fakePython(join(pathBin, 'python3'))
    fakePython(join(pathBin, 'python'))
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'no-path')
    const got = run(tree, home, { PATH: pathBin })
    expect(got.ok).toBe(false)
    expect(got.python).toBe(venvOf(home))
    expect(got.source).toBe('не задано')
    expect(got.reason).not.toContain(pathBin)
  })

  it('раскладка .dsh читается, когда .dsh/1c нет', () => {
    const root = base()
    const flatPy = fakePython(join(root, 'pythons', 'flat-python'))
    const home = makeHome(root, 'flat')
    const tree = makeTree(root, 'flat-layout', { key: flatPy, layout: '.dsh' })
    const got = run(tree, home)
    expect(got.ok).toBe(true)
    expect(got.python).toBe(flatPy)
    expect(got.source).toBe(`.dsh/contour.json: ${KEY}`)
  })

  it('.dsh/1c важнее .dsh при обеих раскладках', () => {
    const root = base()
    const flatPy = fakePython(join(root, 'pythons', 'flat-python'))
    const canonPy = fakePython(join(root, 'pythons', 'canon-python'))
    const home = makeHome(root, 'flat')
    const tree = makeTree(root, 'both-layouts', { key: canonPy })
    writeFileSync(join(tree, '.dsh', 'contour.json'), JSON.stringify({ '1c': { testpilot: { python: flatPy } } }))
    const got = run(tree, home)
    expect(got.ok).toBe(true)
    expect(got.python).toBe(canonPy)
    expect(got.source).toBe(`.dsh/1c/contour.json: ${KEY}`)
  })

  it('существующий нечитаемый .dsh/1c/contour.json не уступает .dsh', () => {
    const root = base()
    const flatPy = fakePython(join(root, 'pythons', 'flat-python'))
    const otherPy = fakePython(join(root, 'pythons', 'other-python'))
    const home = makeHome(root, 'flat')
    const tree = makeTree(root, 'unreadable-layout', { key: flatPy, layout: '.dsh' })
    const canon = join(tree, '.dsh', '1c', 'contour.json')
    mkdirSync(join(canon, '..'), { recursive: true })
    writeFileSync(canon, JSON.stringify({ '1c': { testpilot: { python: otherPy } } }))
    chmodSync(canon, 0o000)
    try {
      const got = run(tree, home)
      expect(got.ok).toBe(false)
      expect(got.reason).toContain('.dsh/1c/contour.json')
      expect(got.python).toBe(venvOf(home))
      expect(got.python).not.toBe(flatPy)
    } finally {
      chmodSync(canon, 0o644)
    }
  })

  it('несуществующий путь ключа — отказ с источником и путём, без env/venv', () => {
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'live-venv', { venv: true })
    const missing = join(root, 'missing', 'python')
    const tree = makeTree(root, 'key-missing', { key: missing })
    const got = run(tree, home, { [ENV]: envPy })
    expect(got.ok).toBe(false)
    expect(got.python).toBe(missing)
    expect(got.source).toBe(`.dsh/1c/contour.json: ${KEY}`)
    expect(got.reason).toContain(missing)
  })

  it('несуществующий TESTPILOT_PYTHON — отказ с путём, без подмены venv', () => {
    const root = base()
    const home = makeHome(root, 'live-venv', { venv: true })
    const missing = join(root, 'missing', 'python')
    const tree = makeTree(root, 'env-missing')
    const got = run(tree, home, { [ENV]: missing })
    expect(got.ok).toBe(false)
    expect(got.python).toBe(missing)
    expect(got.source).toBe(ENV)
    expect(got.reason).toContain(missing)
  })

  it('неисполняемый путь ключа — отказ с источником и путём', () => {
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'live-venv', { venv: true })
    const noexec = noexecFile(join(root, 'noexec', 'python'))
    const tree = makeTree(root, 'key-noexec', { key: noexec })
    const got = run(tree, home, { [ENV]: envPy })
    expect(got.ok).toBe(false)
    expect(got.python).toBe(noexec)
    expect(got.source).toBe(`.dsh/1c/contour.json: ${KEY}`)
    expect(got.reason).toContain('не исполняется')
  })

  it('неисполняемый TESTPILOT_PYTHON — отказ с источником', () => {
    const root = base()
    const home = makeHome(root, 'live-venv', { venv: true })
    const noexec = noexecFile(join(root, 'noexec', 'python'))
    const tree = makeTree(root, 'env-noexec')
    const got = run(tree, home, { [ENV]: noexec })
    expect(got.ok).toBe(false)
    expect(got.python).toBe(noexec)
    expect(got.source).toBe(ENV)
    expect(got.reason).toContain('не исполняется')
  })

  it('битый contour.json — отказ с именем файла, кандидат из env', () => {
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'live-venv', { venv: true })
    const tree = makeTree(root, 'broken-contour', { bytes: Buffer.from('{not json\n') })
    const got = run(tree, home, { [ENV]: envPy })
    expect(got.ok).toBe(false)
    expect(got.reason).toContain('.dsh/1c/contour.json')
    expect(got.python).toBe(envPy)
    expect(got.source).toBe(ENV)
  })

  it('битый contour.json без env — кандидат из стандартного venv', () => {
    const root = base()
    const home = makeHome(root, 'live-venv', { venv: true })
    const tree = makeTree(root, 'broken-contour-venv', { bytes: Buffer.from('{not json\n') })
    const got = run(tree, home)
    expect(got.ok).toBe(false)
    expect(got.reason).toContain('.dsh/1c/contour.json')
    expect(got.python).toBe(venvOf(home))
    expect(got.source).toBe('venv')
  })

  it('битый contour.json без остальных источников — кандидат venv и подсказка', () => {
    const root = base()
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'broken-contour-no-source', { bytes: Buffer.from('{not json\n') })
    const got = run(tree, home)
    expect(got.ok).toBe(false)
    expect(got.reason).toContain('.dsh/1c/contour.json')
    expect(got.python).toBe(venvOf(home))
    expect(got.source).toBe('не задано')
    expect(got.reason).toContain('scripts/install_testpilot.sh')
  })

  it('не-UTF8 contour.json — отказ с именем файла', () => {
    const root = base()
    const home = makeHome(root, 'empty')
    const tree = makeTree(root, 'non-utf8-contour', { bytes: Buffer.from([0x7b, 0xff, 0xfe]) })
    const got = run(tree, home)
    expect(got.ok).toBe(false)
    expect(got.reason).toContain('.dsh/1c/contour.json')
  })

  it('BOM в contour.json отвергается как в Python: не разобран (1:1)', () => {
    // python json.loads отвергает U+FEFF на позиции 0; TextDecoder по
    // умолчанию снял бы BOM и разобрал файл — исход разошёлся бы с Т1.
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'empty')
    const body = Buffer.from('{"1c":{"testpilot":{"python":"/tmp/x"}}}')
    const tree = makeTree(root, 'bom-contour', {
      bytes: Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), body]),
    })
    const got = run(tree, home, { [ENV]: envPy })
    expect(got).toEqual({
      python: envPy,
      source: ENV,
      ok: false,
      reason: '.dsh/1c/contour.json: не разобран (1:1)',
    })
  })

  it('позиция отказа разбора совпадает с Python', () => {
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'empty')
    const cases: ReadonlyArray<readonly [string, string]> = [
      ['', '1:1'],
      ['{"a": }', '1:7'],
      ['{"a": tru}', '1:7'],
      ['{"a": 1,}', '1:8'],
      ['{"a": "x', '1:7'],
      ['{"a":\n', '2:1'],
    ]
    for (const [index, [body, position]] of cases.entries()) {
      const tree = makeTree(root, `broken-position-${index}`, { bytes: Buffer.from(body) })
      const got = run(tree, home, { [ENV]: envPy })
      expect(got.reason).toBe(`.dsh/1c/contour.json: не разобран (${position})`)
      expect(got.python).toBe(envPy)
    }
  })

  it('ошибка stat — «путь не проверяется» с причиной, а не «не существует»', () => {
    // python Path.is_file пробрасывает OSError вне ENOENT/ENOTDIR/EBADF/ELOOP:
    // слишком длинное имя даёт «путь не проверяется: ...», как в Python.
    const root = base()
    const home = makeHome(root, 'empty')
    const tooLong = join(root, 'a'.repeat(300))
    const tree = makeTree(root, 'stat-error', { key: tooLong })
    const got = run(tree, home)
    expect(got.ok).toBe(false)
    expect(got.python).toBe(tooLong)
    expect(got.source).toBe(`.dsh/1c/contour.json: ${KEY}`)
    expect(got.reason).toContain('путь не проверяется')
  })

  it('нестроковый ключ — отказ с файлом и ключом, кандидат из env', () => {
    const root = base()
    const envPy = fakePython(join(root, 'pythons', 'env-python'))
    const home = makeHome(root, 'live-venv', { venv: true })
    const tree = makeTree(root, 'non-string-key', { key: 123 })
    const got = run(tree, home, { [ENV]: envPy })
    expect(got.ok).toBe(false)
    expect(got.reason).toContain('.dsh/1c/contour.json')
    expect(got.reason).toContain(KEY)
    expect(got.python).toBe(envPy)
    expect(got.source).toBe(ENV)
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
      const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
        try {
          return readFileSync(path, 'utf8')
        } catch {
          return null
        }
      })
      expect(reading.problems).toEqual([])
      expect(reading.share).toEqual({ kind: 'absent' })
      const decision = resolveDb(project(tree.root), reading, env.DSH_1C_STATE_DIR)
      const rows = mcpRows(project(tree.root), reading, { packageRoot: '/pkg', home: '/home/tester', env }, decision)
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

  it('1c-testpilot: выбранный Python в command, скрипт testpilot в args', () => {
    // spec: docs/plans/worktree-test-python.md, Г2 — MCP-запись запускается
    // выбранным интерпретатором с путём скрипта аргументом; shebang не
    // выбирает интерпретатор. Скрипт — DSH_1C_TESTPILOT или абсолютный путь
    // установки (~/.local/bin/1c-testpilot), не имя по PATH.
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
      const decision = resolveDb(project(tree.root), reading, env.DSH_1C_STATE_DIR)
      const rows = mcpRows(project(tree.root), reading, { packageRoot: '/pkg', home: '/home/tester', env }, decision)
      expect(rows[0]?.config.command).toBe('/home/tester/.local/venvs/1c-testpilot/bin/python')
      expect(rows[0]?.config.args).toEqual(['/home/tester/.local/bin/1c-testpilot'])
      const overridden = mcpRows(project(tree.root), reading, {
        packageRoot: '/pkg',
        home: '/home/tester',
        env: { ...env, DSH_1C_TESTPILOT: '/opt/testpilot/bin/1c-testpilot' },
      }, decision)
      expect(overridden[0]?.config.command).toBe('/home/tester/.local/venvs/1c-testpilot/bin/python')
      expect(overridden[0]?.config.args).toEqual(['/opt/testpilot/bin/1c-testpilot'])
    } finally {
      tree.cleanup()
    }
  })

  it('1c-testpilot: ключ contour.json задаёт command, args — скрипт testpilot', () => {
    const base = mkdtempSync(join(tmpdir(), 'dsh-1c-testpilot-row-'))
    try {
      const python = fakePython(join(base, 'custom', 'bin', 'python'))
      const script = '/opt/testpilot/bin/1c-testpilot'
      const tree = tempTree({
        '.dsh/1c/contour.json': JSON.stringify({ '1c': { testpilot: { python } } }),
      })
      try {
        const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
          try {
            return readFileSync(path, 'utf8')
          } catch {
            return null
          }
        })
        const stateDir = join(tree.root, 'state')
        const decision = resolveDb(project(tree.root), reading, stateDir)
        const rows = mcpRows(project(tree.root), reading, {
          packageRoot: '/pkg',
          home: '/home/tester',
          env: { DSH_1C_STATE_DIR: stateDir, DSH_1C_TESTPILOT: script },
        }, decision)
        expect(rows[0]?.config.command).toBe(python)
        expect(rows[0]?.config.args).toEqual([script])
        expect(rows[0]?.config.command).not.toBe(script)
      } finally {
        tree.cleanup()
      }
    } finally {
      rmSync(base, { recursive: true, force: true })
    }
  })

  it('1c-testpilot: отказ резолвера оставляет путь-кандидат ключа', () => {
    const base = mkdtempSync(join(tmpdir(), 'dsh-1c-testpilot-candidate-'))
    try {
      const home = join(base, 'home')
      mkdirSync(home, { recursive: true })
      const standard = fakePython(join(home, '.local', 'venvs', '1c-testpilot', 'bin', 'python'))
      const missing = join(base, 'missing', 'python')
      const tree = tempTree({
        '.dsh/1c/contour.json': JSON.stringify({ '1c': { testpilot: { python: missing } } }),
      })
      try {
        const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
          try {
            return readFileSync(path, 'utf8')
          } catch {
            return null
          }
        })
        const stateDir = join(tree.root, 'state')
        const decision = resolveDb(project(tree.root), reading, stateDir)
        const rows = mcpRows(project(tree.root), reading, {
          packageRoot: '/pkg',
          home,
          env: { DSH_1C_STATE_DIR: stateDir },
        }, decision)
        expect(rows.map((row) => row.config.serverName)).toContain('1c-testpilot')
        expect(rows[0]?.config.command).toBe(missing)
        expect(rows[0]?.config.command).not.toBe(standard)
        expect(rows[0]?.config.args).toEqual([join(home, '.local', 'bin', '1c-testpilot')])
      } finally {
        tree.cleanup()
      }
    } finally {
      rmSync(base, { recursive: true, force: true })
    }
  })

  it('1c-testpilot: без ключа command из TESTPILOT_PYTHON', () => {
    const base = mkdtempSync(join(tmpdir(), 'dsh-1c-testpilot-env-'))
    try {
      const python = fakePython(join(base, 'env-python'))
      const tree = tempTree({ '.dsh/1c/contour.json': '{}' })
      try {
        const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
          try {
            return readFileSync(path, 'utf8')
          } catch {
            return null
          }
        })
        const stateDir = join(tree.root, 'state')
        const decision = resolveDb(project(tree.root), reading, stateDir)
        const rows = mcpRows(project(tree.root), reading, {
          packageRoot: '/pkg',
          home: '/home/tester',
          env: { DSH_1C_STATE_DIR: stateDir, TESTPILOT_PYTHON: python },
        }, decision)
        expect(rows[0]?.config.command).toBe(python)
        expect(rows[0]?.config.args).toEqual(['/home/tester/.local/bin/1c-testpilot'])
      } finally {
        tree.cleanup()
      }
    } finally {
      rmSync(base, { recursive: true, force: true })
    }
  })

  it('1c-testpilot: раскладка .dsh читает ключ, когда .dsh/1c/contour.json нет', () => {
    const base = mkdtempSync(join(tmpdir(), 'dsh-1c-testpilot-flat-'))
    try {
      const python = fakePython(join(base, 'flat-python'))
      const tree = tempTree({
        '.dsh/contour.json': JSON.stringify({ '1c': { testpilot: { python } } }),
      })
      try {
        const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
          try {
            return readFileSync(path, 'utf8')
          } catch {
            return null
          }
        })
        const stateDir = join(tree.root, 'state')
        const decision = resolveDb(project(tree.root), reading, stateDir)
        const rows = mcpRows(project(tree.root), reading, { packageRoot: '/pkg', home: '/home/tester', env: { DSH_1C_STATE_DIR: stateDir } }, decision)
        expect(rows[0]?.config.command).toBe(python)
        expect(rows[0]?.config.args).toEqual(['/home/tester/.local/bin/1c-testpilot'])
      } finally {
        tree.cleanup()
      }
    } finally {
      rmSync(base, { recursive: true, force: true })
    }
  })

  it('1c-testpilot: без ключа и env command — стандартный venv', () => {
    const base = mkdtempSync(join(tmpdir(), 'dsh-1c-testpilot-std-'))
    try {
      const home = join(base, 'home')
      const python = fakePython(join(home, '.local', 'venvs', '1c-testpilot', 'bin', 'python'))
      const tree = tempTree({})
      try {
        const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
          try {
            return readFileSync(path, 'utf8')
          } catch {
            return null
          }
        })
        const stateDir = join(tree.root, 'state')
        const decision = resolveDb(project(tree.root), reading, stateDir)
        const rows = mcpRows(project(tree.root), reading, {
          packageRoot: '/pkg',
          home,
          env: { DSH_1C_STATE_DIR: stateDir },
        }, decision)
        expect(rows[0]?.config.command).toBe(python)
        expect(rows[0]?.config.args).toEqual([join(home, '.local', 'bin', '1c-testpilot')])
      } finally {
        tree.cleanup()
      }
    } finally {
      rmSync(base, { recursive: true, force: true })
    }
  })

  it('helper testpilot: form_details включён, TC1C_CODE_EPF — только из окружения хоста', () => {
    // spec: docs/plans/unica-018-dsh-030.md, Г9 — доставка testpilot 1.10
    // открывает helper; tickets/unica-018-dsh-030/03-testpilot-110-helper.md, К3.3:
    // form_details включён, TC1C_CODE_EPF пробрасывается из окружения хоста,
    // CODE_EXECUTION/QUERY_EXECUTION/METADATA/FUNCTIONS остаются false.
    const tree = tempTree({ '.dsh/1c/contour.json': '{}' })
    try {
      const reading = readProject(join(tree.root, '.dsh', '1c'), (path) => {
        try {
          return readFileSync(path, 'utf8')
        } catch {
          return null
        }
      })
      const stateDir = join(tree.root, 'state')
      const decision = resolveDb(project(tree.root), reading, stateDir)
      const env = { DSH_1C_STATE_DIR: stateDir }
      const withEpf = mcpRows(project(tree.root), reading, {
        packageRoot: '/pkg',
        home: '/home/tester',
        env: { ...env, TC1C_CODE_EPF: '/opt/testpilot/Testpilot.epf' },
      }, decision)
      expect(withEpf[0]?.config.env?.['TC1C_CODE_EPF']).toBe('/opt/testpilot/Testpilot.epf')
      const withoutEpf = mcpRows(project(tree.root), reading, {
        packageRoot: '/pkg',
        home: '/home/tester',
        env,
      }, decision)
      expect(withoutEpf[0]?.config.env?.['TC1C_CODE_EPF']).toBeUndefined()
      const flags = ['TC1C_CODE_EXECUTION', 'TC1C_QUERY_EXECUTION', 'TC1C_METADATA', 'TC1C_FUNCTIONS']
      for (const rows of [withEpf, withoutEpf]) {
        expect(rows[0]?.config.env?.['TC1C_FORM_DETAILS']).toBe('true')
        for (const flag of flags) expect(rows[0]?.config.env?.[flag]).toBe('false')
      }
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

/**
 * Резолв строк базы на агента: own → share → desired → skip.
 *
 * spec: docs/plans/tree-base-isolation.md, «Модель» (резолв 1–4),
 * «Готово» 4: свой верифицированный факт сильнее шаринга; share даёт url
 * владельца; основное дерево без факта — желаемый url при свободном/своём
 * порте; ворктри без своего стенда, чужой живой порт и битый `db-share` —
 * skip с названной причиной.
 * invariant: битый вход не угадывается; skip называет причину, а не
 * подставляет желаемый url.
 * Ожидаемые значения — realpath фикстур, url из их конфигов и записи
 * реестра, записанные тестом (не вычисленные реализацией).
 */
describe('resolveDb: own/share/desired/skip', () => {
  const desired = 'http://127.0.0.1:6100/mcp'
  const fact = 'http://127.0.0.1:6101/mcp'
  const contour = { '1c_db': { url: desired } }
  const fixtures: Array<{ cleanup: () => void }> = []
  const states: Array<{ cleanup: () => void }> = []

  /** 1С-проект-фикстура: маркер проекта, опционально .git-файл ворктри. */
  function fixture(options: {
    readonly marker?: boolean
    readonly worktree?: boolean
    readonly contour?: Readonly<Record<string, unknown>>
    readonly local?: Readonly<Record<string, unknown>>
    readonly share?: string
  } = {}): { root: string; cleanup: () => void } {
    const files: Record<string, string> = {}
    if (options.marker !== false) files['v8project.yaml'] = 'workPath: src\n'
    if (options.contour !== undefined) files['.dsh/1c/contour.json'] = JSON.stringify(options.contour)
    if (options.local !== undefined) files['.dsh/1c/contour.local.json'] = JSON.stringify(options.local)
    if (options.share !== undefined) files['.dsh/1c/db-share'] = options.share
    if (options.worktree === true) files['.git'] = 'gitdir: /nonexistent\n'
    const created = tempTree(files)
    fixtures.push(created)
    return created
  }

  /** Записать слой факта после создания фикстуры (root известен). */
  function writeLocal(root: string, layer: Readonly<Record<string, unknown>>): void {
    const dir = join(root, '.dsh', '1c')
    mkdirSync(dir, { recursive: true })
    writeFileSync(join(dir, 'contour.local.json'), JSON.stringify(layer))
  }

  /** Каталог состояния с записями реестра портов. */
  function state(records: Record<string, unknown> = {}): { path: string; cleanup: () => void } {
    const path = mkdtempSync(join(tmpdir(), 'dsh-1c-delivery-state-'))
    mkdirSync(join(path, 'proxies'), { recursive: true })
    for (const [port, record] of Object.entries(records)) {
      writeFileSync(join(path, 'proxies', `${port}.json`), JSON.stringify(record))
    }
    const created = { path, cleanup: () => rmSync(path, { recursive: true, force: true }) }
    states.push(created)
    return created
  }

  /** Запись реестра: treeKey считается тестом по sha1(realpath), не реализацией. */
  function record(root: string, pid: number, url: string): Record<string, unknown> {
    const real = realpathSync(root)
    const treeKey = createHash('sha1').update(real, 'utf8').digest('hex').slice(0, 8)
    return { root: real, treeKey, pid, url }
  }

  /** Доставка фикстуры: проект читается с диска, состояние подменено. */
  function plan(root: string, stateDir: string) {
    return planDelivery(project(root), {
      root: '/pkg',
      home: '/home/tester',
      env: { DSH_1C_STATE_DIR: stateDir },
    })
  }

  /** Решение-пропуск: тест читает причину и владельца без сужения union. */
  interface SkipView {
    readonly kind: 'skip'
    readonly cause: string
    readonly url: string
    readonly port: number | null
    readonly portOwner: string | null
    readonly owner: string | null
    readonly reason: string
  }

  function skipView(delivery: { readonly db: unknown }): SkipView {
    return delivery.db as SkipView
  }

  afterEach(() => {
    for (const item of fixtures.splice(0)) item.cleanup()
    for (const item of states.splice(0)) item.cleanup()
  })

  it('own: свой факт и свободный порт — фактический url', () => {
    const own = fixture({ contour })
    writeLocal(own.root, { '1c_db': { url: fact, desired_url: desired, root: realpathSync(own.root) } })
    const registry = state()
    const delivery = plan(own.root, registry.path)
    expect(delivery.db).toMatchObject({ kind: 'own', url: fact, desired })
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-testpilot', '1c-db', '1c-kd'])
    expect(delivery.mcp[1]?.config.url).toBe(fact)
  })

  it('own при db-share: свой url побеждает шаринг', () => {
    const ownerDesired = 'http://127.0.0.1:6200/mcp'
    const owner = fixture({ contour: { '1c_db': { url: ownerDesired } } })
    const own = fixture({ worktree: true, contour, share: `${realpathSync(owner.root)}\n` })
    writeLocal(own.root, { '1c_db': { url: fact, desired_url: desired, root: realpathSync(own.root) } })
    const registry = state()
    const delivery = plan(own.root, registry.path)
    expect(delivery.db).toMatchObject({ kind: 'own', url: fact })
    expect(delivery.mcp[1]?.config.url).toBe(fact)
  })

  it('share: url владельца по его верифицированному факту', () => {
    const ownerDesired = 'http://127.0.0.1:6200/mcp'
    const ownerFact = 'http://127.0.0.1:6201/mcp'
    const owner = fixture({ contour: { '1c_db': { url: ownerDesired } } })
    writeLocal(owner.root, {
      '1c_db': { url: ownerFact, desired_url: ownerDesired, root: realpathSync(owner.root) },
    })
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    expect(delivery.db).toMatchObject({ kind: 'share', url: ownerFact, owner: realpathSync(owner.root) })
    expect(delivery.mcp[1]?.config.url).toBe(ownerFact)
  })

  it('share: владелец без факта — его желаемый url', () => {
    const ownerDesired = 'http://127.0.0.1:6200/mcp'
    const owner = fixture({ contour: { '1c_db': { url: ownerDesired } } })
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    expect(delivery.db).toMatchObject({ kind: 'share', url: ownerDesired, owner: realpathSync(owner.root) })
    expect(delivery.mcp[1]?.config.url).toBe(ownerDesired)
  })

  it('владелец-ворктри без действительного факта — пропуск `share-broken`', () => {
    // spec: docs/plans/worktree-db-url.md, Г1 — владелец db-share-ворктри
    // без действительного факта не годен: пропуск с причиной share-broken.
    const ownerDesired = 'http://127.0.0.1:6200/mcp'
    const owner = fixture({ worktree: true, contour: { '1c_db': { url: ownerDesired } } })
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({
      kind: 'skip',
      cause: 'share-broken',
      owner: realpathSync(owner.root),
    })
    expect(db.reason).toContain('владелец-ворктри')
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-kd'])
  })

  it('share: владелец-ворктри с действительным фактом — его факт', () => {
    // spec: docs/plans/worktree-db-url.md, Г1 — владелец db-share-ворктри с
    // действительным фактом годен: адрес — его факт.
    const ownerDesired = 'http://127.0.0.1:6200/mcp'
    const ownerFact = 'http://127.0.0.1:6201/mcp'
    const owner = fixture({ worktree: true, contour: { '1c_db': { url: ownerDesired } } })
    writeLocal(owner.root, {
      '1c_db': { url: ownerFact, desired_url: ownerDesired, root: realpathSync(owner.root) },
    })
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    expect(delivery.db).toMatchObject({ kind: 'share', url: ownerFact, owner: realpathSync(owner.root) })
    expect(delivery.mcp[1]?.config.url).toBe(ownerFact)
  })

  it('share: чужой local ворктри не мешает явному шарингу', () => {
    const ownerFact = 'http://127.0.0.1:6201/mcp'
    const owner = fixture({ contour: { '1c_db': { url: 'http://127.0.0.1:6200/mcp' } } })
    writeLocal(owner.root, {
      '1c_db': { url: ownerFact, desired_url: 'http://127.0.0.1:6200/mcp', root: realpathSync(owner.root) },
    })
    const foreign = fixture({})
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    writeLocal(share.root, {
      '1c_db': { url: fact, desired_url: desired, root: realpathSync(foreign.root) },
    })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    expect(delivery.db).toMatchObject({ kind: 'share', url: ownerFact, owner: realpathSync(owner.root) })
  })

  it('share раньше port-foreign: занятый свой порт не отменяет валидный шаринг', () => {
    const foreign = fixture({})
    const owner = fixture({ contour: { '1c_db': { url: 'http://127.0.0.1:6200/mcp' } } })
    const share = fixture({ worktree: true, contour, share: `${realpathSync(owner.root)}\n` })
    const registry = state({ '6100': record(foreign.root, process.pid, desired) })
    const delivery = plan(share.root, registry.path)
    expect(delivery.db).toMatchObject({
      kind: 'share',
      url: 'http://127.0.0.1:6200/mcp',
      owner: realpathSync(owner.root),
    })
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-testpilot', '1c-db', '1c-kd'])
  })

  it('desired: основное дерево без факта и свободный порт', () => {
    const main = fixture({ contour })
    const registry = state()
    const delivery = plan(main.root, registry.path)
    expect(delivery.db).toEqual({ kind: 'desired', url: desired })
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-testpilot', '1c-db', '1c-kd'])
  })

  it('desired: чужой local в основном дереве не становится фактом', () => {
    const foreign = fixture({})
    const main = fixture({ contour })
    writeLocal(main.root, {
      '1c_db': { url: fact, desired_url: desired, root: realpathSync(foreign.root) },
    })
    const registry = state()
    const delivery = plan(main.root, registry.path)
    expect(delivery.db).toEqual({ kind: 'desired', url: desired })
  })

  it('desired: реестр называет это же дерево — свой порт, монтаж идёт', () => {
    const main = fixture({ contour })
    const registry = state({ '6100': record(main.root, process.pid, desired) })
    const delivery = plan(main.root, registry.path)
    expect(delivery.db).toEqual({ kind: 'desired', url: desired })
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-testpilot', '1c-db', '1c-kd'])
  })

  it('own: свой факт и свой порт в реестре', () => {
    const own = fixture({ worktree: true, contour })
    writeLocal(own.root, { '1c_db': { url: fact, desired_url: desired, root: realpathSync(own.root) } })
    const registry = state({ '6101': record(own.root, process.pid, fact) })
    const delivery = plan(own.root, registry.path)
    expect(delivery.db).toMatchObject({ kind: 'own', url: fact, desired })
  })

  it('skip: ворктри без своего факта и без share', () => {
    const own = fixture({ worktree: true, contour })
    const registry = state()
    const delivery = plan(own.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({
      kind: 'skip',
      cause: 'no-stand',
      url: desired,
      port: 6100,
      portOwner: null,
      owner: null,
    })
    expect(db.reason).toMatch(/ворктри/)
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-kd'])
  })

  it('skip: порт занят живым чужим деревом — строк базы нет', () => {
    const foreign = fixture({})
    const own = fixture({ worktree: true, contour })
    const registry = state({ '6100': record(foreign.root, process.pid, desired) })
    const delivery = plan(own.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({
      kind: 'skip',
      cause: 'port-foreign',
      url: desired,
      port: 6100,
      portOwner: realpathSync(foreign.root),
      owner: realpathSync(foreign.root),
    })
    expect(db.reason).toContain(realpathSync(foreign.root))
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-kd'])
  })

  it('skip: основное дерево не монтирует желаемый url чужого порта', () => {
    const foreign = fixture({})
    const main = fixture({ contour })
    const registry = state({ '6100': record(foreign.root, process.pid, desired) })
    const delivery = plan(main.root, registry.path)
    expect(skipView(delivery)).toMatchObject({
      kind: 'skip',
      cause: 'port-foreign',
      url: desired,
      port: 6100,
      owner: realpathSync(foreign.root),
    })
  })

  it('skip: свой факт на порту, занятом живым чужим деревом', () => {
    const foreign = fixture({})
    const own = fixture({ worktree: true, contour })
    writeLocal(own.root, { '1c_db': { url: fact, desired_url: desired, root: realpathSync(own.root) } })
    const registry = state({ '6101': record(foreign.root, process.pid, fact) })
    const delivery = plan(own.root, registry.path)
    expect(skipView(delivery)).toMatchObject({
      kind: 'skip',
      cause: 'port-foreign',
      url: fact,
      port: 6101,
      portOwner: realpathSync(foreign.root),
      owner: realpathSync(foreign.root),
    })
  })

  it('skip: db-share из нескольких строк', () => {
    const owner = fixture({})
    const other = fixture({})
    const share = fixture({
      worktree: true,
      share: `${realpathSync(owner.root)}\n${realpathSync(other.root)}\n`,
    })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({ kind: 'skip', cause: 'share-broken' })
    expect(db.reason).toMatch(/одна строка/)
  })

  it('skip: db-share относительным путём', () => {
    const share = fixture({ worktree: true, share: '../owner\n' })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({ kind: 'skip', cause: 'share-broken' })
    expect(db.reason).toMatch(/абсолютная/)
  })

  it('skip: local владельца шаринга принадлежит чужому дереву', () => {
    const foreign = fixture({})
    const owner = fixture({ contour: { '1c_db': { url: 'http://127.0.0.1:6200/mcp' } } })
    writeLocal(owner.root, {
      '1c_db': {
        url: 'http://127.0.0.1:6201/mcp',
        desired_url: 'http://127.0.0.1:6200/mcp',
        root: realpathSync(foreign.root),
      },
    })
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({
      kind: 'skip',
      cause: 'share-broken',
      owner: realpathSync(foreign.root),
    })
    expect(db.reason).toContain(realpathSync(foreign.root))
  })

  it('skip: порт владельца шаринга занят третьим живым деревом', () => {
    const third = fixture({})
    const owner = fixture({ contour: { '1c_db': { url: 'http://127.0.0.1:6200/mcp' } } })
    writeLocal(owner.root, {
      '1c_db': {
        url: 'http://127.0.0.1:6201/mcp',
        desired_url: 'http://127.0.0.1:6200/mcp',
        root: realpathSync(owner.root),
      },
    })
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    const registry = state({ '6201': record(third.root, process.pid, 'http://127.0.0.1:6201/mcp') })
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({
      kind: 'skip',
      cause: 'share-broken',
      url: 'http://127.0.0.1:6201/mcp',
      port: 6201,
      portOwner: realpathSync(third.root),
      owner: realpathSync(third.root),
    })
    expect(db.reason).toContain('порт владельца')
  })

  it('skip: db-share на несуществующего владельца', () => {
    const parent = fixture({})
    const missing = join(realpathSync(parent.root), 'missing-owner')
    const share = fixture({ worktree: true, share: `${missing}\n` })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({ kind: 'skip', cause: 'share-broken', owner: missing })
    expect(db.reason).toMatch(/не существует/)
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-kd'])
  })

  it('skip: db-share на каталог, который не проект 1С', () => {
    const owner = fixture({ marker: false })
    const share = fixture({ worktree: true, share: `${realpathSync(owner.root)}\n` })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({ kind: 'skip', cause: 'share-broken', owner: realpathSync(owner.root) })
    expect(db.reason).toMatch(/не проект/)
  })

  it('skip: пустой db-share', () => {
    const share = fixture({ worktree: true, share: '' })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({ kind: 'skip', cause: 'share-broken' })
    expect(db.reason).toMatch(/пустой/)
  })

  it('skip: db-share — каталог вместо файла (нечитаемый вход)', () => {
    const share = fixture({ worktree: true, contour })
    mkdirSync(join(share.root, '.dsh', '1c', 'db-share'), { recursive: true })
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({ kind: 'skip', cause: 'share-broken' })
    expect(db.reason).toMatch(/не читается/)
  })

  it('skip: db-share указывает на само дерево', () => {
    const share = fixture({ worktree: true, contour })
    const dir = join(share.root, '.dsh', '1c')
    mkdirSync(dir, { recursive: true })
    writeFileSync(join(dir, 'db-share'), `${realpathSync(share.root)}\n`)
    const registry = state()
    const delivery = plan(share.root, registry.path)
    const db = skipView(delivery)
    expect(db).toMatchObject({
      kind: 'skip',
      cause: 'share-broken',
      owner: realpathSync(share.root),
    })
    expect(db.reason).toMatch(/само дерево/)
  })

  it('skip: foreign-факт у ворктри без share', () => {
    const foreign = fixture({})
    const own = fixture({ worktree: true, contour })
    writeLocal(own.root, {
      '1c_db': { url: fact, desired_url: desired, root: realpathSync(foreign.root) },
    })
    const registry = state()
    const delivery = plan(own.root, registry.path)
    expect(skipView(delivery)).toMatchObject({
      kind: 'skip',
      cause: 'foreign-local',
      url: desired,
      port: 6100,
      portOwner: null,
      owner: realpathSync(foreign.root),
    })
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-kd'])
  })

  it('skip: ключ интерпретатора не монтирует 1c-testpilot при пропуске стенда', () => {
    // spec: docs/plans/worktree-test-python.md, Г2 — правило stand-skip не
    // отменяется выбором интерпретатора: строка 1c-testpilot не монтируется.
    const own = fixture({
      worktree: true,
      contour: {
        '1c_db': { url: desired },
        '1c': { testpilot: { python: 'tools/python' } },
      },
    })
    fakePython(join(own.root, 'tools', 'python'))
    const registry = state()
    const delivery = plan(own.root, registry.path)
    expect(skipView(delivery)).toMatchObject({ kind: 'skip', cause: 'no-stand' })
    expect(delivery.mcp.map((row) => row.config.serverName)).toEqual(['1c-kd'])
    expect(delivery.mcp.some((row) => row.config.command !== undefined)).toBe(false)
  })
})
