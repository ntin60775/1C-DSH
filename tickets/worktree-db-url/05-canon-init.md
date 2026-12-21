# Тикет 5 — Канон и напоминание init

Срез: Г7 и Г8 спеки «Адрес 1c-db в ворктри» — скиллы и справка дают
правило адреса, `init_worktree.sh` печатает условное напоминание,
механика стартера не меняется.

Блокеры: 1.

## Демо-путь

Четыре файла канона (`1c-db-data`, `1c-unica-worktree`,
`1c-test-contour`, `contour-components`) называют правило: свой
действительный факт или объявленный `db-share`, основное дерево — только
самому основному дереву, явный адрес проверяется вместе с каналом, отказ
называет исполнимую команду подъёма. `init_worktree.sh` печатает
напоминание для обычного запуска и для `--share-base`, `contour.local.json`
не копирует.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К5.1 | Г7 | tickets/worktree-db-url/05-evidence/canon.log | probe tickets/worktree-db-url/05-evidence/canon.log | `python3 tests/test_worktree_canon.py` exit 0; в `skills/1c-db-data/SKILL.md` (REST-раздел), `skills/1c-unica-worktree/SKILL.md`, `skills/1c-test-contour/SKILL.md`, `docs/reference/contour-components.md` нет безусловного «читай `1c_db.url` из `contour.json`» и есть слова правила Г1 и исполнимая команда подъёма; `python3 scripts/lint_skill_frontmatter.py` exit 0; `python3 tests/test_unica_worktree_skill.py` exit 0; проверка имён по `.forbidden-names.txt` чиста; `python3 .agents/skills/kb-search/gitmark.py lint --strict` exit 0. На базовом коммите критерий красный |
| К5.2 | Г7 | tickets/worktree-db-url/05-evidence/canon-acceptance.md | probe tickets/worktree-db-url/05-evidence/canon-acceptance.md | В файле записана приёмка формулировок канона оператором: дата, названные четыре файла, итог «принято» или перечень правок с их внесением |
| К5.3 | Г8 | tickets/worktree-db-url/05-evidence/init.log | probe tickets/worktree-db-url/05-evidence/init.log | `python3 tests/test_init_worktree.py` exit 0: строка напоминания в выводе для обычного запуска (без своего стенда и без `db-share` адрес появится после подъёма своего стенда, исполнимая команда) и для `--share-base` (адрес даёт владелец), `contour.local.json` не скопирован; Охранник (источник: Г8 — механика стартера не меняется): `python3 tests/test_start_1c_db.py` exit 0, факт с `root`, реестр порта; `git diff --name-only` — правок в `scripts/start_1c_db.sh` нет. На базовом коммите критерий красный |

## Носители

`skills/1c-db-data/SKILL.md`, `skills/1c-unica-worktree/SKILL.md`,
`skills/1c-test-contour/SKILL.md`, `docs/reference/contour-components.md`,
`skills/1c-ibcmd-delivery/SKILL.md` (проверка имён, К5.1),
`scripts/init_worktree.sh`, `tests/test_worktree_canon.py` (новый),
`tests/test_init_worktree.py`, `tests/test_unica_worktree_skill.py`.

## Не входит

Механика `start_1c_db.sh` и `init_worktree.sh` (не меняется, кроме строки
напоминания); живая приёмка (Т6).

## Панель

Панель: reviewer-spec → minimax-high, high; reviewer-tests → minimax-high, high; reviewer-code → minimax-high, high; reviewer-kb → minimax-high, high.

Агрегат прогона 1 — в `05-evidence/panel.md`. Обязательные правки: нет
разбора расхождений; в `init.log` нет напечатанной строки напоминания;
новый кейс `test_init_worktree.py` без трассировки; `1c-unica-worktree`
называет свой стенд обязательным и теряет `db-share`. Необязательные:
проверка имён не чиста из-за унаследованной строки
`skills/1c-ibcmd-delivery/SKILL.md:155`; напоминание init не проверяет
свой факт; ещё две формулировки теряют `db-share`; маркеры
`test_unica_worktree_skill.py` без трассировки. К5.2 закрывает оркестратор
после приёмки формулировок оператором.

