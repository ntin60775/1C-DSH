/**
 * Доставка контура 1С: скиллы, команды и MCP в сессии 1С-проекта.
 *
 * Доставку монтирует хост-плагин `dsh-1c-contour` ({@link applyDelivery}),
 * поэтому она действует поверх ЛЮБОГО пресета сессии: правило одно — каталог
 * сессии резолвится в проект 1С. Отдельного пресета контура нет, умолчание
 * профиля не требуется; вне 1С-проекта доставка не монтирует ничего.
 *
 * На старте агента и перед первым шагом:
 *
 * - поднимает провайдер скиллов в области агента — 16 контурных скиллов,
 *   3 команды (`/1c-*`) и вендоренные паки проекта (`.dsh/1c/skills`);
 * - монтирует MCP-серверы проекта (`1c-testpilot`, `1c-db` с инстансами,
 *   `1c-kd`) в области агента; адреса тулкита — из `.dsh/1c`. Unica сюда
 *   не входит: её инструменты поднимает upstream-плагин в профиле DSH;
 * - публикует `DSH_1C_ROOT` — путь к пакету контура для скриптов команд;
 *   регистрация реактивная (`ctx.inject(['shellEnv'])`): сервис может
 *   подняться позже плагина, жёсткой зависимости нет.
 *
 * Готовые реализации берутся из установки DSH через `ctx.loader.import`:
 * своя копия `@deepseek-ai/dsh-mcp-client` дала бы второй экземпляр
 * `dsh-scope` и потеряла область агента.
 * @module dsh-1c-contour/delivery
 */

