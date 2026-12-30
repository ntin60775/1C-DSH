---
node_type: reference
title: Инвентаризация компонентов контура 1С на DSH
service: _platform
status: active
updated: 2026-12-21
tags: [inventory, components, dsh, preset, gates, skills, delivery]
links:
  part_of: [README.md]
  documents: [../../src/index.ts, ../../src/contract.ts]
  relates_to: [../dsh-install.md, ../dsh-gates.md, ../UNICA.md, ../KD-RULES.md, ../migration-map.md]
---

# Инвентаризация компонентов контура

Единый источник состава контура: что существует, на каком носителе живёт,
как поставляется и чем адаптирован к текущей парадигме — **DSH основной
агент, контур — нативный Host-плагин**. Механики деталей не дублируются:
устройство гейтов — [dsh-gates.md](../dsh-gates.md), установка —
[dsh-install.md](../dsh-install.md), Юника — [UNICA.md](../UNICA.md),
канал КД — [KD-RULES.md](../KD-RULES.md).

Границы документа: состав и адаптация компонентов. Истории порта здесь нет
(снятый ZCode-слой — [migration-map.md](../migration-map.md), архив).
Недоделки и проблемы проектов парка — не предмет инвентаризации: у компонента
есть носитель и контракт, остальное — записи реестров и тикеты.

## Парадигма и маркеры адаптации

Компонент адаптирован к DSH, когда его носитель — нативный механизм DSH,
а не обвязка прежнего харнесса. Маркеры и охранники:

| Маркер | Носитель | Охранник |
|---|---|---|
| Гейты — события Cordis, не хуки | `src/index.ts` (адаптер), `src/contract.ts` (чистые функции) | векторы `tests/parity/`, юнит-тесты |
| Доставка — аддитив к любому пресету, отдельного пресета нет | `src/delivery/` (`planDelivery`, `mount`), `cordis.patch.yml` | `tests/unit/delivery*.spec.ts`, doctor (раздел bundle) |
| Скиллы — слоты DSH (`name`, `description`, `whenToUse`, `license`, `metadata`, invocation) | frontmatter `skills/`, `commands/` | `scripts/lint_skill_frontmatter.py` |
| Проектные паки — вендоринг в `.dsh/1c/skills`, подъём доставкой | `src/delivery/config.ts` (`skillDirs`), канон `1c-project-bootstrap` | `tests/unit/delivery.spec.ts`, doctor (`project.style-missing`) |
| Раскладка проекта — `.dsh/1c` → `.dsh`, fail-closed | `src/paths.ts` (`LAYOUT_DIRS`), `scripts/contour_paths.py` | `tests/unit/layout-t6.spec.ts`, `tests/test_contour_paths.py` |
| Состояние — `DSH_1C_STATE_DIR` | `src/state.ts`, `src/lock.ts`, `scripts/ib_lock.py` | `tests/test_ib_lock.py`, формат замка — литералы в обоих наборах |
| MCP — записи поднимает доставка на уровне проекта | `src/delivery/config.ts`, `src/delivery/index.ts` | `tests/unit/delivery-mount.spec.ts`, doctor (раздел mcp) |
| Поставка — bundle DSH (`dsh.bundle.patch`, `files`) | `package.json`, `cordis.patch.yml` | doctor (раздел bundle) |
| Нет наследия ZCode в поставляемом слое | весь поставляемый слой | `tests/unit/no-legacy.spec.ts` |

## Поставляемый слой: бандл `dsh-1c-contour`

Состав поставки — `files` в `package.json`: `lib/`, `skills/`, `commands/`,
`scripts/`, `workflows/`, `templates/`, `unica.yaml`, `cordis.patch.yml`,
локаль, иконка. Тесты и процессный слой `.agents/` не поставляются.

### Обвязка бандла

| Носитель | Роль |
|---|---|
| `package.json` | манифест `dsh-1c-contour`, `dsh.bundle.patch`, состав `files` |
| `cordis.patch.yml` | одна строка профиля `1c-contour` (плагин контура) |
| `unica.yaml` | пин поставки Юники: тег скиллов, ядро, `bsl-analyzer`, `v8-runner`, минимальное ядро |
| `locale/`, `icon.svg` | локаль и иконка бандла |
| `src/` → `lib/` | сборка TS; живая сессия держит загруженное поколение модулей |

