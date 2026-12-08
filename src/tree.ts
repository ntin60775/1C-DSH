/**
 * Идентичность дерева и реестр владельцев порта прокси.
 *
 * Дерево опознаётся по realpath корня: `treeKey` — `sha1(root)` первые 8
 * знаков, ровно тот ключ, которым `start_1c_db.sh` зовёт pid-файлы прокси
 * (`HASH` считается от `pwd -P`, то есть того же realpath). Реестр
 * `${DSH_1C_STATE_DIR:-~/.dsh/state/1c}/proxies/<port>.json` пишет стартер
 * при подъёме прокси и удаляет при остановке; запись с мёртвым pid
 * владельцем не считается — он не держит порт.
 * @module dsh-1c-contour/tree
 */

import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

import { isWorktree } from './contour.js'
import { resolvedPath } from './paths.js'

/** Подпись дерева в сообщениях: основное дерево или git-ворктри. */
export type TreeKind = 'main' | 'worktree'

/** Идентичность дерева: realpath корня, ключ и подпись. */
export interface TreeIdentity {
  /** realpath корня дерева: символические ссылки сняты. */
  readonly root: string
  /** `sha1(root)` первые 8 знаков — ключ pid-файлов прокси и владения портом. */
  readonly treeKey: string
  readonly kind: TreeKind
  /** Подпись для текста: «основное дерево» либо «ворктри». */
  readonly label: string
}

/**
 * Ключ дерева: `sha1(realpath корня)` первые 8 знаков.
 * @param root - корень дерева в любом написании.
 * @returns ключ, совпадающий с `HASH` в `start_1c_db.sh`.
 */
export function treeKeyOf(root: string): string {
  return createHash('sha1').update(resolvedPath(root), 'utf8').digest('hex').slice(0, 8)
}

/**
 * Идентичность дерева по каталогу.
 * @param root - корень дерева либо каталог внутри него.
 * @returns root (realpath), treeKey и подпись основное/ворктри.
 */
export function treeIdentity(root: string): TreeIdentity {
  const resolved = resolvedPath(root)
  const worktree = isWorktree(resolved)
  return {
    root: resolved,
    treeKey: treeKeyOf(resolved),
    kind: worktree ? 'worktree' : 'main',
    label: worktree ? 'ворктри' : 'основное дерево',
  }
}

/** Владелец порта прокси по реестру стартера. */
export interface ProxyOwner {
  /** realpath корня дерева-владельца, как записал стартер. */
  readonly root: string
  /** Ключ дерева-владельца: `sha1(root)` первые 8 знаков. */
  readonly treeKey: string
  /** pid прокси; живость проверяется при чтении. */
  readonly pid: number
  /** Адрес прокси на этом порту. */
  readonly url: string
}

/** Путь записи реестра для порта. */
export function proxyRecordPath(stateDir: string, port: number): string {
  return join(stateDir, 'proxies', `${port}.json`)
}

/**
 * Жив ли pid по канону stand-замка: зомби базу не держит, а нечитаемый
 * `/proc` (hidepid) смертью не считается.
 * @param pid - проверяемый процесс.
 * @returns истина, пока процесс жив.
 */
function ownerAlive(pid: number): boolean {
  try {
    const stat = readFileSync(`/proc/${pid}/stat`, 'utf8')
    const state = stat.slice(stat.lastIndexOf(')') + 1).trim().split(/\s+/)[0] ?? ''
    // Пустой stat — не жив: та же семантика, что в python-зеркале
    // (`_owner_alive`: пустые поля → False).
    return state !== '' && state !== 'Z'
  } catch (error: unknown) {
    return (error as NodeJS.ErrnoException).code !== 'ENOENT'
  }
}

/**
 * Владелец порта по реестру стартера.
 *
 * Битый или неполный файл, а также запись с мёртвым pid владельцем не
 * считаются: порт свободен либо принадлежит другому живому дереву — это
 * решает вызывающий.
 * @param stateDir - корень состояния контура.
 * @param port - порт прокси либо `null`, когда в url его нет.
 * @returns запись владельца либо `null`.
 */
export function readProxyOwner(stateDir: string, port: number | null): ProxyOwner | null {
  if (port === null) return null
  let text: string
  try {
    text = readFileSync(proxyRecordPath(stateDir, port), 'utf8')
  } catch {
    return null
  }
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    return null
  }
  if (typeof data !== 'object' || data === null || Array.isArray(data)) return null
  const record = data as Record<string, unknown>
  const root = typeof record['root'] === 'string' ? record['root'] : ''
  const treeKey = typeof record['treeKey'] === 'string' ? record['treeKey'] : ''
  const url = typeof record['url'] === 'string' ? record['url'] : ''
  const pid = record['pid']
  if (root === '' || treeKey === '' || url === '' || typeof pid !== 'number' || !Number.isInteger(pid) || pid <= 0) {
    return null
  }
  return ownerAlive(pid) ? { root, treeKey, pid, url } : null
}
