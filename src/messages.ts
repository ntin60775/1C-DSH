/**
 * Сообщение модели из заметки контура.
 *
 * Хост ждёт `UserMessage`; идентификатор и роль добавляются здесь, потому что
 * пакет сессии не входит в поставку бандла. Одна форма для контекста старта
 * сессии и заметки доставки о стенде.
 * @module dsh-1c-contour/messages
 */

import type { UserMessage } from '@deepseek-ai/dsh-session'

/**
 * Обернуть текст заметки в сообщение для контекста агента.
 * @param text - текст заметки.
 * @returns сообщение с источником контура.
 */
export function contextMessage(text: string): UserMessage {
  return {
    id: `contour-${Math.random().toString(36).slice(2)}-${Date.now().toString(36)}`,
    role: 'user',
    content: [{ type: 'text', text }],
    source: { kind: 'dsh-1c-contour' },
  } as unknown as UserMessage
}