### Ядро плагина (`src/`)

| Модуль | Роль |
|---|---|
| `contract.ts` | контракт гейта: чистая функция над вызовом, без знания о Cordis |
| `index.ts` | адаптер событий DSH (`agent/created`, `tools/pre-execute`, `tools/post-execute`, `tools/result`) в контракт и обратно |
| `gates/` | тринадцать гейтов (список — [dsh-gates.md](../dsh-gates.md)); `gates/edits.ts` — общая механика правок для post-гейтов |
| `paths.ts` | раскладки и пути: `LAYOUT_DIRS`, корень проекта, исходники 1С |
| `state.ts` | корень состояния, журнал решений, время |
| `lock.ts` | замки инфобаз и stand-замок (файлы, атомарно) |
| `session.ts` | состояние сессий в памяти хоста, наблюдатель исхода |
| `outcomes.ts` | учёт исходов вызовов из `tools/result` (включая ошибки) |
| `contour.ts` | поверхность проекта: правила пересборки, allowlist эскалаций |
| `style-checker.ts` | порт чекера стиля: движок пака либо внешний по контракту |
| `unica-daemon.ts` | локаль общего демона Unica: проверка на старте и перед `mcp__unica__*`, запуск/перезапуск с UTF-8 локалью (стартовое действие, не гейт) |
| `delivery/config.ts` | чтение проектных входов, `skillDirs`, `mcpRows` |
| `delivery/index.ts` | доставка: резолв проекта от каталога сессии, подъём скиллов и MCP в области агента |

### Скиллы (16) и команды (3)

| Скилл | Роль |
|---|---|
| `1c-contour` | карта контура: поверхность Unica, маршрутизация операций |
| `1c-project-bootstrap` | подключение проекта к контуру, вендоринг пака стиля, перевод с legacy-каналов |
| `1c-project-layout` | топология каталогов проекта, шаблоны реестра и конфигов |
| `1c-bsl-review-standards` | формальный review BSL-правки: стайл-пак и стандарты, джойн замечаний |
| `1c-bsp-api` | API БСП по версии проекта: сигнатура, регион и `area` — из индекса Unica, версия — из выгрузки; карта потерь выведенного пака — `skills/1c-bsp-api/references/loss-map.md` |
| `1c-db-data` | данные базы через MCP 1c-db: запросы, метаданные, ЖР |
| `1c-ibcmd-delivery` | поставка и сборка исходников через ibcmd |
| `1c-ibsrv-publish` | публикация базы на Linux без Apache (ibsrv) |
| `1c-kd-rules` | правила обмена КД 2/3 через MCP 1c-kd |
| `1c-test-contour` | канон e2e-тестирования 1С без человека |
| `1c-testpilot` | интерфейсная карта 1c-testpilot |
| `1c-unica-artifacts` | артефакты рантайма Unica: манифест бандла ↔ кэш `$DSH_HOME/unica/runtimes` |
| `1c-unica-worktree` | привязка воркспейса Unica и git-ворктри |
| `kd2-exchange-pitfalls` | грабли обменов КД 2 через БСП: симптом → причина → проверка |
| `kd2-rules-build` | построение и проверка правил обмена КД 2 |
| `kd3-rules` | обмен через универсальный формат (EnterpriseData, КД 3) |

Команды: `/1c-bootstrap` (подключение проекта), `/1c-doctor` (проверка
установки), `/1c-test` (e2e-прогон workflow `1c-e2e-run`).

Носители внутри скиллов: `references/` (знания по домену), `templates/`
(шаблоны проекта: реестр, `v8project`, gitignore, e2e-набор, секция AGENTS).

### Скрипты (`scripts/`)

Python — stdlib без зависимостей; bash — стартеры и установщики.

