---
node_type: reference
title: Гейты контура 1С на DSH
service: _platform
status: active
updated: 2026-12-18
links:
  relates_to: [dsh-install.md, plans/dsh-contour.md]
  implemented_by: [../src/contract.ts, ../src/index.ts, ../src/gates/, ../src/unica-daemon.ts, ../tests/parity/corpus.spec.ts]
---

# Гейты контура 1С на DSH

Тринадцать гейтов нативного плагина `dsh-1c-contour`. Гейт — чистая
функция над вызовом инструмента (`src/contract.ts`): решение и класс
причины, без знания о Cordis и событиях. Адаптер `src/index.ts` переводит
событие хоста в вызов гейта и решение обратно. Регрессия — машиночитаемые
векторы `tests/vectors/` (13 гейтов, оракул без python); покрытие охраняет
`tests/parity/corpus.spec.ts`.

## События

| Событие DSH | Режим | Что делает контур |
|---|---|---|
| `agent/created` | serial, до первого хода | стартовые действия: уборка состояния, контекст сессии, станция КД, локаль демона Unica; субагенты стартовые действия пропускают |
| `tools/pre-execute` | waterfall | решения до вызова: `allow`, `deny{reason}`, `ask{reason}`; первый deny/ask останавливает цепочку; перед вызовом инструмента Unica — проверка локали демона Unica (действие, не решение гейта) |
| `tools/post-execute` | waterfall | решения после вызова: `accept`, `block{feedback, additionalContexts}`; блоки собираются в один feedback, заметки — в additionalContexts |
| `tools/result` | emit | наблюдение финального исхода включая ошибку: вход счётчика повторов |

Имена инструментов в DSH: `write`, `edit`, `apply_patch`, `bash`, `mcp__*`.
MCP-имена нормализованы под контракт function-name
(`mcp__unica__unica_apply_<12hex>`); гейты отбрасывают хеш-хвост.

## Гейты

| Гейт | Правило в журнале | События | Решение и класс причины |
|---|---|---|---|
| `unica_source_gate` | `unica-source-gate` | pre + post | правка исходников 1С (`src/{cf,cfe}`, `tests/epf`) только через Unica; внешние `src/epf`/`src/erf` вне гейта (каркас — файлами по `epf-init`/`erf-init`, спека `external-epf-loop`): прямая запись — deny `source-edit`, bash-запись — deny `source-bash`; ворктри без инициализации — deny `worktree-uninit`; правило пересборки из `contour.json` — deny `rebuild-rule`; инфобаза занята другим деревом — deny `ib-lock`; путь-разрешение строкой allowlist'а эскалаций (действует, пока строка не убрана) — allow `escalation-granted` |
| `doc_gate` | `docs-before-design` | pre + post | авторская мутация метаданных/кода (операции `verify_ops`) без сверки с документацией платформы — deny `docs-unverified`; сверка (`unica.docs`) ведёт флаг сессии, структурная мутация флаг сбрасывает. Критерий списка — решение агента о платформенной семантике; opaque-данные (`infobase.restore/dump/create`) вне doc-гейта: их риск — потеря данных, его несут замок ИБ и подтверждение человека |
| `mcp_gate` | `mcp-unsafe-gate`, `stand-lock`, `visible-desktop` | pre | изменяющий вызов тест-контура в прод-контуре — deny `mcp-unsafe` (fail-closed: нечитаемый маркер контура = прод); тест-контур — allow; stand-замок базы — deny `stand-lock`; `launch_client` с эффективным `desktop != isolated` (явный аргумент > профиль > `default`, нечитаемый профиль) — deny `visible-desktop`; REST-вызовы через bash распознаются |
| `visible_launch` | `visible-launch` | pre | прямой `1cv8`/`1cv8c` (включая `.exe`, путь, обёртки env/timeout/distrobox, `bash -c`) и `v8-runner launch` не-designer — deny `visible-launch`; `start_1c_db.sh --visible`, `ibcmd`, чтение — allow; `1cv8 DESIGNER` закрывает `no_designer` (гейт идёт после) |
| `no_designer` | `no-designer` | pre | Конфигуратор агенту запрещён: прямой `1cv8 DESIGNER` (включая обёртки env/timeout/distrobox и `bash -c`), `v8-runner make`/`artifacts`, `unica.run {op: make}`, `launch designer` — deny `designer-launch`/`designer-make`; именованные исключения — batch-проверка `unica.check` внутри раннера и внутренние проверки станции КД; эскалаций нет |
| `bsl_style_gate` | `bsl-style-gate` | post | чекер пака `1c-bsl-code-style`: нарушения в изменённых строках — block `bsl-style` («исправь и повтори»); фоновые нарушения вне правки — заметка (не блокируют); пред-чек плана `unica.apply` до записи — advisory; приоритет пака над стандартами и стат-анализом |
| `bsl_module_gate` | `bsl-module-gate` | post | контракт носителя 1С-кода — block `bsl-module`; строка эскалации в allowlist'е снимает блок, пока не убрана |
| `anon_gate` | `anon-gate` | pre | отключение анонимизации канала 1c-db (raw-режим, API деанонимизации) — deny `anon-raw`, исключений нет |
| `retry_gate` | `retry-discipline` | pre + result | третий идентичный повтор после двух ошибок — deny `retry-discipline`; ошибки считаются из `tools/result` (включая bash exit ≠ 0) |
| `worktree_hint` | — | post | после `git worktree add` — заметка-подсказка: работа в новом ворктри (accept + notice, не блок) |
| `session_clean` | — | created | выметание просроченных замков инфобаз и файлов состояния старше 7 дней |
| `session_context` | — | created | контекст старта: проект, раскладка, ворктри — сообщением в сессию |
| `kd_session_start` | — | created | станция `1c-kd`: станции нет — подъём; станция есть — pid не меняется |
Колонка «Правило в журнале» — значение поля `rule` в
`logs/rule-audit.jsonl` (`RULE` в модуле гейта). Имя модуля и имя правила
расходятся у четырёх гейтов; диагностика по журналу ищет правило, а не гейт.
Прочерк — гейт журнал не ведёт.

