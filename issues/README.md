# Ишью — локальный трекер

Ишью — отдельный запрос на улучшение или дефект вне среза юнита. Источник истины — этот каталог: markdown под git. Платформенные ишью (GitHub, GitLab, Bitbucket) — опциональная проекция при наличии remote, не второй источник; ветки «если remote иначе» нет.

## Файл

Один ишью — один файл `issues/NN-<slug>.md`: `NN` — номер в трекере, `<slug>` — короткое имя через дефис. Новый ишью берёт следующий свободный номер; платформенный номер на имя файла не влияет — он живёт в шапке. Шапка после заголовка:

- `Статус:` — `open` или `closed`;
- `Метки:` — через запятую; нет меток — `—`;
- `Источник:` — отчёт, тикет, сессия или `GitHub #N`;
- `Проекция:` — URL платформенного ишью; нет проекции — `—`.

Тело — что не так и что сделать; ссылка на доказательство вместо пересказа.

## Индекс

Одна строка на файл: `- [NN — заголовок](NN-slug.md) — open; метки: bug`. Новый ишью добавляет строку; закрытие меняет статус в файле и в строке.

## Ишью

- [01 — Ворктри 1С: скрипт инициализации не переносит все локальные входы](01-worktree-ignored-inputs.md) — closed; метки: bug
- [02 — Unica 0.18: bsl-analyzer не докачивается сам, doctor не сверяет артефакты с манифестом](02-unica-bsl-analyzer-doctor.md) — closed; метки: bug
- [03 — Ворктри 1С: прогон pytest требует venv тестпилота, команда не воспроизводится между агентами](03-worktree-test-python.md) — closed; метки: bug
- [04 — Поставка расширения: навыки вели на unica.run push, push падает на Form.xml](04-push-vs-ibcmd-extension.md) — closed; метки: bug
- [05 — Ворктри 1С: init_worktree оставляет профиль testpilot для неперенесённой базы](05-worktree-init-secondary-base-profile.md) — closed; метки: bug
- [06 — После мержа тикета основная тестовая ИБ остаётся со старой версией расширения](06-post-merge-main-infobase.md) — open; метки: enhancement
- [07 — Unica не создаёт CommandModule.bsl команд объекта метаданных](07-unica-commandmodule-bsl.md) — open; метки: bug
- [08 — Unica command.set не задаёт Group: команды раздела получают неверную группу](08-unica-command-group.md) — open; метки: bug
- [09 — Unica не умеет включать видимость подсистемы расширения в командном интерфейсе](09-unica-subsystem-visibility.md) — open; метки: bug
- [10 — Unica item.add не создаёт ProgressBarField (ПолеИндикатора)](10-unica-progressbar-field.md) — open; метки: bug
- [11 — Unica: у CommonCommand нельзя задать Group/синоним и удалить команду](11-unica-commoncommand.md) — open; метки: bug
- [12 — unica-source-gate блокирует чтение src через sed как запись](12-source-gate-blocks-sed-read.md) — closed; метки: bug
- [13 — Гейт visible-launch блокирует pgrep по тексту команды](13-visible-launch-gate-false-positive.md) — closed; метки: bug
- [14 — Ворктри до подъёма своего стенда смотрит 1c_db.url в основную ИБ](14-worktree-db-url-main.md) — closed; метки: bug
- [15 — Сессия стартует с погашенным 1c-db: MCP-инструменты не смонтированы до ручного подъёма](15-1c-db-proxy-not-started.md) — open; метки: enhancement
- [16 — 1С: post-merge bsl-анализ и review-worktree для Unica Designer](16-post-merge-analyzer-designer-review.md) — open; метки: enhancement
- [17 — Список модулей testpilot продублирован в doctor, init_worktree и run_e2e](17-testpilot-module-list-duplication.md) — closed; метки: enhancement
- [18 — Идентификатор поставки контура: коммит вместо статичной версии и памятка по тегам](18-contour-identity-commit.md) — closed; метки: enhancement
- [19 — Unica не задаёт HorizontalStretch группе формы и AutoMaxWidth поля без пересоздания](19-unica-form-group-stretch.md) — open; метки: bug
- [20 — Общий реестр ограничений Unica и эскалаций: классы из контура, различия из проекта](20-unica-escalation-registry.md) — open; метки: enhancement
- [21 — Кулинарная книга 1С: примеры кода для таблиц формы и testpilot](21-cookbook-form-table-examples.md) — open; метки: documentation, enhancement
- [22 — Токенизированный канал 1c-db в e2e: ложный комментарий о raw-режиме, маскировка имён ошибок NER и жизненный цикл прокси](22-e2e-token-channel-and-proxy-lifecycle.md) — open; метки: bug, e2e, 1c-db, анонимизация, оркестрация
- [23 — Волна 1 contour-lab: доставка MCP по роли и кэш проверки демона Unica](23-wave1-mcp-subagents-and-unica-daemon-cache.md) — open; метки: enhancement, tokenomics, contour-lab
- [24 — Волна 2 contour-lab: селектор pytest path::test в run_e2e.sh](24-wave2-run-e2e-pytest-selector.md) — open; метки: bug, tests, contour-lab
- [25 — Волна 3 contour-lab: вес постоянного контекста и границы строк в гейтах](25-wave3-context-slim-and-gate-line-spans.md) — open; метки: bug, tokenomics, contour-lab
- [26 — Волна 4 contour-lab: честные гейты стиля, носителя и допуска без скана дерева](26-wave4-honest-style-gates-pre-execute.md) — open; метки: bug, performance, tokenomics, contour-lab
- [27 — Волна 5 contour-lab: гейт анализатора по диффу и механическая приёмка до ревью](27-wave5-analyzer-diff-gate-before-delivery.md) — open; метки: enhancement, quality, contour-lab
- [28 — Волна 6 contour-lab: чистая тестовая копия, красный на базе и приёмка без перезапусков](28-wave6-test-copy-red-on-base-and-headless.md) — open; метки: enhancement, tests, quality, contour-lab
- [29 — e2e_kit: дескрипторы обработок и фикстура двух клиентов](29-e2e-kit-processing-harness.md) — open; метки: enhancement, tests, e2e
- [30 — Процессный скилл УТР из поставки OntoShip не проходит линтер слотов DSH](30-process-skill-sutr-frontmatter.md) — closed; метки: bug, upstream

