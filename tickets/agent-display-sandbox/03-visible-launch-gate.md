# T3 — Гейт видимого запуска и канон

Срез: пункты 7–8 спеки «Песочница агента». Новый гейт `visible-launch`
блокирует прямой запуск клиента 1С на видимом экране; канон и счётчики
гейтов приводятся к новому дефолту.

Блокеры: T1 (невидимый дефолт), T2 (гейт эффективного desktop).

## Демо-путь

Векторы гейта: `1cv8c ENTERPRISE`, `1cv8 /F` без токена, `DEBUG`,
обёрнутый `env … 1cv8`, `v8-runner launch` не-designer → deny;
`start_1c_db.sh … --visible`, `ibcmd` → allow. `pnpm test` и корпус
паритета зелёные, таблица `docs/dsh-gates.md` называет новый гейт.

## Критерии приёмки

1. **Прямой запуск клиента — deny.** Гейт ловит `1cv8` и `1cv8c` (включая
   `.exe`, абсолютный путь к платформе, обёртки `env`/`timeout`/`distrobox`)
   с любым режимом: `ENTERPRISE`, `DEBUG`, без токена режима. База: гейта
   нет, `no-designer` ловит только токен `DESIGNER`.
   — Артефакт: векторы `tests/vectors/visible-launch.json`, решение `deny`
   с кодом `visible-launch`.
2. **Стартер и пакетные команды — allow.** `start_1c_db.sh` (включая
   `--visible`/`--headless`), `ibcmd`, чтение (`strings … | grep 1cv8`) не
   блокируются. База: новый гейт отсутствует (инвариант после реализации).
   — Артефакт: векторы allow, зелёный юнит.
3. **`v8-runner launch`.** Не-designer клиент → deny; designer-клиент
   по-прежнему закрыт `no-designer` (инвариант). База: `v8-runner launch`
   не-designer проходит.
   — Артефакт: вектор и код причины.
4. **Регистрация и охрана состава.** Код причины `visible-launch` в
   `src/contract.ts`; гейт подключён в `src/index.ts`; `tests/parity`
   (список гейтов, `MARKERS`, `blockClasses`) и `docs/dsh-gates.md`
   согласованы; счётчики в `README.md` и `docs/ops/continue.md` обновлены.
   База: гейта нет, счётчики 11/12.
   — Артефакт: `pnpm test`, `docs/dsh-gates.md`, грепы счётчиков.
5. **Канон.** `skills/1c-testpilot` attach-рецепт переведён на
   `start_1c_db.sh --visible`; `skills/1c-test-contour`, `skills/1c-db-data`,
   `skills/1c-unica-worktree`, `src/gates/anon.ts`,
   `skills/1c-project-layout/templates/e2e/test_contour_basics.py` называют
   новый дефолт; `--headless` — принятый, не обязательный; старый пул 97–99
   убран из шаблона и скилла. База: старые тексты.
   — Артефакт: грепы ключевых фраз, `lint_skill_frontmatter`, живой запуск
   по обновлённому канону.
6. **Видимый запуск человека.** `start_1c_db.sh … --visible` не блокируется
   и в живой пробе открывает окно на заданном дисплее. База: флага нет
   (после T1 — есть; критерий — инвариант T3).
   — Артефакт: allow-вектор и живая проба.

## Носители

`src/contract.ts`, `src/gates/` (модуль гейта), `src/index.ts`,
`src/command.ts`, `src/gates/visible-launch.ts`, `tests/vectors/visible-launch.json`,
`tests/unit/visible-launch.spec.ts`, `tests/parity/scenario.ts`,
`tests/parity/gates.spec.ts`, `tests/parity/corpus.spec.ts`, `tests/parity/classify.ts`,
`docs/dsh-gates.md`, `skills/1c-testpilot/SKILL.md`,
`skills/1c-test-contour/SKILL.md`, `skills/1c-db-data/SKILL.md`,
`skills/1c-unica-worktree/SKILL.md`, `src/gates/anon.ts`,
`skills/1c-project-layout/templates/e2e/test_contour_basics.py`,
`README.md`, `docs/ops/continue.md`.

## Не входит

Аренда и дефолт (T1), профили e2e (T2), приёмка 8 (T4), обмен (T5).

## Запись отгрузки (ship 07.12)

Принят 07.12; пробелы — P3-края парсера и неподтверждение роли спеки.

- Ветка `t3-visible-launch`; реализация и правки панели — коммиты ниже.
- Гейт `visible-launch` подключён после `no-designer`; корпус
  `tests/vectors/visible-launch.json` проигрывается `tests/parity/gates.spec.ts`
  (16 кейсов), юнит `tests/unit/visible-launch.spec.ts` — края парсера
  (`KEY=VALUE`, `bash -lc`, `sh -ec`, `&`, `--restricted`).
- Проверки: `pnpm test` 450/450, `pnpm typecheck`, python-набор, линт скиллов
  18/18 + 11/11, KB-линт чист.
- Живая проба: `start_1c_db.sh erp-demo --visible` на `:120` — окно клиента
  («Загрузка конфигурационной информации…») только на `:120`; на `:0`
  `xdotool` — 0 строк; `--stop` убрал клиента и прокси. Артефакты:
  `/tmp/t3-120-windows.txt`, `/tmp/t3-zero-windows.txt`, `/tmp/t3-120b.png`,
  `/tmp/t3-zero0.png`, `/tmp/t3-stop2.log`. Клиент не дошёл до подключения
  (база/software GL), для критерия 6 достаточно окна.
- Ревью-панель: 4/4; P1 закрыт и подтверждён tests/code; два P3-края
  эвристики (ложные deny) — пробел, не блокируют; подтверждение роли
  спеки не получено (два падения агента); отчёт — `00-review-panel-t3.md`.

Статус: влит 07.12.
