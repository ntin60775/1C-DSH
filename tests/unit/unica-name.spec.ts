/**
 * Имена инструментов Юники в живом DSH: клиент MCP обрезает имя под контракт
 * function-name — точка становится подчёркиванием, к имени дописывается
 * `_<12 hex>`. Гейты обязаны читать глагол и в этой форме.
 *
 * invariant: `unicaVerb` возвращает глагол каталога Unica независимо от формы
 * имени, иначе гейт сверки не узнаёт мутацию и пропускает правку.
 * @module tests/unit/unica-name.spec
 */

import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { mcpShortName, unicaVerb } from '../../src/contour.js'

const REPO_ROOT = fileURLToPath(new URL('../..', import.meta.url))

/** Обязательные глаголы ping — машинный каталог контура. */
function pingVerbs(): string[] {
  const text = readFileSync(`${REPO_ROOT}/scripts/unica_ping.py`, 'utf8')
  const block = /REQUIRED_VERBS\s*=\s*\{([\s\S]*?)\}/.exec(text)
  if (block === null) throw new Error('REQUIRED_VERBS не найден в scripts/unica_ping.py')
  return [...(block[1] ?? '').matchAll(/"([^"]+)"/g)].map((hit) => hit[1] ?? '')
}

describe('unicaVerb в живых формах имени', () => {
  it('читает нормализованное имя с хвостом-хешем', () => {
    expect(unicaVerb('mcp__unica__unica_apply_8ba7af26408e', 'unica')).toBe('apply')
    expect(unicaVerb('mcp__unica__unica_check_6db7d2a7495f', 'unica')).toBe('check')
    expect(unicaVerb('mcp__unica__unica_task_get_011884f98058', 'unica')).toBe('task.get')
    expect(unicaVerb('mcp__unica__unica_task_result_67327c71a8ed', 'unica')).toBe('task.result')
    expect(unicaVerb('mcp__unica__unica_dependencies_install_4d5e6f7a8b9c', 'unica'))
      .toBe('dependencies.install')
  })

  it('читает формы без хеша и с чужим сервером в середине', () => {
    expect(unicaVerb('mcp__unica__unica.run', 'unica')).toBe('run')
    expect(unicaVerb('mcp__plugin_unica_unica__unica.docs', 'unica')).toBe('docs')
    expect(unicaVerb('mcp__unica__unica.dependencies.install', 'unica'))
      .toBe('dependencies.install')
    expect(unicaVerb('mcp__unica__view', 'unica')).toBe('view')
  })

  it('не считает юникой чужие серверы', () => {
    expect(unicaVerb('mcp__1c-db__execute_query', 'unica')).toBe('')
    expect(unicaVerb('mcp__unica__', 'unica')).toBe('')
    expect(unicaVerb('write', 'unica')).toBe('')
  })

  it('короткое имя сервера остаётся сырым: гейту MCP нужен полный хвост', () => {
    expect(mcpShortName('mcp__1c-db__execute_query', '1c-db')).toBe('execute_query')
  })
})

describe('каталог Unica и гейт', () => {
  it('ping и гейт знают один каталог: 12 глаголов, включая dependencies.install', () => {
    const verbs = pingVerbs()
    expect(verbs).toHaveLength(12)
    expect(verbs).toContain('dependencies.install')
    for (const verb of verbs) {
      const wire = verb.replaceAll('.', '_')
      expect(unicaVerb(`mcp__unica__unica_${wire}_0123456789ab`, 'unica')).toBe(verb)
    }
  })
})