## Очередь

Порядок задают зависимости по коду и общие файлы, а не только эффект на разработку. Три дорожки (A, C, D) идут параллельно; внутри дорожки A и C порядок обязателен.

**Дорожка A — гейты и анализатор (`src/`):**
1. **25** — убрать список холодных нарушений из ответов гейтов, диапазоны строк через `git diff`, `BSL_SCAN_PREFIXES`, сжатие `agents-section.md` с сохранением маршрута `ibcmd` и единой нормой по `1c-bsl-review-standards`, тест согласованности поставки из 04. Парное в OntoShip: локальное 49.
2. **26 — строго после 25** (общие `edits.ts`, `bsl-style.ts`, `bsl-module.ts` и векторы; 26 запрещает две реализации разбора строк). План `unica.apply` в `pre-execute` (`deny`), запрет `post-execute block` после записи, конец скану дерева `.bsl`, ошибка вместо тихого `accept` при сбое чекера, правки `doc`/`search`, замка ИБ и видимого запуска. Парное в OntoShip: локальное 50.
3. **27 — после 26 и 16.** Шаг `stage: post-merge` на main объявляет 16; 27 встраивает в него фильтр диагностик по изменённым строкам и координатор с очередью 1 и кэшем по sha256. Вторую точку вызова анализатора не создавать. Проверка кэша рантайма по манифесту уже сделана в закрытом 02 — 27 переиспользует её и не дублирует. Остальное в 27: `--diff` в `bsl_review_join.py`, правка `1c-bsl-review-standards`, подключение проверки готовности рантайма к вердикту гейта. Парное в OntoShip: локальное 51 (трактовка — на рубеже юнита до подписи закрытия человеком, см. текст 27).
- **20** — отдельный юнит по плану внутри ишью (файла спеки в `docs/plans/` пока нет, строка «план готов» относилась к плану в ишью). Файл эскалаций 25 и 26 не трогают. Удобнее вести после 26, чтобы встраивать классы в итоговый `pre-execute` один раз. Апгрейд Unica снимает классы из 20.