## Расхождения (разбор прогона)

Панель прогона 1: обязательные правки 1–5 и необязательные 6–10 закрыты
в этом проходе. К5.2 (файл `canon-acceptance.md`) — вне среза воркера:
файл заполняет оркестратор после приёмки формулировок оператором.

- Нет раздела разбора расхождений — дефект оформления: раздел добавлен.
- В `init.log` нет напечатанной строки напоминания — дефект доказательства:
  на временном дереве снят фактический вывод строки для обычного запуска и
  для `--share-base`; строки внесены в `init.log`.
- Новый кейс `test_init_worktree.py` без трассировки — дефект оформления:
  добавлена `# spec:` к Г8/К5.3.
- `1c-unica-worktree` называет свой стенд обязательным — дефект канона:
  пункт 2 переписан как «свой действительный факт или годный `db-share`»;
  при `db-share` адрес даёт владелец.
- `1c-unica-worktree` теряет `db-share` в разделе канала — дефект канона:
  адрес берётся из своего действительного факта или годного `db-share`.
- Проверка имён не чиста из-за унаследованной строки
  `skills/1c-ibcmd-delivery/SKILL.md:155` — дефект поставляемого слоя:
  абзац переписан без имени объекта и хроники, полная проверка по
  `.forbidden-names.txt` даёт ноль совпадений; лог и носители обновлены.
- Напоминание init не учитывает состояние дерева — дефект: init берёт
  исход `resolve_db`; для свежего дерева печатает команду своего стенда,
  для `db-share` — владельца, для своего факта — адрес факта. Тесты
  добавлены.
- `1c-unica-worktree` теряет `db-share` в строке «строки базы только со
  своим стендом» — дефект канона: добавлен годный `db-share`.
- `1c-test-contour` теряет `db-share` в строке про свой прокси — дефект
  канона: добавлен годный `db-share`.
- Маркеры Г7 в `test_unica_worktree_skill.py` без трассировки — дефект
  оформления: добавлена `spec:` в docstring.

## Отчёт прохода

Сделано: четыре файла канона дают правило адреса. `init_worktree.sh`
печатает напоминание по состоянию дерева. Новый
`tests/test_worktree_canon.py` и обновлённые тесты закрывают Г8.
Унаследованная строка в `skills/1c-ibcmd-delivery/SKILL.md` переписана
без имени объекта и хроники. Доказательства лежат в `05-evidence/`.

Проверки: `python3 tests/test_worktree_canon.py` exit 0. `python3
tests/test_init_worktree.py` exit 0. `python3 tests/test_start_1c_db.py`
exit 0. `python3 tests/test_unica_worktree_skill.py` exit 0. Линт
скиллов exit 0. KB `lint --strict` чистый. `pnpm test` exit 0 (575
тестов). `pnpm typecheck` exit 0. Полная проверка имён по
`.forbidden-names.txt` даёт ноль совпадений. Механические гейты паков:
паков нет. `scripts/start_1c_db.sh` не изменён.

Полный python-набор: 36 файлов из 37 прошли. `tests/test_run_e2e_sessions.py`
падает по окружению. Порт 6003 занят живым стендом чужого дерева
`/home/prog7/home/dev/work/erp-mini`. Сбой не относится к срезу тикета.

Панель: один прогон, четыре проверки. Обязательных находок 6: пять
исправлены в этом проходе. Шестая — К5.2, приёмка формулировок
оператором. Необязательных находок 5, все исправлены. Доработок воркера:
1. Запусков ролей: 7.

Наблюдение: плановых осмотров воркера — 2. Поправок — 0. Перезапусков —
0. Отклонений нет.

Открытая зацепка: К5.2. Файл `05-evidence/canon-acceptance.md` появится
после приёмки оператором.

sync: не выполнялся. Ветка принята в worktree. Вливание в `main` и push
ждут команды оператора.

Статус: ожидает приёмки оператора (К5.2); остальные критерии приняты в
ветке; вливание в `main` по команде оператора.
