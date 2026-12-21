# Т1 — Один резолвер интерпретатора и `run_e2e.sh`

Срез: Г1, Г3, Г4 спеки «Один интерпретатор тестов testpilot и единая
команда прогона pytest». MCP-доставка, `doctor`/`init_worktree.sh` и
канон — не этот тикет.

Блокеры: нет.

## Зачем

Сейчас `run_e2e.sh` сам перебирает `TESTPILOT_PYTHON`, стандартный venv и
pipx, не читает проектный ключ и не называет выбранный интерпретатор.
Один агент запускает тесты в venv testpilot, другой получает системный
`python3` без `onec_db`. Общий резолвер делает выбор одинаковым для всех
скриптов и видимым в отчёте.

## Что делается

- В `scripts/contour_paths.py` добавляется резолвер интерпретатора
  testpilot по правилу спеки: `1c.testpilot.python` из `contour.json`,
  затем `TESTPILOT_PYTHON`, затем существующие стандартные пути venv и
  pipx. Выбор и проверка разделены: возвращаются путь-кандидат, источник
  и причина отказа; явно заданный негодный путь не подменяется, битый
  `contour.json` не читается молча, раскладка читается по общему правилу
  `.dsh/1c` → `.dsh`.
- `scripts/run_e2e.sh` получает интерпретатор резолвером, печатает путь и
  источник, проверяет импорт `pytest`, `onec_db`, `testpilot` до запуска
  pytest, не доустанавливает пакеты и кладёт путь с источником в
  `E2E_SUMMARY_JSON` полями `python` и `python_source`.
- Тесты обновляются: фейковые интерпретаторы для матрицы резолвера и
  прогона, реальное git-ворктри в фикстурном репозитории с нестандартным
  значением ключа, прежние сценарии сеансов остаются зелёными.

## Демо-путь

В тестовом git-ворктри `.dsh/1c/contour.json` указывает на нестандартный
Python; `bash scripts/run_e2e.sh main tests/e2e` печатает
`→ интерпретатор testpilot: <путь> (<источник>)`, запускает pytest именно
этим интерпретатором, а в `E2E_SUMMARY_JSON` несёт `python` и
`python_source`. Явно негодный путь и битый `contour.json` дают exit 2 с
именем источника/файла; интерпретатор без `onec_db` — exit 2 с именем
модуля и подсказкой установки.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К1.1 | Г1 | tickets/worktree-test-python/01-evidence/resolver-matrix.log | probe tickets/worktree-test-python/01-evidence/resolver-matrix.log | `python3 tests/test_testpilot_python.py` exit 0: пустой ключ и пустая переменная — «не задано»; JSON-форма ключа `"1c": {"testpilot": {"python": "..."}}`; матрица приоритетов (ключ важнее env, env без ключа, venv затем pipx по существованию); относительный путь от корня и `~`; отсутствие выбора по `PATH`; существующий нечитаемый `.dsh/1c/contour.json` не уступает `.dsh`; несуществующий и неисполняемый явный путь дают отказ с источником и путём без перехода к следующему, кандидат — этот путь; битый `contour.json` — отказ с именем файла, кандидат — по оставшимся источникам; исчерпание источников — отказ с подсказкой `scripts/install_testpilot.sh`, кандидат — стандартный venv; раскладки `.dsh/1c`/`.dsh`; `python3 tests/test_contour_paths.py` exit 0; на базовом коммите резолвера нет — тест падает |
| К1.2 | Г3 | tickets/worktree-test-python/01-evidence/run-e2e-custom-python.log | probe tickets/worktree-test-python/01-evidence/run-e2e-custom-python.log | `python3 tests/test_run_e2e.py` exit 0: путь и источник печатаются до запуска pytest и попадают в `E2E_SUMMARY_JSON` полями `python`/`python_source`; явно негодный путь при живом стандартном venv даёт exit 2 без подмены; битый `contour.json` — exit 2 с именем файла; при отсутствии `pytest`, `onec_db` или `testpilot` — exit 2 с именем интерпретатора, именем недостающего модуля и подсказкой; вызовов `pip install` при прогоне нет; на базовом коммите выбора по ключу, печати до pytest и этих полей нет — тест падает |
| К1.3 | Г4 | tickets/worktree-test-python/01-evidence/worktree-run.log | probe tickets/worktree-test-python/01-evidence/worktree-run.log | В фикстурном git-репозитории создано настоящее ворктри; его `.dsh/1c/contour.json` задаёт нестандартное значение `1c.testpilot.python`; `run_e2e.sh` запускает pytest именно этим интерпретатором (фейковый интерпретатор пишет свой путь в файл результата), а не системным `python3`, стандартным venv или значением основного дерева; путь назван в отчёте; на базовом коммите ключ не читается — тест падает |
| К1.4 | Г3 | tickets/worktree-test-python/01-evidence/run-e2e-sessions.log | probe tickets/worktree-test-python/01-evidence/run-e2e-sessions.log | Инвариант (источник: `tests/test_run_e2e_sessions.py`, шапка `invariant:`; `docs/plans/e2e-client-lifecycle.md`, «Критерии готовности» Г8 — одна сводка, деление сеансов, сбор упал — прогон не теряется, глоб без совпадений — exit 2): `python3 tests/test_run_e2e_sessions.py` exit 0 после перевода теста на фейковый интерпретатор с импортами |

