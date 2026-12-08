/**
 * Идентичность дерева и реестр владельцев порта — общий слой Т1.
 *
 * spec: docs/plans/tree-base-isolation.md, «Готово» 1 — root = realpath
 * корня, treeKey = sha1(root) первые 8 знаков (тот же ключ, что у pid-файла
 * прокси), подпись «основное дерево»/«ворктри» через `isWorktree`.
 * invariant: запись реестра с мёртвым pid владельцем не считается.
 * Ожидаемые значения — realpath фикстуры и sha1, посчитанный тестом,
 * а не реализацией.
 * @module tests/unit/tree.spec
 */

import { createHash } from 'node:crypto'
import { mkdirSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { spawnSync } from 'node:child_process'

import { afterEach, describe, expect, it } from 'vitest'

import { proxyRecordPath, readProxyOwner, treeIdentity, treeKeyOf } from '../../src/tree.js'

/** Временный каталог фикстуры; уборщик возвращается вместе с путём. */
function tempDir(prefix: string): { path: string; cleanup: () => void } {
  const path = mkdtempSync(join(tmpdir(), prefix))
  return { path, cleanup: () => rmSync(path, { recursive: true, force: true }) }
}

/** Ключ дерева по определению спеки: sha1(realpath корня), первые 8. */
function expectedTreeKey(root: string): string {
  return createHash('sha1').update(realpathSync(root), 'utf8').digest('hex').slice(0, 8)
}

/** pid процесса, который уже завершился и собран: независимый источник «мёртв». */
function deadPid(): number {
  const result = spawnSync('sh', ['-c', 'echo $$'], { encoding: 'utf8' })
  const pid = Number(result.stdout.trim())
  expect(Number.isInteger(pid) && pid > 0).toBe(true)
  return pid
}

const dirs: Array<{ path: string; cleanup: () => void }> = []
function newDir(prefix: string): string {
  const dir = tempDir(prefix)
  dirs.push(dir)
  return dir.path
}

afterEach(() => {
  for (const dir of dirs.splice(0)) dir.cleanup()
})

describe('treeIdentity', () => {
  it('root — realpath, treeKey — sha1(root) первые 8, подпись основного дерева', () => {
    const directory = newDir('dsh-1c-tree-')
    expect(treeKeyOf(directory)).toBe(expectedTreeKey(directory))
    expect(treeIdentity(directory)).toEqual({
      root: realpathSync(directory),
      treeKey: expectedTreeKey(directory),
      kind: 'main',
      label: 'основное дерево',
    })
  })

  it('символическая ссылка на дерево даёт тот же root и treeKey', () => {
    const directory = newDir('dsh-1c-tree-')
    const link = join(newDir('dsh-1c-link-'), 'tree')
    symlinkSync(directory, link)
    expect(treeIdentity(link).root).toBe(realpathSync(directory))
    expect(treeIdentity(link).treeKey).toBe(expectedTreeKey(directory))
  })

  it('подпись ворктри: .git — файл', () => {
    const directory = newDir('dsh-1c-worktree-')
    writeFileSync(join(directory, '.git'), 'gitdir: /tmp/elsewhere\n')
    expect(treeIdentity(directory).kind).toBe('worktree')
    expect(treeIdentity(directory).label).toBe('ворктри')
  })
})

describe('readProxyOwner', () => {
  it('живой pid — владелец; мёртвый pid владельцем не считается', () => {
    const state = newDir('dsh-1c-state-')
    mkdirSync(join(state, 'proxies'), { recursive: true })
    const record = {
      root: realpathSync(state),
      treeKey: expectedTreeKey(state),
      pid: process.pid,
      url: 'http://127.0.0.1:6101/mcp',
    }
    const path = proxyRecordPath(state, 6101)
    writeFileSync(path, JSON.stringify(record))
    expect(readProxyOwner(state, 6101)).toEqual(record)

    writeFileSync(path, JSON.stringify({ ...record, pid: deadPid() }))
    expect(readProxyOwner(state, 6101)).toBeNull()
  })

  it('нет записи порта или запись битая — владельца нет', () => {
    const state = newDir('dsh-1c-state-')
    mkdirSync(join(state, 'proxies'), { recursive: true })
    expect(readProxyOwner(state, 6101)).toBeNull()
    writeFileSync(proxyRecordPath(state, 6102), '{not json')
    expect(readProxyOwner(state, 6102)).toBeNull()
  })
})
