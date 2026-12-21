# Тикет 4 — Шаблон e2e-набора

Срез: Г6 спеки «Адрес 1c-db в ворктри» — `test_contour_basics.py`
разрешает адрес правилом через `$DSH_1C_ROOT/scripts/contour_paths.py`, а
не прямым чтением `contour.json`.

Блокеры: 1.

## Демо-путь

Временные деревья: шаблон в ворктри без действительного факта и без
годного `db-share` — ошибка pytest с корнем и исполнимой командой подъёма,
стенд сам не поднимает; ворктри с фактом или годным `db-share` — свой или
владельца; основное дерево — желаемый; без `DSH_1C_ROOT` — явная ошибка.
Скаффолд `e2e-baseline` — самопроверки `test_project_layout.py` зелёные.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К4.1 | Г6 | tickets/worktree-db-url/04-evidence/e2e-baseline.log | probe tickets/worktree-db-url/04-evidence/e2e-baseline.log | новый `tests/test_e2e_baseline.py` exit 0; матрица разрешения шаблона: ворктри без действительного факта и без годного `db-share` — ошибка pytest с корнем и исполнимой командой подъёма, стенд не поднимается; ворктри с действительным фактом — свой адрес; годный `db-share` — адрес владельца; основное дерево — желаемый; отсутствие `DSH_1C_ROOT` — явная ошибка без перехода на сырой `contour.json`; автоподъём при спящем прокси для разрешённого адреса сохранён; хардкода порта нет. На базовом коммите критерий красный |
| К4.2 | Г6 | tickets/worktree-db-url/04-evidence/project-layout.log | probe tickets/worktree-db-url/04-evidence/project-layout.log | Охранник (источник: существующие самопроверки `tests/test_project_layout.py`; Г6 их не отменяет): `python3 tests/test_project_layout.py` exit 0; самопроверки скаффолда `e2e-baseline` зелёные: создание набора, повтор не перезаписывает, чужой `conftest.py` не тронут, `--force`, `--dry-run`, `--remove`, охраняющая проверка «без имён проектов и хардкода портов» |

## Носители

`skills/1c-project-layout/templates/e2e/test_contour_basics.py`,
`tests/test_e2e_baseline.py` (новый), `tests/test_project_layout.py`.

## Не входит

Канон и init (Т5), живая приёмка (Т6); проектные тесты вне контура не
правятся.

## Панель

Панель: reviewer-spec → minimax-high, high; reviewer-tests → minimax-high, high; reviewer-code → minimax-high, high; reviewer-kb — пропуск: KB-документы не менялись.

Агрегат прогона 1 — в `04-evidence/panel.md`. Обязательные правки: шаблон
теряет эффективный канал адреса; автоподъём при `db-share` поднимает
стенд ворктри вместо владельца; нет разбора расхождений; новые охранники
в `tests/test_project_layout.py` без трассировки к Г6/К4.2. Необязательные:
ожидание origin пересчитано тем же `urlsplit`, краснота автоподъёма на
базе по `AttributeError` нового хелпера, краснота не привязана к
`red-on-base.log`, дубль импорта `urllib.parse`; все в срезе тикета 04.
