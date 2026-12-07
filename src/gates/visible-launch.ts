/**
 * `visible-launch` гейт: агенту запрещён прямой запуск клиента 1С на
 * видимом экране.
 *
 * Невидимый стенд поднимается `start_1c_db.sh` (аренда Xvfb); видимый
 * экран владельца — только явный `--visible` того же стартера (ритуал
 * первой базы/показ). Прямой `1cv8`/`1cv8c` (включая `.exe`, путь к
 * платформе, обёртки env/timeout/distrobox и `bash -c`), `v8-runner launch`
 * не-designer — отказ, независимо от токена режима: без токена бинарник
 * открывает тот же интерактив. Пакетные `ibcmd` и чтение (`strings … |
 * grep 1cv8`) не блокируются; `1cv8 DESIGNER` закрывает `no-designer`
 * (гейт идёт после него).
 * @module dsh-1c-contour/gates/visible-launch
 */

import type { ContourProject, GateCall, GateState, PreDecision } from '../contract.js'
import { DESIGNER_CLIENTS, RUNNER_BIN_RE, segmentsOf, shellPayload, stripWrappers, tokensOf } from '../command.js'
import { designerHit } from './no-designer.js'

/** Имя правила в журнале решений. */
export const RULE = 'visible-launch'

/** Клиентские бинарники 1С: толстый и тонкий. */
const CLIENT_BIN_RE = /^1cv8c?(\.exe)?$/i

/**
 * Запуск клиента в одном сегменте команды.
 * @param segment - сегмент командной строки.
 * @returns класс причины либо `null`.
 */
function segmentHit(segment: string): 'visible-launch' | null {
  const tokens = stripWrappers(tokensOf(segment))
  const exe = tokens[0] ?? ''
  const payload = shellPayload(tokens)
  if (payload !== null) return visibleHit(payload)
  const base = exe.split('/').pop() ?? ''
  if (CLIENT_BIN_RE.test(base)) return 'visible-launch'
  if (RUNNER_BIN_RE.test(base)) {
    const command = tokens[1] ?? ''
    const designer = tokens.slice(2).some((token) => DESIGNER_CLIENTS.has(token.toLowerCase()))
    if (command === 'launch' && !designer) return 'visible-launch'
  }
  return null
}

/**
 * Прямой запуск клиента 1С на видимом экране в командной строке bash.
 *
 * Эвристика над сегментами (`;`, `&&`, `||`, `|`, перевод строки): после
 * снятия обёрток исполнитель — `1cv8`/`1cv8c` либо `v8-runner launch`
 * не-designer. Чтение (`strings … | grep 1cv8`) клиента не запускает.
 * @param command - командная строка.
 * @returns класс причины либо `null`.
 */
export function visibleHit(command: string): 'visible-launch' | null {
  for (const segment of segmentsOf(command)) {
    const hit = segmentHit(segment)
    if (hit !== null) return hit
  }
  return null
}

/**
 * Блокирующее сообщение видимого запуска.
 * @param project - проект контура.
 * @returns текст причины.
 */
function blockMessage(project: ContourProject): string {
  return [
    'Прямой запуск клиента 1С на видимом экране запрещён (visible-launch):',
    '  без токена режима платформа открывает тот же интерактив, что',
    '  ENTERPRISE/DEBUG; обёртки env/timeout/distrobox этого не меняют.',
    '',
    `Проект: ${project.root}`,
    '',
    'Что делать:',
    '  • невидимый стенд — scripts/start_1c_db.sh <корень> (аренда Xvfb);',
    '  • видимый экран владельца — только start_1c_db.sh <корень> --visible',
    '    (ритуал первой базы/показ; адрес — contour.local.json →',
    '    1c.display.visible);',
    '  • пакетные операции — ibcmd; чтение бинарника — strings/grep.',
  ].join('\n')
}

/**
 * Решение до вызова инструмента.
 * @param call - вызов инструмента.
 * @param project - проект контура.
 * @param state - журнал решений.
 * @returns разрешение либо отказ видимого запуска.
 */
export function evaluatePre(
  call: GateCall,
  project: ContourProject | null,
  state: GateState,
): PreDecision {
  if (project === null || call.tool !== 'bash') return { kind: 'allow', code: 'none' }
  const args = typeof call.args === 'object' && call.args !== null
    ? call.args as Record<string, unknown>
    : {}
  const command = String(args['command'] ?? '')
  // DESIGNER-запуск закрывает no-designer (он идёт первым); здесь — молчание,
  // чтобы не писать второй blocked-аудит и не подменять класс причины.
  const hit = designerHit(command) !== null ? null : visibleHit(command)
  if (hit === null) return { kind: 'allow', code: 'none' }
  state.audit(RULE, `bash (${project.root})`, 'прямой запуск клиента 1С на видимом экране')
  return { kind: 'deny', code: 'visible-launch', reason: blockMessage(project) }
}