Разбор расхождений: не было — прогоны критериев К1.1–К1.4 совпали
с ожидаемым результатом; замечания панели ревью исправлены в той же ветке.

## Носители

`scripts/contour_paths.py`, `scripts/run_e2e.sh`,
`tests/test_testpilot_python.py` (новый), `tests/test_run_e2e.py`,
`tests/test_run_e2e_sessions.py`.

## Не входит

MCP-доставка (Т2), `doctor` и `init_worktree.sh` (Т3), канон и шаблон
(Т4), живой прогон на 1С-базе.

## Панель

Панель: reviewer-spec → minimax-high, high; reviewer-tests → minimax-high,
high; reviewer-code → minimax-high, high; reviewer-kb — пропуск:
KB-документы не менялись.

Агрегат прогона 1 — в `01-evidence/panel.md`. Обязательные правки:
исполняемость стандартных путей, разбор расхождений в тикете, полный
вывод `worktree-run.log`, трассировка `spec:` у новых кейсов Г1, Г3, Г4.
Необязательные: явный отказ на нестроковый ключ, дубль
`_testpilot_contour`/`find_input`, повторная проверка `-x` в
`run_e2e.sh`, потерянная причина отказа импорта. Все исправлены.

## Отчёт прохода

Сделано: резолвер интерпретатора testpilot в `scripts/contour_paths.py`,
`scripts/run_e2e.sh` на нём, тесты матрицы и ворктри, доказательства в
`01-evidence/`.

Проверки: `python3 tests/test_testpilot_python.py` exit 0;
`python3 tests/test_contour_paths.py` exit 0;
`python3 tests/test_run_e2e.py` exit 0;
`python3 tests/test_run_e2e_sessions.py` exit 0; `pnpm test` exit 0
(26 файлов, 586 тестов); `pnpm typecheck` exit 0; весь python-набор
(все `tests/test_*.py`) exit 0; линт скиллов и KB `lint --strict` чисто;
проверка имён по `.forbidden-names.txt` — в поставляемом слое одно
срабатывание `skills/1c-ibcmd-delivery/SKILL.md:155`, оно есть на базе и
файл тикетом не тронут. Механические гейты паков: паков нет
(`.agents/packs` отсутствует). Проверки prod тикетом 01 не названы.

Панель: один прогон, три проверки (соответствие спеке, тесты, код);
обязательных находок 5, необязательных 4 — все исправлены. Доработок
воркера: 1. Запусков ролей: 6 (исполнитель 1, механик 2, ревью 3).

Наблюдение: плановых осмотров воркера — 1 (через 5 минут: коммит
5b926ca, изменён `scripts/run_e2e.sh`, целевая ветка ушла с f5b5cac на
d7e7830); отклонение — изменилась целевая ветка до автоприёмки; оператор
выбрал продолжать, текущий main влит в ветку тикета (228eb12); поправок
— 0; перезапусков — не запускались (инструмента прерывания нет,
потребность не возникла).

Открытых зацепок нет.

sync: origin настроен; ветка в main не влита и не отправлена — по команде
оператора.

Статус: принят 21.12 (ветка worktree-test-python-01; в main не влит).