| Группа | Носители |
|---|---|
| Диагностика | `doctor.py` (семь разделов, машинный verdict) |
| Общий слой | `contour_paths.py` (раскладки), `ib_lock.py` (замки) |
| База 1С | `start_1c_db.sh`, `db_status.py`, `publish_ib.sh`, `epf-dump.sh`, `epf-load.sh` |
| Станция КД | `install_kd_rules.sh`, `start_kd_rules.sh`, `kd_register_project.py` |
| Unica | `unica_bundle.py` (раскладка бандла профиля), `unica_ping.py`, `unica_versions.py` |
| Тест-контур | `install_testpilot.sh`, `run_e2e.sh`, `e2e_sweep.py` |
| Ревью и линт | `bsl_review_join.py`, `lint_skill_frontmatter.py` |
| Ворктри | `worktree_new.sh` (создание и init одной командой), `init_worktree.sh` (инициализация существующего) |
| Прокси 1c-db | `install_1c_mcp_proxy.sh` |

Скилловый слой несёт свой скрипт: `skills/1c-project-layout/scripts/scaffold.py`
— каркас топологии проекта; doctor проверяет им обязательный минимум
(`project.topology`).

### Адрес 1c-db в дереве

Адрес 1c-db разрешает одно правило `scripts/contour_paths.py` → `resolve_db`:
свой действительный факт своего дерева сильнее `db-share`; годный `db-share`
даёт адрес владельца (основное дерево или дерево с действительным фактом,
цепочки нет). Желаемый адрес основного дерева без факта разрешай только
самому основному дереву. Ворктри без своего действительного факта и без
годного `db-share` адреса не получает; отказ называет `realpath` корня и
исполнимую команду подъёма
`bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" <корень>`. Явный адрес (`--url`,
`ONEC_DB_URL`) проверяй правилом: эффективный канал — `channel` из query
явного адреса, иначе `1c_db.channel` из `contour.json`, иначе `default`;
другой канал — отказ, каналы объявленных в `db-instances.yaml` дерева
инстансов допустимы. Доставка (`src/delivery/config.ts` → `resolveDb`)
зеркалит правило.

### Тест-контур: один интерпретатор и один прогон

Интерпретатор testpilot выбирается одним правилом: `1c.testpilot.python`
из `.dsh/1c/contour.json` (иначе `.dsh`), затем `TESTPILOT_PYTHON`, затем
существующие стандартные пути venv и pipx; поиска по `PATH` нет.
Резолвер — `scripts/contour_paths.py`, зеркало — `src/delivery/config.ts`.
MCP-запись `1c-testpilot` и pytest (`scripts/run_e2e.sh` [профиль]
[TESTS…]) используют один интерпретатор — выбранный правилом. Один и
тот же интерпретатор в дереве гарантирует ключ `1c.testpilot.python`;
`TESTPILOT_PYTHON` и `DSH_1C_TESTPILOT` видны только получившему их
процессу. Shebang скрипта его не выбирает. Выбранный путь, источник и
команду прогона печатает `doctor`, он же проверяет импорт `pytest`,
`onec_db`, `testpilot`; `init_worktree.sh` проверяет целевое дерево.

### Шаблоны и workflow

- `templates/`: `agents-section.md` (секция AGENTS.md проекта между маркерами
  BEGIN/END 1C CONTOUR), `contour.json`, примеры `db-instances` и profiles.
- `workflows/`: `1c-e2e-author.dwf.ts` (написание e2e), `1c-e2e-run.dwf.ts`
  (прогон с ЖР-сверкой и анти-ложно-зелёным вердиктом).

### Вендор

- `vendor/kd-rules-mcp` — вендор-копия апстрима (MIT), канал правил обмена КД.
  Правки вендор-кода запрещены; синк и пин — `UPSTREAM.md` вендора.
  В проекты не маппится: станция ставится на машину.

## Внешние соседи: отдельные репо

Контур владеет интерфейсом соседа (канал поставки, подъём, проверка);
внутреннее устройство — зона его репо.