import { homedir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

import type { Context } from '@deepseek-ai/cordis'
import type { Agent } from '@deepseek-ai/dsh-agent'

import type { ContourProject } from '../contract.js'
import { contextMessage } from '../messages.js'
import { resolveProject } from '../paths.js'
import { defaultStateDir } from '../state.js'
import {
  dataDirOf,
  mcpRows,
  readProject,
  readTextFile,
  resolveDb,
  skillDirs,
  standNote,
  type DbDecision,
  type DeliveryEnv,
  type McpRow,
} from './config.js'

/** Минимальные формы сервисов, которые нужны доставке. */
interface Services {
  readonly loader: { import: (specifier: string) => Promise<unknown> } | undefined
  readonly shellEnv?: {
    register: (contributor: {
      readonly name: string
      readonly variables: Record<string, { readonly description: string }>
      readonly resolve: (execution: unknown) => Record<string, string>
    }) => void
  } | undefined
  readonly workingDirectory: { ensure: (agent: Agent) => Promise<string> } | undefined
}

/** Область агента умеет монтировать дочерние плагины и переживает их до своей уборки. */
interface AgentScope {
  plugin: (plugin: unknown, config?: unknown) => Promise<unknown> | unknown
}

/** Корень пакета контура: из `lib/delivery/` — на два уровня вверх. */
export function packageRoot(): string {
  return fileURLToPath(new URL('../../', import.meta.url))
}

/** Доставка одному агенту: провайдер скиллов и MCP-серверы проекта. */
export interface Delivery {
  /** Проект 1С, к которому привязана доставка. */
  readonly project: ContourProject
  /** Корни скиллов: пакет контура и вендоренные паки проекта. */
  readonly skills: readonly string[]
  /** MCP-записи проекта. */
  readonly mcp: readonly McpRow[]
  /** Решение по строкам базы: own/share/desired/skip. */
  readonly db: DbDecision
  /** Проблемы чтения проектных входов. */
  readonly problems: readonly string[]
}

/**
 * Собрать доставку для проекта: чистая логика без монтирования.
 * @param project - найденный проект контура.
 * @param options - корень пакета, домашний каталог и окружение.
 * @returns каталоги скиллов, MCP-записи и проблемы чтения.
 */
export function planDelivery(
  project: ContourProject,
  options: { readonly root: string; readonly home: string; readonly env?: NodeJS.ProcessEnv },
): Delivery {
  const dataDir = dataDirOf(project)
  const reading = readProject(dataDir, readTextFile)
  const deliveryEnv: DeliveryEnv = options.env === undefined
    ? { packageRoot: options.root, home: options.home }
    : { packageRoot: options.root, home: options.home, env: options.env }
  const db = resolveDb(project, reading, defaultStateDir(deliveryEnv.env), readTextFile)
  return {
    project,
    skills: skillDirs(options.root, join(dataDir, 'skills')),
    mcp: mcpRows(project, reading, deliveryEnv, db),
    db,
    problems: reading.problems,
  }
}

/** Монтировать дочерний плагин в области агента, не роняя старт сессии. */
async function mount(
  ctx: Context,
  agent: Agent,
  specifier: string,
  config: unknown,
  loader: Services['loader'],
): Promise<void> {
  if (loader === undefined) {
    ctx.logger.warn(`dsh-1c-contour: ${specifier} не смонтирован — у хоста нет загрузчика плагинов`)
    return
  }
  try {
    const plugin = await loader.import(specifier)
    await (agent.ctx as unknown as AgentScope).plugin(plugin, config)
  } catch (error: unknown) {
    ctx.logger.warn(`dsh-1c-contour: ${specifier} не смонтирован: ${String(error)}`)
  }
}

/**
 * Подключить доставку контура к хосту: аддитив к любому пресету, cwd-гейт.
 * @param ctx - контекст хост-плагина.
 */
export function applyDelivery(ctx: Context): void {
  const root = packageRoot()
  // Службы читаются через `ctx.get`: в тестах и SDK их может не быть,
  // а Cordis запрещает трогать незаявленную службу как свойство.
  const service = (key: keyof Services): Services[keyof Services] =>
    (ctx.get(key) as Services[keyof Services])
  const services: Services = {
    get loader() { return service('loader') as Services['loader'] },
    get workingDirectory() { return service('workingDirectory') as Services['workingDirectory'] },
  }
  // shellEnv может подняться позже плагина контура (порядок бандлов):
  // реактивная регистрация — ctx.inject ждёт сервис и переживает его
  // перезапуск; жёсткой зависимости нет (SDK/тесты без shellEnv живут).
  ctx.inject(['shellEnv'], (inner) => {
    const shellEnv = inner.get('shellEnv') as Services['shellEnv']
    if (shellEnv === undefined) return
    try {
      shellEnv.register({
        name: 'dsh-1c-contour',
        variables: { DSH_1C_ROOT: { description: 'Корень пакета контура 1С: скрипты и скиллы.' } },
        resolve: () => ({ DSH_1C_ROOT: root }),
      })
    } catch (error: unknown) {
      inner.logger.warn(`dsh-1c-contour: DSH_1C_ROOT не объявлен: ${String(error)}`)
    }
  })

  /** Доставка ровно один раз на агента. */
  const delivered = new WeakSet<Agent>()
  const pending = new WeakMap<Agent, Promise<void>>()
  const ensure = (agent: Agent): Promise<void> => {
    if (delivered.has(agent)) return Promise.resolve()
    const running = pending.get(agent)
    if (running !== undefined) return running
    const task = deliver(agent).finally(() => { pending.delete(agent) })
    pending.set(agent, task)
    return task
  }
  const deliver = async (agent: Agent): Promise<void> => {
    if (delivered.has(agent)) return
    const directory = services.workingDirectory
    if (directory === undefined) return
    let cwd: string
    try {
      cwd = await directory.ensure(agent)
    } catch (error: unknown) {
      ctx.logger.warn(`dsh-1c-contour: каталог сессии недоступен: ${String(error)}`)
      return
    }
    const project = resolveProject(cwd)
    if (project === null) return
    delivered.add(agent)
    const delivery = planDelivery(project, { root, home: homedir(), env: process.env })
    for (const problem of delivery.problems) ctx.logger.warn(`dsh-1c-contour: ${problem}`)
    // Одна заметка на создание агента: какой стенд пропущен или чей шарится.
    // Доставка станции не поднимает — это делает оператор или агент вручную.
    const note = standNote(delivery.db, project.root)
    if (note !== null) agent.inject(contextMessage(note))
    await mount(ctx, agent, '@deepseek-ai/dsh-skill-filesystem', {
      providerName: '1c-contour',
      includeDefaultRoots: false,
      customSkillDirs: [...delivery.skills],
      watch: true,
    }, services.loader)
    // Строки монтируются параллельно: первая попытка каждой ждёт свой
    // `startupTimeoutMs`, и последовательный монтаж умножал бы ожидание на их
    // число. Отказ станции доставку не роняет — `failOnStartupError: false`.
    await Promise.all(delivery.mcp.map(row =>
      mount(ctx, agent, '@deepseek-ai/dsh-mcp-client', { ...row.config, failOnStartupError: false }, services.loader)))
  }

  // Доставка завершается до объявления агента: набор тулов шага резолвится
  // РАНЬШЕ `agent/pre-step`, поэтому огонь-и-забыть здесь отдавал первый шаг
  // без MCP — у долгоживущей сессии тулы догоняли следующим шагом, а у
  // субагента, который на каждое сообщение создаётся заново, не появлялись
  // никогда (issue #27). Цена — первая попытка подключения к станции
  // (локальный отказ мгновенный, чёрная дыра TCP — `startupTimeoutMs`).
  ctx.on('agent/created', ({ agent }) => {
    return ensure(agent).then(() => undefined).catch((error: unknown) => {
      ctx.logger.warn(`dsh-1c-contour: доставка не завершилась: ${String(error)}`)
      return undefined
    })
  }, { global: true })
  // `prepend` ставит доставку раньше публикатора каталога скиллов, иначе
  // первый запрос уйдёт без контурных скиллов и MCP.
  ctx.on('agent/pre-step', async ({ agent }, next) => {
    await ensure(agent)
    return next()
  }, { global: true, prepend: true })
}