# T2 — Unica 0.18: пины, 12 инструментов и канон

Срез: Г1 (пины Unica), Г2 (минимум DSH в `docs/UNICA.md`), Г3 спеки
«Обновление контура 1C-DSH до DSH 0.3.0-rc.2»; Г7/Г8 вынесены в T5.
Профиль `web`, установка testpilot и живой смоук — не этот тикет.

Блокеры: нет.

## Демо-путь

`unica.yaml` называет `v0.18.0`/`0.18.0`/`bsl-analyzer 0.4.8`/
`v8-runner 0.19.14`/`min 0.18.0`; `python3 tests/test_unica_ping.py` и
`python3 tests/test_doctor.py` зелёные с 12 инструментами, включая
`dependencies.install`; канон перечисляет 12 инструментов в legacy-режиме
и 12/9 для клиента с Tasks; `docs/UNICA.md` требует DSH `0.3.0-rc.2+`.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К2.1 | Г1, Г2 | tickets/unica-018-dsh-030/02-evidence/unica-yaml.txt | probe tickets/unica-018-dsh-030/02-evidence/unica-yaml.txt | `unica.yaml`: `tag: v0.18.0`, `unica: 0.18.0`, `bsl-analyzer: 0.4.8`, `v8-runner: 0.19.14`, `min: 0.18.0`; `docs/UNICA.md` требует DSH `0.3.0-rc.2+`, старый минимум `0.2.2-rc.2 и новее` отсутствует; `python3 tests/test_unica_versions.py` exit 0; на базе старые пины и минимум DSH |
| К2.2 | Г3 | tickets/unica-018-dsh-030/02-evidence/unica-ping.log | probe tickets/unica-018-dsh-030/02-evidence/unica-ping.log | `scripts/unica_ping.py`: `REQUIRED_VERBS` — 12 инструментов (9 базовых, включая `dependencies.install`, и 3 `task.*`); в артефакте вывод `python3 tests/test_unica_ping.py` exit 0 и названа проверка `dependencies.install`; на базе 11 инструментов и тест «ровно 11» |
| К2.3 | Г3 | tickets/unica-018-dsh-030/02-evidence/doctor-tests.log | probe tickets/unica-018-dsh-030/02-evidence/doctor-tests.log | `tests/test_doctor.py` и `tests/unit/unica-name.spec.ts` обновлены под 12 инструментов и разбор `dependencies.install`; `python3 tests/test_doctor.py` и `pnpm test` exit 0; на базе новые проверки красные |
| К2.4 | Г3 | tickets/unica-018-dsh-030/02-evidence/canon-grep.txt | probe tickets/unica-018-dsh-030/02-evidence/canon-grep.txt | `docs/UNICA.md`, `docs/ops/unica-watch.md`, `skills/1c-contour/SKILL.md`, `skills/1c-unica-artifacts/SKILL.md`, `templates/agents-section.md` называют 12 инструментов legacy, 12 для клиента без Tasks (с квитанцией долгого вызова) и 9 для клиента с Tasks; `fetch`/`fetch.accept`/`fetch.drop` — операции `unica.run`; `readOnlyHint` — аннотация MCP-каталога, в определения DSH не пробрасывается; на базе старые 11 и нет `fetch*` |

## Носители

`unica.yaml`, `scripts/unica_ping.py`, `scripts/doctor.py`,
`tests/test_unica_ping.py`, `tests/test_doctor.py`,
`tests/unit/unica-name.spec.ts`, `docs/UNICA.md`,
`docs/ops/unica-watch.md`, `skills/1c-contour/SKILL.md`,
`skills/1c-unica-artifacts/SKILL.md`, `templates/agents-section.md`,
`tests/test_unica_versions.py`.

## Не входит

Долг моста и ишью поставщику (T5), установка testpilot и скилл testpilot
(T3), доставка helper (T3), живой смоук и профиль (T4), поддержка Unica
0.17 (снята решением оператора), локальный патч/PR Unica.

## Отчёт прохода

Сделано: пины Unica в `unica.yaml` — `v0.18.0`/`0.18.0`/`bsl-analyzer 0.4.8`/
`v8-runner 0.19.14`/`min 0.18.0`; `scripts/unica_ping.py` ждёт 12 инструментов
(9 базовых, включая `dependencies.install`, и 3 `task.*`), `scripts/doctor.py`
проверяет тот же набор через ping; `tests/test_unica_ping.py`,
`tests/test_doctor.py`, `tests/unit/unica-name.spec.ts` обновлены;
канон (docs/UNICA.md, docs/ops/unica-watch.md, skills/1c-contour/SKILL.md,
skills/1c-unica-artifacts/SKILL.md, templates/agents-section.md) называет
12 инструментов в legacy-режиме, 12/9 для клиента с Tasks и без, операции
`fetch*` как `unica.run`, `readOnlyHint` как аннотацию MCP-каталога;
`docs/UNICA.md` требует DSH `0.3.0-rc.2+`. Доказательства — в `02-evidence/`.

Проверки: `python3 tests/test_unica_ping.py`, `python3 tests/test_doctor.py`,
`python3 tests/test_unica_versions.py` exit 0; `pnpm test` exit 0
(25 файлов, 539 тестов); `pnpm typecheck` exit 0; линт скиллов и
KB `lint --strict` чисто; проверка `.forbidden-names.txt` чисто.
Механические гейты паков: паков нет, гейтов ноль. Краснота новых проверок
на базе 554c56c показана фактическими прогонами (см. `doctor-tests.log`).

Панель: reviewer-spec → cash-plan-high, high; reviewer-tests → cash-plan-high, high; reviewer-code → cash-plan-high, high; reviewer-kb → cash-plan-high, high.
Находки: P1 нет. P2: неверный exit-код в `canon-grep.txt` и пустой вывод
`git diff` в `doctor-tests.log` — доказательства пересобраны; новые проверки
`unica-name.spec.ts` были зелёными на базе — добавлен тест-сверка каталога
ping с разбором глаголов (`f85e39a`), краснота на базе показана прогоном;
P3: неподтверждённый пример Vanessa Automation в шаблоне убран (`f85e39a`).
Доработок воркера: 1.

sync: origin настроен, push целевой ветки — после merge.

Статус: влит 17.12.
