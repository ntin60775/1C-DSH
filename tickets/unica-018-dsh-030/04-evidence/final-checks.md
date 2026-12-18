# К4.6 — финальные проверки контура (T4, unica-018-dsh-030)

Проверка выполнена повторно 2026-12-18 (Europe/Kaliningrad) в worktree
`.agents/worktrees/unica-018-dsh-030-t4` (ветка `unica-018-dsh-030-t4`,
HEAD `7d43d58` = `main` `1795531` с T6, смерженный в T4; T1–T3 и T6 уже
влиты в `main`; T4 добавляет отчёт тикета
`tickets/unica-018-dsh-030/04-erp-demo-smoke.md` и шесть протоколов
в `tickets/unica-018-dsh-030/04-evidence/`).

## Команды и результат

```text
$ pnpm test
 Test Files  26 passed (26)
      Tests  573 passed (573)
[exit 0]

$ pnpm typecheck
$ tsc -p tsconfig.json --noEmit
[exit 0]

$ pnpm build
$ tsc -p tsconfig.json
[exit 0]
```

Собранный `lib/`: 58 файлов (в `.gitignore`, не коммитится).

Полный python-набор `for t in tests/test_*.py; do python3 "$t"; done` —
35 файлов, все exit 0, `все проверки прошли` (все три `fix_runner` /
`no_designer` / `topology_fix` — `всё зелёное`; `tests/test_start_1c_db.py`
— rc 0, `все проверки прошли`).

```text
$ python3 scripts/lint_skill_frontmatter.py
ок: 19 скилл(ов)/команд без замечаний
[exit 0]

$ python3 scripts/lint_skill_frontmatter.py .agents/skills
ок: 12 скилл(ов)/команд без замечаний
[exit 0]

$ python3 .agents/skills/kb-search/gitmark.py lint --strict
✓ чисто  (270 файлов)
[exit 0]
```

Проверка запрещённых имён: `PAT` из `.forbidden-names.txt` основного дерева
(`1C-DSH/.forbidden-names.txt`), grep по поставляемому слою и тестам/докам
(`--exclude-dir=plans --exclude-dir=ops`, без `migration-map.md` и
`OPEN-GAPS.md`) — совпадений нет (grep exit 1).

## Границы diff

`git diff --name-only ddf0b3f` (база юнита — коммит спеки `ddf0b3f`,
HEAD `7d43d58` + рабочее дерево перед финальным коммитом T4; 52 файла):
только репозиторий `1C-DSH`, других репозиториев нет.

В диапазон входят:

- **T1–T3** (уже в `main`, канон/код/протоколы юнита до T4): `README.md`,
  `docs/UNICA.md`, `docs/dsh-install.md`, `docs/ops/unica-watch.md`,
  `package.json`, `pnpm-lock.yaml`, `scripts/install_testpilot.sh`,
  `scripts/unica_ping.py`, `skills/1c-contour/SKILL.md`,
  `skills/1c-testpilot/SKILL.md`, `skills/1c-unica-artifacts/SKILL.md`,
  `src/delivery/config.ts`, `templates/agents-section.md`,
  `tests/test_doctor.py`, `tests/test_unica_ping.py`,
  `tests/unit/delivery.spec.ts`, `tests/unit/unica-name.spec.ts`,
  `unica.yaml` и протоколы `01–03` в `tickets/unica-018-dsh-030/`;
- **T6** (пришли из `main` `1795531` при merge `7d43d58`; это не вклад T4):
  `src/index.ts`, `src/unica-daemon.ts`, `tests/unit/unica-daemon.spec.ts`,
  `docs/README.md`, `docs/UNICA.md`, `docs/dsh-gates.md`,
  `docs/plans/unica-018-dsh-030.md`, `docs/reference/contour-components.md`,
  `issues/01-worktree-ignored-inputs.md`, `issues/README.md`,
  `skills/1c-contour/SKILL.md`, `tickets/unica-018-dsh-030/06-unica-daemon-locale.md`,
  `tickets/unica-018-dsh-030/06-evidence/{daemon-locale-tests.log,final-checks.md,pilot-fetch.md}`
  и `tickets/unica-018-dsh-030/04-erp-demo-smoke.md` (правка блокера T6).
  Живой `fetch`-протокол T6 — в `06-evidence/pilot-fetch.md`; его повтор
  после merge — в `04-evidence/unica-smoke.md`;
- **собственный вклад T4** — только протоколы/отчёт: `04-erp-demo-smoke.md`
  и `04-evidence/{preconditions,unica-smoke,testpilot-smoke,contour-smoke,rollback,final-checks}.md`;
  исходников/кода T4 не добавляет.

После коммита протоколов `git status --short` в worktree — пусто
(`git status --porcelain` без изменений; `lib/` в `.gitignore`).

Исторические отчёты не изменены:

```sh
$ git diff --name-only ddf0b3f..HEAD -- \
    docs/ops/unica-015-update.md docs/ops/unica-016-update.md docs/migration-map.md
(пусто, exit 0)
```

На базе T4 (`3199a5a`) приёмочного протокола нет:

```sh
$ git ls-tree -r --name-only 3199a5a -- tickets/unica-018-dsh-030 | grep 04-evidence
(пусто, exit 1)
```

## Механические гейты паков

Установленных паков нет (`.agents/packs` отсутствует) — гейтов ноль.
