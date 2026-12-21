/**
 * Юнит `visible-launch`: обходы обёрток и присваиваний, пакетные allow.
 *
 * Корпус (`tests/vectors/visible-launch.json`) проигрывает сценарии целиком;
 * здесь — края парсера, которые в векторах были бы шумом: `KEY=VALUE`
 * перед бинарником, `bash -lc`/`sh -ec`, фон через `&`.
 * @module tests/unit/visible-launch.spec
 */

import { describe, expect, it } from 'vitest'

import { visibleHit } from '../../src/gates/visible-launch.js'

describe('visible-launch: разбор команды', () => {
  it.each([
    '1cv8c ENTERPRISE /F /tmp/ib',
    '/opt/1cv8/x86_64/8.3.27.1859/1cv8 /F /tmp/ib',
    '1cv8c.exe ENTERPRISE /F /tmp/ib',
    'DISPLAY=:1 1cv8c ENTERPRISE /F /tmp/ib',
    'WAYLAND_DISPLAY= GDK_BACKEND=x11 1cv8 /F /tmp/ib',
    "bash -lc '1cv8c ENTERPRISE /F /tmp/ib'",
    "sh -ec '1cv8 /F /tmp/ib'",
    'sleep 1 & 1cv8c ENTERPRISE /F /tmp/ib',
    'v8-runner launch enterprise /F /tmp/ib',
    '1cv8c ENTERPRISE /F /tmp/ib designer',
    '1cv8c ENTERPRISE /F /tmp/ib /UC designer',
    'echo designer && 1cv8c ENTERPRISE /F /tmp/ib',
    "bash --restricted -c '1cv8c ENTERPRISE /F /tmp/ib'",
  ])('deny: %s', (command) => {
    expect(visibleHit(command)).toBe('visible-launch')
  })

  it.each([
    'bash scripts/start_1c_db.sh . --visible',
    'bash scripts/start_1c_db.sh . --headless',
    'ibcmd infobase --help',
    'strings /opt/1cv8/1cv8 | grep 1cv8',
    "pgrep -af '1cv8c|1cv8 ' | grep -v pgrep | head",
    "grep 'start 1cv8' build/log.txt",
    "echo '1cv8c ENTERPRISE /F /tmp/ib | cat'",
    'v8-runner launch designer /F /tmp/ib',
  ])('allow: %s', (command) => {
    expect(visibleHit(command)).toBeNull()
  })
})
