/**
 * Гейты T3: раскладка `.dsh`, поверхность из `contour.json`, чистые разборы.
 *
 * Паритет-корпус (векторы) — отдельный набор (`tests/parity/gates.spec.ts`).
 * Здесь то, чего у эталона нет или что он проверял только на legacy-раскладке:
 * приоритет `.dsh`, override поверхности, порт чекера стиля.
 *
 * invariant: канон `.dsh/1c` читается первым, промежуточная `.dsh` — второй.
 * @module tests/unit/gates-t3.spec
 */

import { rmSync, symlinkSync } from 'node:fs'

import { describe, expect, it } from 'vitest'

import type { GateCall } from '../../src/contract.js'
import { checkBsl, checkRights, evaluatePost as modulePost, escalationSkips } from '../../src/gates/bsl-module.js'
import { evaluatePost as evaluateStylePlan } from '../../src/gates/bsl-style.js'
import { connectionOf } from '../../src/gates/mcp.js'
import { contourOf, evaluatePre as mcpPre, profileConnection } from '../../src/gates/mcp.js'
import { docsResultIsMeaningful } from '../../src/gates/doc.js'
import { resolveProject } from '../../src/paths.js'
import { createGateState } from '../../src/state.js'
import { createStyleChecker } from '../../src/style-checker.js'
import { createFixture } from '../helpers/fixture.js'

/** Состояние гейта на фикстуре. */
function stateOf(fixture: { stateDir: string }) {
  const store = new Map<string, unknown>()
  return createGateState({
    sessionId: 's1',
    stateDir: fixture.stateDir,
    memory: {
      get: <T>(key: string): T | undefined => store.get(key) as T | undefined,
      set: (key: string, value: unknown): void => {
        store.set(key, value)
      },
    },
  })
}

// spec: agent-display-sandbox T2 — критерий 3 (эффективный desktop)
describe('mcp: видимый desktop (T2)', () => {
  const launch = (args: Record<string, unknown>): GateCall => ({
    tool: 'mcp__1c-testpilot__tc_session',
    args,
    cwd: '',
  })

  it('профиль без desktop: isolated — deny visible-desktop', () => {
    const fixture = createFixture({
      write: { 'tree/.dsh/1c/testpilot/profiles.yaml': 'profiles:\n  main:\n    base: db\n' },
    })
    const call = launch({ action: 'launch_client', profile: 'main' })
    const decision = mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))
    expect(decision).toMatchObject({ kind: 'deny', code: 'visible-desktop' })
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('явный desktop=default перекрывает isolated профиля', () => {
    const fixture = createFixture({
      write: {
        'tree/.dsh/1c/testpilot/profiles.yaml':
          'profiles:\n  main:\n    base: db\n    desktop: isolated\n',
      },
    })
    const call = launch({ action: 'launch_client', profile: 'main', desktop: 'default' })
    const decision = mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))
    expect(decision).toMatchObject({ kind: 'deny', code: 'visible-desktop' })
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('имя профиля не найдено — deny', () => {
    const fixture = createFixture({
      write: { 'tree/.dsh/1c/testpilot/profiles.yaml': 'profiles:\n  main:\n    base: db\n' },
    })
    const call = launch({ action: 'launch_client', profile: 'other' })
    const decision = mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))
    expect(decision).toMatchObject({ kind: 'deny', code: 'visible-desktop' })
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('профиль isolated — allow', () => {
    const fixture = createFixture({
      write: {
        'tree/.dsh/1c/testpilot/profiles.yaml':
          'profiles:\n  main:\n    base: db\n    desktop: isolated\n',
      },
    })
    const call = launch({ action: 'launch_client', profile: 'main' })
    const decision = mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))
    expect(decision).toMatchObject({ kind: 'allow' })
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('connect не проверяет desktop', () => {
    const fixture = createFixture()
    const call = launch({ action: 'connect', port: 48010 })
    const decision = mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))
    expect(decision).toMatchObject({ kind: 'allow' })
    rmSync(fixture.root, { recursive: true, force: true })
  })
})

