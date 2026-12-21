/**
 * Разбор командной строки bash для гейтов запуска.
 *
 * Сегменты (`;`, `&&`, `||`, `|`, перевод строки), токены с кавычками,
 * снятие обёрток `env`/`timeout`/`nice`/`sudo`/`distrobox enter`, не
 * меняющих исполнителя. Общий слой `no-designer` и `visible-launch`.
 * @module dsh-1c-contour/gates/command
 */

/** Присваивание env перед командой: `DISPLAY=:1 1cv8c`. */
const ASSIGNMENT_RE = /^[A-Za-z_][A-Za-z0-9_]*=/

/** Бинарник раннера. */
export const RUNNER_BIN_RE = /^v8-runner(\.exe)?$/i

/** Клиенты раннера, открывающие Конфигуратор. */
export const DESIGNER_CLIENTS = new Set(['designer', 'configurator'])

/** Обёртки запуска, не меняющие исполнителя. */
const WRAPPERS = new Set(['nohup', 'nice', 'ionice', 'stdbuf', 'sudo', 'doas', 'pkexec', 'exec'])

/**
 * Сегменты командной строки: `;`, `&&`, `||`, `|`, `&`, перевод строки.
 *
 * Разделители внутри кавычек и экранированные — часть аргумента, а не
 * разделители команд: шаблон `'1cv8c|1cv8 '` в аргументе — один токен.
 * @param command - командная строка.
 * @returns сегменты.
 */
export function segmentsOf(command: string): string[] {
  const segments: string[] = []
  let current = ''
  let quote: "'" | '"' | null = null
  for (let index = 0; index < command.length; index += 1) {
    const char = command[index] as string
    if (char === '\\' && quote !== "'") {
      current += char
      const next = command[index + 1]
      if (next !== undefined) {
        current += next
        index += 1
      }
      continue
    }
    if (quote !== null) {
      if (char === quote) quote = null
      current += char
      continue
    }
    if (char === "'" || char === '"') {
      quote = char
      current += char
      continue
    }
    if (char === ';' || char === '|' || char === '&' || char === '\n') {
      if (current.trim() !== '') segments.push(current)
      current = ''
      continue
    }
    current += char
  }
  if (current.trim() !== '') segments.push(current)
  return segments
}

/**
 * Команда внутри `bash -c`/`sh -lc`: флаги с `c`, полезная нагрузка — следом.
 * @param tokens - токены сегмента.
 * @returns строка для повторного разбора либо `null`.
 */
export function shellPayload(tokens: readonly string[]): string | null {
  const head = (tokens[0] ?? '').split('/').pop()?.toLowerCase() ?? ''
  if (head !== 'bash' && head !== 'sh') return null
  for (let i = 1; i < tokens.length; i += 1) {
    const token = tokens[i] ?? ''
    if (token === '--') return null
    if (/^-[A-Za-z]+$/.test(token) && token.includes('c')) return tokens[i + 1] ?? null
  }
  return null
}

/**
 * Токены сегмента команды: кавычки снимаются, содержимое сохраняется.
 * @param segment - сегмент командной строки.
 * @returns токены.
 */
export function tokensOf(segment: string): string[] {
  const out: string[] = []
  const re = /"([^"]*)"|'([^']*)'|(\S+)/g
  let match: RegExpExecArray | null
  while ((match = re.exec(segment)) !== null) {
    const token = match[1] ?? match[2] ?? match[3] ?? ''
    if (token !== '') out.push(token)
  }
  return out
}

/**
 * Снять обёртки запуска: env, timeout, nice, sudo, distrobox enter.
 * @param tokens - токены сегмента.
 * @returns токены фактического запуска.
 */
export function stripWrappers(tokens: readonly string[]): string[] {
  let rest = [...tokens]
  for (;;) {
    const first = rest[0] ?? ''
    const head = first.toLowerCase()
    if (ASSIGNMENT_RE.test(first)) {
      rest = rest.slice(1)
      continue
    }
    if (head === 'env') {
      rest = rest.slice(1)
      while (rest.length > 0 && ((rest[0] ?? '').startsWith('-') || (rest[0] ?? '').includes('='))) {
        const flag = rest[0] ?? ''
        rest = rest.slice(flag === '-u' || flag === '--unset' ? 2 : 1)
      }
      continue
    }
    if (head === 'timeout') {
      rest = rest.slice(1)
      while (rest.length > 0 && (rest[0] ?? '').startsWith('-')) {
        const flag = rest[0] ?? ''
        rest = rest.slice(flag === '-k' || flag === '--kill-after' ? 2 : 1)
      }
      if (rest.length > 0 && /^[\d.]+[smhd]?$/.test(rest[0] ?? '')) rest = rest.slice(1)
      continue
    }
    if (WRAPPERS.has(head)) {
      rest = rest.slice(1)
      while (rest.length > 0 && (rest[0] ?? '').startsWith('-')) {
        const flag = rest[0] ?? ''
        rest = rest.slice(flag === '-n' || flag === '-u' ? 2 : 1)
      }
      continue
    }
    if (head === 'distrobox' && rest[1] === 'enter') {
      const separator = rest.indexOf('--')
      rest = separator >= 0 ? rest.slice(separator + 1) : rest.slice(3)
      continue
    }
    break
  }
  return rest
}