## Локаль демона Unica

`unica_daemon_locale` — не гейт вызова, а проверка окружения: на старте
сессии (`agent/created`) и перед вызовом инструмента Unica
(`tools/pre-execute`) контур держит общий демон Unica с UTF-8 локалью —
отсутствующий запускает, демон без UTF-8 локали перезапускает. Ошибки
MCP-процесса, рантайма, манифеста или демона — предупреждение, вызов идёт
как обычно. Контракта гейта, записи в журнале решений и векторов паритета
у действия нет; модуль — `src/unica-daemon.ts`, поведение — `docs/UNICA.md`.

Граница списков исходников (Т5, решение оператора): охранный
`SOURCE_PREFIXES` (`src/{cf,cfe}`, `tests/epf`) читают гейт исходников и
файловая ветка doc-гейта — каркас внешних epf/erf файлами свободен,
мутации `unica.apply` остаются под сверкой. Сканирующий `BSL_SCAN_PREFIXES`
(плюс `src/epf`, `src/erf`) читают style/module-гейты: BSL-правки узлов
внешних через `unica.apply` остаются под проверкой стиля и носителя.

## Контур

Контур проекта — `test` или `prod`: в `prod` гейт `mcp_gate` блокирует
изменяющие инструменты тест-контура (`1c-testpilot`, `1c-db` и инстансы),
в `test` — пропускает. Правило живёт в одной функции `contourOf`
(`src/gates/mcp.ts`) и python-зеркале `contour_of`
(`scripts/contour_paths.py`): его читают гейт, doctor и стартер, третьей
копии нет.

| Приоритет | Источник | Правило |
|---|---|---|
| 1 | файл-маркер `.dsh/1c/contour` | слово `test` или `prod`; сильнее остальных источников |
| 2 | нечитаемый, пустой или неизвестный маркер | `prod` без fallback на legacy и локальность — fail-closed |
| 3 | legacy-ключ `contour:` в `v8project*.yaml` | явный маркер совместимости; читается только при отсутствии файла-маркера |
| 4 | локальность объявленной базы | `File=` внутри дерева (относительный от корня или абсолютный под корнем) — `test`; `Srvr=`, файловая вне дерева, необъявленная база — `prod` |

Fail-closed нужен потому, что маркер — граница безопасности: нечитаемый
файл не должен молча превращать прод в тест. Legacy-ключ в новых проектах
не пишется — раннер отвергает незнакомый верхнеуровневый ключ local-слоя
(`bad_value`).

Объявленный `db-share` (машино-локальная строка realpath владельца) даёт
строжайший контур из своего и владельца: `prod`, если `prod` у любого.
Контур владельца считается тем же правилом без его собственного
`db-share` — цепочек нет; битый `db-share` оставляет свой контур.

## Входы

Проектные входы — `.dsh/1c/` (порядок чтения: `.dsh/1c` → `.dsh`,
таблица `LAYOUT_DIRS` в `src/paths.ts`; legacy-раскладки сняты в Т10):

- `contour.json` / `contour.local.json` — правило пересборки, url стенда,
  override опасных MCP-инструментов (`mcp_gate.dangerous`);
- маркер `contour` — контур проекта (правило — раздел «Контур»);
- `unica-gate-escalations.txt`, `bsl-module-gate-escalations.txt` —
  allowlist'ы эскалаций прямых правок: строка разрешает путь, пока не
  убрана (уборка ресурса — рядом с его созданием);
- `mcp-write-allow.txt` — allowlist мутирующих вызовов;
- `standards-exceptions.yaml` — исключения стандартов;
- `testpilot/profiles.yaml`, `db-instances.yaml` — профили и инстансы;
- путь чекера стиля (`style.pack`).

Нечитаемый вход канона останавливает поиск: сломанный маркер не превращает
прод в тест, сломанный allowlist не разрешает мутацию. Гейты и doctor
читают канон и промежуточную `.dsh`; python/bash-скрипты контура
(стартеры, публикация, e2e) берут входы из канона `.dsh/1c` — проект на
промежуточной раскладке скриптами не обслуживается до перевода в канон.

## Состояние

Корень — `${DSH_1C_STATE_DIR:-~/.dsh/state/1c}`. Состояние сессии (флаг
сверки, счётчик повторов) — в памяти
агента + файлы по `session_id`; замки инфобаз — файлы, ключ
`sha1(строка соединения + дерево)`, TTL 20 минут, без учёток в файле,
режим 0600, запись атомарна; stand-замок — pid-владелец, без TTL, живость
пробой процесса. Журнал решений — `logs/rule-audit.jsonl`. Правила
состояния python/bash-скриптов совпадают с TS-контрактом
(`scripts/ib_lock.py`, охранники — `tests/test_ib_lock.py`,
`tests/unit/lock.spec.ts`).

## Границы

- Гейты вне 1С-проекта молчат: корень проекта не найден — решений нет.
- Стартовые гейты не действуют на субагентов.
- Живая сессия держит загруженное поколение модуля: правки плагина
  подхватываются перезапуском хоста.
- Станция КД по умолчанию живёт в `~/.local/share/1c-dsh/kd-rules-mcp`
  (путь настраивается переменной `KD_RULES_STATION`).