**Дорожка C — тестовый раннер и e2e (один `run_e2e.sh`, только последовательно):**
1. **24** — разрешить `path::test` в проверке `probe` в `run_e2e.sh`, 4 теста, канон `1c-test-contour` (`1c-project-bootstrap` не трогать — там нет упоминаний `::`). Парное в OntoShip: локальное 48 (форма `pytest путь::тест` в валидаторе критериев).
2. **22** — `--recycle-proxy` в `start_1c_db.sh` (один общий путь подъёма прокси, без второго механизма), `executed`/`complete` в `E2E_SUMMARY_JSON` (согласовать с отчётом 28), канон оракулов токен-канала и запрет `parse_pairs`, маскировка `Pwd=` в `ps`, подсказки `anon-gate`. Комментарий канала и проверка PID прокси уже сделаны (`9ad8d87`).
3. **29 (`e2e_kit`, бывший GitHub #23)** — `scripts/e2e_kit.py` и указатели в скиллах; в `run_e2e.sh` добавляет `PYTHONPATH` и не переписывает двухканальный sweep/ЖР.
4. **28 — после 24 и общей `ibcmd`-обёртки из 06** (28 запрещает третью реализацию импорта). Отключение регламентных заданий на копии ворктри в `start_1c_db.sh`, полный `ibcmd` и пробы готовности копии (п. 1 ч. 2 в скилле `1c-ibcmd-delivery` уже сделан), режим «база → кандидат → зелёный» с `baseRef`/`headTree`, headless-first и один клиент. Меняет только копию ворктри и не трогает основную ИБ. С 22 синхронизировать `start_1c_db.sh` и `1c-test-contour`, с 25 — `agents-section.md`. Парное в OntoShip: локальное 52.

**Дорожка D — post-merge 1С и обзор кода (06 + 16, один юнит, разные тикеты):**
- Ядро OntoShip уже даёт шаг `stage: post-merge` в основном checkout с откатом merge при красном результате (`skills/ship/SKILL.md` в `ontoship-ntin`). Механизм заново не проектировать, только объявить гейты пака 1C-DSH.
- **06** — общая обёртка поставки расширения через `ibcmd` (останов стенда, полный `config import --extension` без `--partial`, `apply --extension --force`, сверка поколения/версии, пароль без эха) + навыки и приёмка. Эту обёртку переиспользует 28 для ворктри-копии. Основную ИБ обновлять только после зелёного анализа.
- **16 (проекция GitHub #37)** — post-merge гейты пака 1C-DSH в одном порядке: (1) `unica.check` по изменённым модулям на main, (2) обновление основной ИБ из 06, (3) `Статус: влит` и удаление ворктри (с остановом сервиса анализатора и сносом `.build/unica`). Отдельный тикет этого юнита — скрипт review-worktree для Unica Designer (`HEAD=base`, рабочая копия и индекс = `tip` по refs `refs/ontoship/review/...`, только для просмотра).
- **Точка запуска `unica.check` (решение оператора, принято):** только на main после слияния в шаге `stage: post-merge`, до `Статус: влит` и удаления ворктри. Фильтр строк и координатор вызова даёт 27 внутрь шага 16. Перед доставкой в копию ворктри и экранными тестами (28) работают только быстрые гейты 25/26 без индекса BSL; требование 28 ставить анализатор перед тестами снято этим решением. Переключение точки вызова в рантайме не вводится.

**Независимые задачи (параллельно любой дорожке):**
- **23** — доставка MCP субагентам по явному ключу `contour.json`: в `SessionHeader` нет имени роли `spawn_role`, есть только `origin: 'subagent'` и `agentPreset`. Кэш положительной проверки демона Unica на 20–30 с без кэширования ошибок (`src/unica-daemon.ts`). С 26 пересекается только точка вызова в `src/index.ts` — коммитить последовательно. Парное в OntoShip: локальное 47.
- **15** — стенд/прокси `1c-db` при старте сессии: команда подъёма уже подсказывается в контексте (`standNote` в `src/delivery/config.ts`) и в `doctor.py`. Закрыть как решённое подсказкой либо сделать только явный opt-in ключ автоподъёма. С `--recycle-proxy` из 22 не смешивать.
- **21** — `references/cookbook.md` в `skills/1c-testpilot` и `skills/1c-contour` с кодом примеров для таблиц формы. Существующие строки `SKILL.md` не переписывать; включить рецепт `set_check` → `find_rows` по проверенным фактам GitHub #23, с указателем из `SKILL.md`.

**Ждёт Unica (вне активной очереди; все проекции upstream открыты, релизов после v0.18.0 нет):**
- **07, 08, 09** — одно апстрим-ишью `IngvarConsulting/unica#3763`, закрываются вместе после релиза с фиксом. Контурные рецепты и якорный тест уже стоят.
- **10 (`#3764`), 11 (`#3765`), 19 (`#3770`)** — то же правило. После апгрейда Unica: снять рецепт в `skills/1c-contour` и `docs/UNICA.md`, обновить `tests/test_unica_surface_limits.py`, закрыть ишью и деактивировать класс в 20 (если реестр уже внедрён).
- **GitHub #35** (плагин-мост Unica, `IngvarConsulting/unica#3742`, `resolveReconnectPolicy`) — ждём апстрим, локально не патчим. Триггер пересмотра: релиз Unica с фиксом, выход стабильного DSH 0.3.0 или пропажа инструментов `unica`.

Парные ишью OntoShip (`ontoship-ntin`): локальные 47–52 имеют статус `open` и лежат только в рабочем дереве (в GitHub не заведены).

**Глобальный УТР:** скилл `simplified-technical-russian` полностью вынесен из
OntoShip в отдельный репозиторий
`/home/prog7/home/dev/personal/simplified-technical-russian` (GitHub
`ntin60775/simplified-technical-russian`). На машине его подключает ссылка
`~/.agents/skills/simplified-technical-russian`; старые проектные копии
перенесены в архив.

Закрыты: 01, 02, 03, 04, 05, 12, 13, 14, 17, 18, 30.

## Ждёт Unica

Ждёт Unica (контурная часть сделана, юнит `unica-surface-limits` закрыт): 07, 08, 09 (проекция — `IngvarConsulting/unica#3763`), 10 (`#3764`), 11 (`#3765`), 19 (`#3770`).