describe('mcp: раскладка и поверхность', () => {
  it('признак контура читается из .dsh/contour', () => {
    const fixture = createFixture({ write: { 'tree/.dsh/contour': 'test\n' } })
    expect(contourOf(resolveProject(fixture.tree)).kind).toBe('test')
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('.dsh/1c/contour перекрывает промежуточную .dsh/contour', () => {
    const fixture = createFixture({
      write: { 'tree/.dsh/contour': 'test\n', 'tree/.dsh/1c/contour': 'prod\n' },
    })
    expect(contourOf(resolveProject(fixture.tree)).kind).toBe('prod')
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('allowlist в .dsh разрешает инструмент', () => {
    const fixture = createFixture({ write: { 'tree/.dsh/mcp-write-allow.txt': 'execute_code\n' } })
    const call: GateCall = { tool: 'mcp__1c-db__execute_code', args: { query: 'x' }, cwd: fixture.tree }
    expect(mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))).toMatchObject({ kind: 'allow' })
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('override опасных инструментов из contour.json дополняет список', () => {
    const fixture = createFixture({
      contour: { mcp_gate: { dangerous: { '1c-testpilot': ['tc_danger'] } } },
    })
    const call: GateCall = { tool: 'mcp__1c-testpilot__tc_danger', args: {}, cwd: fixture.tree }
    expect(mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))).toMatchObject({
      kind: 'deny',
      code: 'mcp-unsafe',
    })
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('совместимый сценарий Testpilot — опасный инструмент по умолчанию', () => {
    const fixture = createFixture()
    const call: GateCall = {
      tool: 'mcp__1c-testpilot__tc_run_compatible_scenario',
      args: { framework: 'vanessa', path: 'tests/a.feature' },
      cwd: fixture.tree,
    }
    expect(mcpPre(call, resolveProject(fixture.tree), stateOf(fixture))).toMatchObject({
      kind: 'deny',
      code: 'mcp-unsafe',
    })
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('серверный профиль в строку подключения не разрешается', () => {
    const fixture = createFixture({
      write: {
        'tree/.dsh/testpilot/profiles.yaml': 'profiles:\n  main:\n    base: db\n    server: true\n  file:\n    base: $TMP/tree/db\n',
      },
    })
    const project = resolveProject(fixture.tree)
    expect(profileConnection(project, 'main')).toBeNull()
    expect(profileConnection(project, 'file')).toBe(`File=${fixture.tree}/db`)
    rmSync(fixture.root, { recursive: true, force: true })
  })
})

describe('module: разборы', () => {
  it('директивы ловятся и вне изменённых строк, комментарии — нет', () => {
    const rel = 'src/cf/CommonModules/Общий/Ext/Module.bsl'
    const text = '// &НаКлиенте\n&НаСервере\nПроцедура А()\nКонецПроцедуры\n'
    expect(checkBsl(rel, text, null)).toMatchObject([
      { line: 2, rule: 'directive-in-common-module', hot: true },
    ])
  })

  it('Перем внутри метода не считается модульной переменной', () => {
    const rel = 'src/cf/CommonModules/Общий/Ext/Module.bsl'
    const text = 'Процедура А()\n\tПерем Локальная;\nКонецПроцедуры\n'
    expect(checkBsl(rel, text, null)).toEqual([])
  })

  it('носитель без правил (не модуль и не роль) не проверяется', () => {
    expect(checkBsl('src/cf/CommonModules/Общий/Ext/Help.xml', '&НаКлиенте\n', null)).toEqual([])
  })

  it('права на запретный класс ловятся только при value=true', () => {
    const rights = (value: string, name: string) =>
      `<Rights><object><name>${name}</name><right><name>Read</name><value>${value}</value></right></object></Rights>`
    expect(checkRights(rights('true', 'Enum.Статус'))).toEqual(['Enum.Статус'])
    expect(checkRights(rights('false', 'Enum.Статус'))).toEqual([])
    expect(checkRights(rights('true', 'Document.Заказ'))).toEqual([])
  })

  it('эскалация читается из .dsh первой', () => {
    const fixture = createFixture({
      write: {
        'tree/.dsh/bsl-module-gate-escalations.txt': 'directive-in-common-module:старое\n',
        'tree/.dsh/1c/bsl-module-gate-escalations.txt': 'directive-in-common-module:новое\n',
      },
    })
    const skips = escalationSkips(resolveProject(fixture.tree))
    expect(skips).toEqual([['directive-in-common-module', 'новое']])
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('эскалация снимает блок и оставляет заметку', () => {
    const fixture = createFixture({
      write: {
        'tree/src/cf/CommonModules/Общий/Ext/Module.bsl': '&НаКлиенте\nПроцедура А()\nКонецПроцедуры\n',
        'tree/.dsh/bsl-module-gate-escalations.txt': 'CommonModules/Общий\n',
      },
    })
    const call: GateCall = {
      tool: 'write',
      args: { file_path: 'src/cf/CommonModules/Общий/Ext/Module.bsl', content: '' },
      cwd: fixture.tree,
    }
    const decision = modulePost(
      { call, isError: false, denied: false, resultText: '' },
      resolveProject(fixture.tree),
      stateOf(fixture),
    )
    expect(decision.kind).toBe('accept')
    if (decision.kind === 'accept') expect(decision.notice).toContain('вне твоей правки')
    rmSync(fixture.root, { recursive: true, force: true })
  })
})

describe('сверка: осмысленность ответа', () => {
  it('пустой ответ и отказ провайдера сверкой не считаются', () => {
    expect(docsResultIsMeaningful('')).toBe(false)
    expect(docsResultIsMeaningful('{"hits":[]}')).toBe(false)
    expect(docsResultIsMeaningful('{"code":"unsupported_source"}')).toBe(false)
    expect(docsResultIsMeaningful('{"status":"working"}')).toBe(false)
  })

  it('содержательный ответ считается сверкой', () => {
    expect(docsResultIsMeaningful('{"sections":[{"status":"ok","hits":[{"title":"x"}]}]}')).toBe(true)
    expect(docsResultIsMeaningful('{"items":[{"name":"x"}]}')).toBe(true)
  })
})

describe('порт чекера стиля', () => {
  it('движок из 1C_STYLE_ENGINE вызывается с подкомандой check', async () => {
    const fixture = createFixture()
    const stub = new URL('../helpers/fake-style-engine.mjs', import.meta.url).pathname
    const checker = createStyleChecker({ env: { ...process.env, '1C_STYLE_ENGINE': stub } })
    const rel = 'src/cf/CommonModules/M.bsl'
    const file = `${fixture.tree}/${rel}`
    const { writeFileSync } = await import('node:fs')
    writeFileSync(file, 'Плохо();\n', 'utf8')
    const report = await checker.run([rel], fixture.tree)
    expect(report).toContain('[BSL-STYLE]')
    const clean = await checker.run(['src/cf/CommonModules/Clean.bsl'], fixture.tree)
    expect(clean).toBe('')
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('фрагмент проверяется отдельным файлом и подписан «фрагмент»', async () => {
    const fixture = createFixture()
    const stub = new URL('../helpers/fake-style-engine.mjs', import.meta.url).pathname
    const checker = createStyleChecker({ env: { ...process.env, '1C_STYLE_ENGINE': stub } })
    const report = await checker.snippet(['Плохо();'], fixture.tree)
    expect(report).toContain('фрагмент:')
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('без движка порт молчит', async () => {
    const fixture = createFixture()
    const checker = createStyleChecker({ env: { PATH: '/nonexistent' } })
    expect(await checker.run(['src/cf/M.bsl'], fixture.tree)).toBeNull()
    rmSync(fixture.root, { recursive: true, force: true })
  })
})

describe('правки ревью-панели', () => {
  it('относительный base профиля считается от каталога фактического файла', () => {
    // Промежуточная раскладка: profiles.yaml лежит в .dsh, значит и base — оттуда.
    const fixture = createFixture({
      write: { 'tree/.dsh/testpilot/profiles.yaml': 'profiles:\n  main:\n    base: db\n' },
    })
    const project = resolveProject(fixture.tree)
    expect(profileConnection(project, 'main')).toBe(`File=${fixture.tree}/.dsh/testpilot/db`)
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('символическая ссылка в base снимается из строки подключения', async () => {
    const { symlinkSync } = await import('node:fs')
    const fixture = createFixture({ mkdir: ['tree/real-db'] })
    symlinkSync(`${fixture.tree}/real-db`, `${fixture.tree}/link-db`)
    const call: GateCall = {
      tool: 'mcp__1c-testpilot__tc_session',
      args: { action: 'launch_client', base: 'link-db' },
      cwd: fixture.tree,
    }
    expect(connectionOf(call, resolveProject(fixture.tree))).toBe(`File=${fixture.tree}/real-db`)
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('движок стиля получает подкоманду check один раз', async () => {
    const { chmodSync, writeFileSync, readFileSync } = await import('node:fs')
    const fixture = createFixture()
    const recorder = `${fixture.root}/engine-argv.mjs`
    writeFileSync(
      recorder,
      '#!/usr/bin/env node\nimport { writeFileSync } from "node:fs"\nwriteFileSync(process.argv[1] + ".args", process.argv.slice(2).join("\\n"))\n',
      'utf8',
    )
    chmodSync(recorder, 0o755)
    const checker = createStyleChecker({ env: { ...process.env, '1C_STYLE_ENGINE': recorder } })
    expect(await checker.run(['src/cf/M.bsl'], fixture.tree)).toBe('')
    const argv = readFileSync(`${recorder}.args`, 'utf8').split('\n')
    expect(argv.filter((arg) => arg === 'check')).toHaveLength(1)
    rmSync(fixture.root, { recursive: true, force: true })
  })

  it('план правки пишется в журнал как advisory', async () => {
    const { readFileSync } = await import('node:fs')
    const fixture = createFixture()
    const state = stateOf(fixture)
    const call: GateCall = {
      tool: 'mcp__unica__apply',
      args: { args: { ops: [{ op: 'code.replace', args: { at: 'CommonModule.X.Body', text: 'Процедура А()' } }] } },
      cwd: fixture.tree,
    }
    await evaluateStylePlan(
      { call, isError: false, denied: false, resultText: '' },
      resolveProject(fixture.tree),
      state,
    )
    const journal = `${fixture.stateDir}/logs/rule-audit.jsonl`
    const entries = readFileSync(journal, 'utf8').trim().split('\n').map((line) => JSON.parse(line) as Record<string, unknown>)
    expect(entries.at(-1)).toMatchObject({ rule: 'bsl-style-gate', decision: 'advisory' })
    rmSync(fixture.root, { recursive: true, force: true })
  })
})

// spec: docs/plans/tree-base-isolation.md, «Контур» и решение оператора 1 —
// маркер `.dsh/1c/contour` сильнее вывода; нечитаемый/пустой/неизвестный
// маркер — prod без fallback; без маркера локальная файловая база дерева —
// test, серверная или файловая вне дерева — prod; legacy-ключ `contour:`
// читается только при отсутствии файла-маркера; db-share — строжайший контур.
describe('контур: источники правила (T4)', () => {
  const LOCAL = 'infobases:\n  origin:\n    connection: File=build/ib\n'
  const LEGACY_TEST = 'contour: test\ninfobases:\n  origin:\n    connection: File=build/ib\n'

  const exec = (tree: string): GateCall => ({
    tool: 'mcp__1c-db__execute_code',
    args: { query: 'x' },
    cwd: tree,
  })

  const withFixture = (
    options: Parameters<typeof createFixture>[0],
    body: (fixture: ReturnType<typeof createFixture>) => void,
  ): void => {
    const fixture = createFixture(options)
    try {
      body(fixture)
    } finally {
      rmSync(fixture.root, { recursive: true, force: true })
    }
  }

  const decide = (fixture: { tree: string; stateDir: string }) =>
    mcpPre(exec(fixture.tree), resolveProject(fixture.tree), stateOf(fixture))

  it('маркер test на локальной базе — test (marker), мутация разрешена', () => {
    withFixture(
      {
        write: {
          'tree/.dsh/1c/contour': 'test\n',
          'tree/v8project.local.yaml': LOCAL,
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'marker',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'allow' })
      },
    )
  })

  it('маркер prod на локальной базе — prod (marker), мутация запрещена', () => {
    withFixture(
      {
        write: {
          'tree/.dsh/1c/contour': 'prod\n',
          'tree/v8project.local.yaml': LOCAL,
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'marker',
        })
        const decision = decide(fixture)
        expect(decision).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
        if (decision.kind === 'deny') expect(decision.reason).toContain('источник: marker')
      },
    )
  })

  it('явный test на серверной базе сильнее вывода — test (marker)', () => {
    withFixture(
      {
        write: {
          'tree/.dsh/1c/contour': 'test\n',
          'tree/v8project.local.yaml': 'infobases:\n  origin:\n    connection: Srvr="srv";Ref="db"\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'marker',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'allow' })
      },
    )
  })

  it('нечитаемый маркер — prod без fallback на legacy-ключ и локальность', () => {
    withFixture(
      {
        write: { 'tree/v8project.local.yaml': LEGACY_TEST },
        mkdir: ['tree/.dsh/1c/contour'],
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'marker',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('пустой маркер — prod без fallback на legacy-ключ и локальность', () => {
    withFixture(
      {
        write: {
          'tree/.dsh/1c/contour': '',
          'tree/v8project.local.yaml': LEGACY_TEST,
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'marker',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('неизвестное слово маркера — prod без fallback на локальность', () => {
    withFixture(
      {
        write: {
          'tree/.dsh/1c/contour': 'может быть\n',
          'tree/v8project.local.yaml': LOCAL,
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'marker',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('локальная файловая база внутри дерева без маркера — test (locality)', () => {
    withFixture({ write: { 'tree/v8project.local.yaml': LOCAL } }, (fixture) => {
      expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
        kind: 'test',
        source: 'locality',
        connection: 'File=build/ib',
      })
      expect(decide(fixture)).toMatchObject({ kind: 'allow' })
    })
  })

  it('абсолютный File= под корнем дерева — test (locality)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: File=$TMP/tree/build/ib\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'locality',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'allow' })
      },
    )
  })

  it('Srvr= без маркера — prod (locality), отказ называет серверную базу', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: Srvr="srv";Ref="db"\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'locality',
        })
        const decision = decide(fixture)
        expect(decision).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
        if (decision.kind === 'deny') {
          expect(decision.reason).toContain('серверная база')
          expect(decision.reason).toContain('источник: locality')
        }
      },
    )
  })

  it('файловая база вне корня дерева — prod (locality)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: File=$TMP/other-tree/build/ib\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'locality',
        })
        const decision = decide(fixture)
        expect(decision).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
        if (decision.kind === 'deny') expect(decision.reason).toContain('файловая база вне дерева')
      },
    )
  })

  it('база не объявлена — prod (locality)', () => {
    withFixture({ contour: {} }, (fixture) => {
      rmSync(`${fixture.tree}/v8project.yaml`, { force: true })
      expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
        kind: 'prod',
        source: 'locality',
        connection: null,
      })
      const decision = decide(fixture)
      expect(decision).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      if (decision.kind === 'deny') expect(decision.reason).toContain('База: не объявлена')
    })
  })

  it('legacy-ключ contour: test без файла-маркера — test (legacy)', () => {
    withFixture({ write: { 'tree/v8project.local.yaml': LEGACY_TEST } }, (fixture) => {
      expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
        kind: 'test',
        source: 'legacy',
      })
      expect(decide(fixture)).toMatchObject({ kind: 'allow' })
    })
  })

  it('legacy-ключ prod без маркера сильнее локальности — prod (legacy)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'contour: prod\ninfobases:\n  origin:\n    connection: File=build/ib\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'legacy',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('явный маркер prod гасит legacy-ключ test', () => {
    withFixture(
      {
        write: {
          'tree/.dsh/1c/contour': 'prod\n',
          'tree/v8project.local.yaml': LEGACY_TEST,
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'marker',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('db-share: строжайший из своего и владельца — test + test = test (share)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml': LOCAL,
          'other-tree/v8project.local.yaml': LOCAL,
          'tree/.dsh/1c/db-share': '$TMP/other-tree\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'share',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'allow' })
      },
    )
  })

  it('db-share: строжайший — test + prod = prod (share)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml': LOCAL,
          'tree/.dsh/1c/db-share': '$TMP/other-tree\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'share',
        })
        const decision = decide(fixture)
        expect(decision).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
        if (decision.kind === 'deny') expect(decision.reason).toContain('источник: share')
      },
    )
  })

  it('db-share: строжайший — prod + test = prod (share)', () => {
    withFixture(
      {
        write: {
          'other-tree/v8project.local.yaml': LOCAL,
          'tree/.dsh/1c/db-share': '$TMP/other-tree\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'share',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('битый db-share не понижает свой контур — test (locality)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml': LOCAL,
          'tree/.dsh/1c/db-share': '',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'locality',
        })
        expect(decide(fixture)).toMatchObject({ kind: 'allow' })
      },
    )
  })
})

// Правки ревью-панели Т4 (P1/P2/P3): утечка quoted-пароля в deny-текст,
// локальность базы владельца при db-share, `..`-имена и `~user`, цикл
// ссылок, неизвестный маркер с legacy, варианты битого share и share на себя.
describe('контур: правки ревью (T4)', () => {
  const LOCAL = 'infobases:\n  origin:\n    connection: File=build/ib\n'

  const withFixture = (
    options: Parameters<typeof createFixture>[0],
    body: (fixture: ReturnType<typeof createFixture>) => void,
  ): void => {
    const fixture = createFixture(options)
    try {
      body(fixture)
    } finally {
      rmSync(fixture.root, { recursive: true, force: true })
    }
  }

  const decisionOf = (fixture: { tree: string; stateDir: string }) =>
    mcpPre(
      { tool: 'mcp__1c-db__execute_code', args: { query: 'x' }, cwd: fixture.tree },
      resolveProject(fixture.tree),
      stateOf(fixture),
    )

  // P1: без quote-aware разбора Pwd='abc;def' печатал хвост `def'`.
  it('quoted Pwd с `;` не утекает в текст блокировки', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: Srvr="srv";Ref="db";Usr="bot";Pwd=\'abc;def\'\n',
        },
      },
      (fixture) => {
        const decision = decisionOf(fixture)
        expect(decision).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
        if (decision.kind !== 'deny') return
        expect(decision.reason).toContain('Srvr=')
        expect(decision.reason).not.toContain('abc')
        expect(decision.reason).not.toContain('def')
        expect(decision.reason).not.toContain('bot')
      },
    )
  })

  // P2.3: локальность меряется от корня дерева, чьё подключение в info.
  it('db-share на локальную базу владельца — это его локальная база', () => {
    withFixture(
      {
        write: {
          'other-tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: File=$TMP/other-tree/build/ib\n',
          'tree/.dsh/1c/db-share': '$TMP/other-tree\n',
        },
      },
      (fixture) => {
        // Своя база — серверная (prod), у владельца — локальная: контур
        // строжайший (prod), но база в тексте принадлежит владельцу.
        const info = contourOf(resolveProject(fixture.tree))
        expect(info).toMatchObject({ kind: 'prod', source: 'share' })
        const decision = decisionOf(fixture)
        expect(decision).toMatchObject({ kind: 'deny' })
        if (decision.kind !== 'deny') return
        expect(decision.reason).toContain('локальная файловая база дерева')
        expect(decision.reason).not.toContain('файловая база вне дерева')
      },
    )
  })

  it('File=..data внутри дерева — локальная база (test)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: File=..data/ib\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'locality',
        })
        expect(decisionOf(fixture)).toMatchObject({ kind: 'allow' })
      },
    )
  })

  it('File=~user не раскрывается и не считается локальным — prod', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: File=~__no_such_user__/db\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'locality',
        })
        expect(decisionOf(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('цикл символических ссылок в File= — не локальная (prod)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml':
            'infobases:\n  origin:\n    connection: File=loop-db\n',
        },
      },
      (fixture) => {
        symlinkSync('loop-db', `${fixture.tree}/loop-db`)
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'locality',
        })
        expect(decisionOf(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('неизвестный маркер с legacy contour: test — prod без fallback', () => {
    withFixture(
      {
        write: {
          'tree/.dsh/1c/contour': 'может быть\n',
          'tree/v8project.local.yaml':
            'contour: test\ninfobases:\n  origin:\n    connection: File=build/ib\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'prod',
          source: 'marker',
        })
        expect(decisionOf(fixture)).toMatchObject({ kind: 'deny', code: 'mcp-unsafe' })
      },
    )
  })

  it('многострочный db-share — битый, свой контур (locality)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml': LOCAL,
          'tree/.dsh/1c/db-share': '$TMP/other-tree\n$TMP/other-tree\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'locality',
        })
      },
    )
  })

  it('относительный db-share — битый, свой контур (locality)', () => {
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml': LOCAL,
          'tree/.dsh/1c/db-share': 'other-tree\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'locality',
        })
      },
    )
  })

  it('нечитаемый db-share (каталог) — битый, свой контур (locality)', () => {
    withFixture(
      {
        write: { 'tree/v8project.local.yaml': LOCAL },
        mkdir: ['tree/.dsh/1c/db-share'],
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'locality',
        })
      },
    )
  })

  it('db-share на себя — битый share, источник своего контура', () => {
    // spec: docs/plans/tree-base-isolation.md, «Контур»: «битый share
    // оставляет свой контур» — share на себя битый, источник свой (locality).
    withFixture(
      {
        write: {
          'tree/v8project.local.yaml': LOCAL,
          'tree/.dsh/1c/db-share': '$TMP/tree\n',
        },
      },
      (fixture) => {
        expect(contourOf(resolveProject(fixture.tree))).toMatchObject({
          kind: 'test',
          source: 'locality',
        })
      },
    )
  })
})
