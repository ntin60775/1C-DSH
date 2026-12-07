/**
 * Разбор командной строки bash для гейтов запуска.
 *
 * Сегменты (`;`, `&&`, `||`, `|`, перевод строки), токены с кавычками,
 * снятие обёрток `env`/`timeout`/`nice`/`sudo`/`distrobox enter`, не
 * меняющих исполнителя. Общий слой `no-designer` и `visible-launch`.
 * @module dsh-1c-contour/gates/command
 */

/** Обёртки запуска, не меняющие исполнителя. */
const WRAPPERS = new Set(['nohup', 'nice', 'ionice', 'stdbuf', 'sudo', 'doas', 'pkexec', 'exec'])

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