| Компонент | Куда ставится | Интерфейс контура |
|---|---|---|
| `1c-bsl-code-style` (пак стиля) | вендор в `.dsh/1c/skills/1c-bsl-code-style` | подъём доставкой контура; чекер гейта `bsl-style-gate` резолвится из `contour.json → style.pack`; приоритет пака над стандартами и стат-анализом; doctor `project.style-missing` |
| `1c-ssl-skills` (архивный скилл bsp, зеркало, MIT) | выведен из контура: снимок `v0.18.1`, путь `~/home/dev/personal/1c-ssl-skills` | не вендорится и не доставляется; API БСП — индекс Unica и скилл `1c-bsp-api` |
| Unica (внешний плагин) | бандл `@ingvarconsulting/unica` в профиле DSH: инструменты, 50 скиллов, рантайм | пин — `unica.yaml`; doctor и `unica_ping.py` сверяют манифест бандла; [UNICA.md](../UNICA.md) |
| `1c-testpilot` (AGPL, тексты не заимствуются) | команда глобально на машину, venv | MCP-запись `1c-testpilot`: выбранный правилом интерпретатор + скрипт `DSH_1C_TESTPILOT` (умолчание — глобальная установка), тот же интерпретатор у `run_e2e.sh`; `install_testpilot.sh`; профили — `.dsh/1c/testpilot/profiles.yaml` |
| `1c-mcp-toolkit` (GPL, тексты не заимствуются) | станция: venv прокси на машину | MCP-запись `1c-db` (+ инстансы из `db-instances.yaml`); на Linux сервер живёт в python-прокси, клиент 1С ходит long-poll'ом; `install_1c_mcp_proxy.sh`, `start_1c_db.sh` |
| `kd-rules-mcp` (MIT) | станция на машину из `vendor/` | MCP-запись `1c-kd`; [KD-RULES.md](../KD-RULES.md) |
| `ontoship-team-1c` (стековый бандл) | профиль DSH | потребитель доставки: объявляет свои пресеты; плагин доставки не копирует |

Приоритет одноимённых скиллов: контурные скиллы пакета → паки проекта →
скиллы Юники. Порядок задаёт `skillDirs`; разрешение имён — ранг и порядок
корней провайдера скиллов DSH.

## Машинное состояние и профиль

Не поставляются, создаются при работе:

- Корень состояния `${DSH_1C_STATE_DIR:-~/.dsh/state/1c}`: замки инфобаз
  (`ib-locks/`, файл на sha1-ключ подключения, TTL, права 0600, атомарно),
  stand-замок (`stand-locks/`, pid-владелец без TTL), журнал гейтов
  `logs/rule-audit.jsonl`, реестр парка `projects.json`.
- Профиль `$DSH_HOME/profiles/<имя>`: строка патча `1c-contour`, установленный
  бандл.
- Проект `.dsh/1c/`: входы гейтов (`contour.json`, `contour.local.json`,
  `db-instances.yaml`, маркер `contour`, эскалации
  `unica-gate-escalations.txt` и `bsl-module-gate-escalations.txt`,
  `mcp-write-allow.txt`, `standards-exceptions.yaml`, профили testpilot),
  вендоренные паки `skills/`, реестр потребителя `registry.local.json`.

### Env-каналы

Единый список каналов окружения контура (подмены и пути):

