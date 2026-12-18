# T6 — финальные проверки

Дата: 2026-12-18. SUT: ветка `unica-018-dsh-030-t6`, HEAD `f6ba775`
(код `src/unica-daemon.ts`, правки `src/index.ts`, тесты, доки), база
`645868f`. Прогон — в worktree тикета, после всех правок ревью.

## Механические проверки

| Команда | Код | Итог |
|---|---|---|
| `pnpm test` | 0 | 26 файлов, 573 теста, все зелёные |
| `pnpm typecheck` | 0 | без вывода |
| `pnpm build` | 0 | без вывода |
| `python3 scripts/lint_skill_frontmatter.py` | 0 | ок: 19 скилл(ов)/команд без замечаний |
| `python3 scripts/lint_skill_frontmatter.py .agents/skills` | 0 | ок: 12 скилл(ов)/команд без замечаний |
| `python3 .agents/skills/kb-search/gitmark.py lint --strict` | 0 | чисто (262 файла) |
| python-набор: `for t in tests/test_*.py; do python3 "$t"; done` | 0 | 35 файлов, у всех `rc=0` |
| проверка запрещённых имён (PAT из main, поставляемый слой по AGENTS.md) | — | «чисто» (grep `rc=1`, совпадений нет) |

Примечание: в ходе проверки `tests/test_start_1c_db.py` дважды падал
на проверке реестра владельцев (`реестр={}`) — в том числе на base
`645868f` и в T4-worktree, — после спада нагрузки и на финальном прогоне
зелёный (35/35). Красный не связан с диффом T6: тест не импортирует
`src/unica-daemon.ts`, а его проверки реестра зависят от тайминга
подъёма мок-прокси. Критерий К6.2 закрыт финальным зелёным прогоном.

## Границы диффа

`git diff --name-only 645868f..HEAD` (до коммита evidence):

- `src/unica-daemon.ts` (новый модуль контура);
- `src/index.ts`;
- `tests/unit/unica-daemon.spec.ts`;
- `docs/UNICA.md`, `docs/dsh-gates.md`, `docs/README.md`,
  `docs/reference/contour-components.md`, `docs/plans/unica-018-dsh-030.md`;
- `skills/1c-contour/SKILL.md`;
- `tickets/unica-018-dsh-030/04-erp-demo-smoke.md`,
  `tickets/unica-018-dsh-030/06-unica-daemon-locale.md`.

Правок вне `1C-DSH` нет; код, пакеты и профиль Unica не правились.
`git status --short` в worktree после правок — пусто.

## Неизменность пакетов Unica и профиля

Профиль `web` не трогался с визита T4 (17.12.2026 17:29); файлы на месте,
mtime старше всех работ T6:

| Файл профиля | mtime | sha256 |
|---|---|---|
| `~/.dsh/profiles/web/package.json` | 2026-12-17 17:29 | `2f6387d0…96b8a7b` |
| `~/.dsh/profiles/web/pnpm-lock.yaml` | 2026-12-17 17:29 | `72dc1ef2…c1321d8` |
| `.../node_modules/@ingvarconsulting/unica/package.json` | 2026-12-17 17:29 | `6accca03…dd68381` |
| `.../node_modules/@ingvarconsulting/unica/runtime-manifest.json` | 2026-12-17 17:29 | `aaf848b7…87dc0` |

Правок исходников плагина Unica нет; локальный патч пакета не делался.
