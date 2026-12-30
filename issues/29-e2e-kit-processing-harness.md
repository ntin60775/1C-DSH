# e2e_kit: дескрипторы обработок и фикстура двух клиентов

- Статус: closed
- Метки: enhancement, tests, e2e
- Источник: GitHub #23
- Проекция: https://github.com/ntin60775/1C-DSH/issues/23

## Что не так

Проекты контура заново пишут один и тот же код GUI-прогонов управляемых
обработок с файловым обменом: открытие формы и ожидание префикса `form_name`,
отметка узлов дерева отбора с чтением результата через `find_rows`, ожидание
сообщений формы при `messages=None`, фикстура двух `Client(profile=...)` и
разбор XML EnterpriseData. Образец живёт вне контура (`test_vpf_exchange.py`
в erp-mini, 246 строк), поэтому ловушки testpilot каждый раз исследуют заново.

Номер локального файла — 29, а не 23, чтобы не путать ишью с локальным 23
(волна 1 `contour-lab`: доставка MCP и кэш демона Unica). GitHub #23 остаётся
проекцией этого файла.

## Что уже сделано (объём GitHub #23 сужен)

- Два канала обмена в раннере: `run_e2e.sh` принимает `--instance2` /
  `E2E_INSTANCE2` и передаёт второй профиль (`scripts/run_e2e.sh`).
- Постпроверка остатков `e2e_sweep.py` идёт в оба канала при заданном
  `--instance2` (`scripts/run_e2e.sh`, `run_sweep "$E2E_DB_URL2" ...`).
- `workflows/1c-e2e-run.dwf.ts` принимает `instance2` и проверяет журнал
  регистрации обоих серверов (коммит `2a3d9d9`).
- Реестр скилла `1c-testpilot` уже ведёт на `e1cib/app` вместо пустой
  авто-формы (коммит `4dbbf46`).

Переделка раннера, sweep и ЖР-сверки в это ишью не входит.

## Что сделать

1. Создать `scripts/e2e_kit.py` (stdlib + ленивый `import testpilot`, цель
   ~160 строк, предел 200): `E2eError(AssertionError)`, `ProcessingSpec`,
   `SPECS`, `spec_for`, `two_clients`, `open_processing`, `messages`,
   `wait_operation`, `check_tree_node`, `read_exchange_message`. Kit не
   оборачивает `find_object`/`input_text`/`click` в свой Element API и не
   запускает pytest. Полный контракт API, принципы и приложение с образцом —
   в теле проекции GitHub #23.
2. В `scripts/run_e2e.sh` добавить только `export PYTHONPATH` каталога
   `scripts` после `SELF_DIR=`, чтобы тесты проектов импортировали `e2e_kit`
   без `conftest.py`. Делать после 22 в дорожке C и до 28: в `run_e2e.sh`
   последовательно правят 24 → 22 → 29 → 28, селектор `path::test` берётся
   из 24 и проверяется вместе с kit.
3. Тесты `tests/test_e2e_kit.py` (стиль `_lib.check`/`summary`, запуск
   `python3 tests/test_e2e_kit.py`, без GUI-venv): `spec_for` (дефолт, реестр,
   нормализация имени, override), `read_exchange_message` на синтетическом
   XML (несколько типов объектов, base64-поле, порог `storage_min_len`,
   `storage_tags`, отсутствие `Body` — ошибка). Плюс тест `run_e2e.sh` на
   `PYTHONPATH` в `tests/test_run_e2e.py`.
4. Скиллы: указатель на kit и рецепт `set_check` → `find_rows` в
   `skills/1c-testpilot/SKILL.md` (сами примеры кода таблиц формы — в
   `references/cookbook.md` по ишью 21, не дублировать дважды). В
   `skills/1c-test-contour/SKILL.md` — подраздел «Обмен A↔B по GUI» на
   `two_clients` и факт о sweep/ЖР: с `--instance2` они покрывают оба канала,
   без него — только A. В `skills/1c-test-contour/references/exchange-e2e.md`
   — короткий скелет теста (~40 строк).
5. В `workflows/1c-e2e-author.dwf.ts` при необходимости принять второй
   профиль/инстанс (в `1c-e2e-run.dwf.ts` `instance2` уже есть); в расследовании
   фейла передавать оба профиля.

## Критерии приёмки

- Импорт `e2e_kit` и `read_exchange_message` работает без `profiles.yaml` и
  без импорта `testpilot` при импорте модуля.
- `spec_for` + `open_processing` открывают незнакомую управляемую обработку
  без правки кода kit; отличие формы задаётся данными дескриптора.
- `wait_operation` трактует `messages=None` как «ещё не прочитано», ошибку
  формы поднимает как `E2eError` с сообщениями и состоянием файла.
- `check_tree_node` подтверждает отметку через `find_rows` и не падает на
  `changed=null` от `set_check` колонки.
- `tests/test_e2e_kit.py` и существующие `tests/test_run_e2e*.py` зелёные,
  `e2e_kit.py` не длиннее 200 строк.

## Закрытие

Закрыто решением оператора при архитектурном аудите: отдельная библиотека
`scripts/e2e_kit.py` в контуре не создаётся.

- Новый исполняемый Python-скрипт нарушает правило оператора «новый код
  с нуля не на Python» (`~/.agents/AGENTS.md`, раздел «Язык скриптов»),
  которое прямо цитирует ишью 28.
- Проверка установленного testpilot 1.11 показала, что большая часть
  предлагаемого API уже встроена в сам пакет: фикстура `testpilot_users` и
  маркер `testpilot_users(role=...)` для нескольких профилей, метод
  `client.wait_until(description, probe, condition=...)`, готовая
  `get_user_message_texts()`. Открытие формы через `e1cib/app` уже есть в
  `skills/1c-testpilot/SKILL.md`.
- Не встроены в testpilot только рецепт отметки узла дерева, приём разбора
  XML EnterpriseData и скелет теста обмена. Они перенесены в ишью 21 как
  файлы рецептов скиллов (`references/exchange-e2e.md` и указатели в
  `1c-testpilot`), которые проект копирует себе. Правка `PYTHONPATH` в
  `run_e2e.sh` отменена.
- Проекция GitHub #23 закрыта синхронно. Если общий хелпер для двух
  клиентов или EnterpriseData понадобится шире — заводить предложение в
  апстрим `ROCTUP/1c-testpilot`, а не новую утилиту контура.
