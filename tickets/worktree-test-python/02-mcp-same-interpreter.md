# Т2 — MCP-запись `1c-testpilot` на выбранном интерпретаторе

Срез: Г2 спеки «Один интерпретатор тестов testpilot и единая команда
прогона pytest». Резолвер и `run_e2e.sh` — тикет 1, проверки
`doctor`/`init_worktree.sh` — тикет 3, канон — тикет 4.

Блокеры: 1.

## Зачем

Сейчас доставка запускает `DSH_1C_TESTPILOT` или
`~/.local/bin/1c-testpilot` как самостоятельную команду: интерпретатор
выбирает shebang скрипта. Проектный ключ `1c.testpilot.python` на MCP не
влияет, поэтому pytest и MCP-сервер testpilot могут оказаться на разных
интерпретаторах. Доставка должна исполнять то же правило выбора, что и
`run_e2e.sh`.

## Что делается

- `src/delivery/config.ts` получает выбор интерпретатора testpilot по
  правилу спеки: ключ `1c.testpilot.python` из `contour.json` (раскладка
  `.dsh/1c` → `.dsh`), затем `TESTPILOT_PYTHON`, затем существующие
  стандартные пути venv и pipx. Возвращаются путь-кандидат, источник и
  причина отказа.
- MCP-запись `1c-testpilot` запускается выбранным Python с аргументом —
  скриптом testpilot (`DSH_1C_TESTPILOT` или `~/.local/bin/1c-testpilot`);
  shebang скрипта интерпретатор не выбирает.
- При отказе резолвера строка получает путь-кандидат и не подменяется
  другим; stand-skip из `tree-base-isolation` сохраняется: при пропуске
  стенда строка `1c-testpilot` не монтируется целиком.
- Unit-тесты доставки покрывают ту же матрицу приоритетов и отказов, что
  тесты Т1, и форму команды «Python + скрипт».

## Демо-путь

В тестовом проекте `.dsh/1c/contour.json` задаёт нестандартный путь
Python; в результате монтажа MCP-запись `1c-testpilot` имеет `command`
этого Python и `args` — путь к скрипту testpilot. При пустом ключе путь
выбирается из env или стандартного venv/pipx. На базовом коммите команда —
сам скрипт, ключ не читается, тест падает.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К2.1 | Г2 | tickets/worktree-test-python/02-evidence/delivery-resolver.log | probe tickets/worktree-test-python/02-evidence/delivery-resolver.log | `pnpm test` exit 0: правило выбора в доставке покрывает ту же матрицу, что резолвер Т1 (ключ важнее env, env без ключа, venv затем pipx по существованию, невалидный явный путь, битый `contour.json`, раскладка `.dsh/1c`/`.dsh`); на базовом коммите ключ не читается и матрицы нет — тесты падают |
| К2.2 | Г2 | tickets/worktree-test-python/02-evidence/mcp-row.log | probe tickets/worktree-test-python/02-evidence/mcp-row.log | MCP-запись `1c-testpilot` монтируется с `command` = выбранный Python и `args` = скрипт testpilot; shebang командой не является; при отказе резолвера стоит путь-кандидат, строка не подменяется и не исчезает; при stand-skip строка не монтируется; `pnpm typecheck` exit 0; на базовом коммите команда — самостоятельный скрипт и это падает |

## Носители

`src/delivery/config.ts`, `tests/unit/delivery.spec.ts`,
`tests/unit/delivery-mount.spec.ts`.

## Не входит

Python-резолвер и `run_e2e.sh` (Т1), `doctor`/`init_worktree.sh` (Т3),
канон (Т4), живой запуск MCP и 1С-базы.