| Канал | Роль | Носитель |
|---|---|---|
| `DSH_1C_ROOT` | корень пакета контура для скриптов и скиллов; доставка публикует как переменную промпта | `src/delivery/index.ts` |
| `DSH_1C_STATE_DIR` | корень состояния, умолчание `~/.dsh/state/1c` | `src/state.ts`, скрипты |
| `DSH_1C_TESTPILOT` | путь к скрипту 1c-testpilot (исполняется выбранным интерпретатором); умолчание — абсолютный путь глобальной установки | `src/delivery/config.ts`, `scripts/doctor.py` |
| `TESTPILOT_PYTHON` | явный интерпретатор testpilot, когда ключ `1c.testpilot.python` не задан; уступает ключу | `scripts/contour_paths.py`, `src/delivery/config.ts`, `scripts/run_e2e.sh` |
| `1C_STYLE_ENGINE` | подмена движка стиля; порядок резолва — переменная → `bsl-style-engine` в PATH → скрипт пака | `src/style-checker.ts` |
| `KD_RULES_STATION` | путь станции КД; умолчание — `~/.local/share/1c-dsh/kd-rules-mcp` | `src/gates/kd-session-start.ts`, `scripts/install_kd_rules.sh` |
| `KD_START_SCRIPT` | подмена скрипта старта станции КД (тестовый шов и нестандартная поставка) | `src/gates/kd-session-start.ts` |
| `KD_RULES_PYTHON` | интерпретатор с pyyaml для станции КД; умолчание — venv станции | `scripts/kd_register_project.py` |
| `ONEC_MCP_TOOLKIT_DIR` | путь чекаута тулкита при установке прокси 1c-db | `scripts/install_1c_mcp_proxy.sh`, `scripts/start_1c_db.sh` |
| `ONEC_DB_URL` | явный адрес 1c-db для скриптов и прогонов из ворктри; сужает выбор и проверяется правилом адреса дерева | `scripts/db_status.py`, `scripts/e2e_sweep.py` |

## Процессный слой (не поставляется)

Метод OntoShip живёт в репо и работает скиллами DSH:

- `.agents/skills/` — двенадцать процессных скиллов: `grilling`,
  `to-tickets`, `ship`, `critic`, `testing`, `kb-search`, `kb-curate`,
  `onto-doc`, `init`, `orchestrator`, `pack`, `deliver`. Скилл УТР
  `simplified-technical-russian` живёт глобально в `~/.agents/skills`, а не
  в проекте.
- `.agents/config.toml` — реестр ролей; `.agents/redpolitika.md` — редполитика
  текстовых проходов.
- `tickets/`, `docs/plans/`, `docs/ops/` — тикеты, спеки, состояние работы.
  Процессные записи фиксируют факты с путями — это их назначение.
- Процессные скиллы стека (например `chain`) поставляет стековый бандл.

## Носители качества (не поставляются)

| Набор | Что охраняет |
|---|---|
| `tests/parity/` + `tests/vectors/` | паритет гейтов: оракул — векторы, без python |
| `tests/unit/` | контракт гейтов (t3–t5), доставки и раскладки, замки, состав поставки, no-legacy |
| `tests/test_*.py` | скрипты контура: doctor, замки и их выметка, стартеры и остановка баз, публикация, e2e, вендоринг; док-инварианты KB и процессные скиллы |
| `scripts/lint_skill_frontmatter.py` | слоты DSH контурных и процессных скиллов |
| `.agents/skills/kb-search/gitmark.py lint --strict` | инварианты KB |

Полный блок проверок перед коммитом — в `AGENTS.md` репо.

## Границы парадигмы

- **ZCode-слой снят**: marketplace-канал, deploy-plugin, legacy-раскладка,
  переменная состояния ZCode, донор `1c-omp`, мигратор и `/1c-migrate`.
  В поставляемом слое наследия нет; критерий охраняет
  [no-legacy.spec.ts](../../tests/unit/no-legacy.spec.ts). История порта —
  [migration-map.md](../migration-map.md) (архив).
- **Воркспейс Юники — не env-канал**: плагин передаёт cwd на каждый вызов
  через `_meta`; доставка контура его больше не подаёт.
- **Отдельного пресета контура нет**: доставка — аддитив к любому пресету
  сессии, каталог резолвится в проект 1С по маркеру `.dsh/1c`. Пресет `1c`
  снят в 0.2.0; миграция записанных сессий — `scripts/migrate_preset_sessions.py`.
- **Внешние паки адаптированы на уровне интерфейса**: вендоринг в раскладку
  проекта, подъём доставкой контура, проверка doctor. Содержимое паков и их
  frontmatter — зона их репо; контур читает слоты DSH, которые пак несёт.

## Проверка состава

Живая сверка установки и состава — doctor: разделы `bundle`, `preset`,
`skills` (16 контурных, 3 команды, скиллы Юники, затенения), `mcp`, `layout`,
`project` (включая вендоренные паки), `state`. Процедура и контроли —
[dsh-install.md](../dsh-install.md).
