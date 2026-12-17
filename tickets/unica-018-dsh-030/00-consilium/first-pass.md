# Первый проход гейта проекций — unica-018-dsh-030

- **Дата:** 2026-12-17, Europe/Kaliningrad.
- **Спека:** `docs/plans/unica-018-dsh-030.md` (unit: open, утверждена план-гейтом 2026-12-17), прочитана целиком, 203 строки.
- **Маршрут/модель/уровень (по факту):** профиль `web`, активная раскладка `fresh` (`roles_check`); роль critic → маршрут `qmax` = `qwen-token-plan-max/qwen4-max`, уровень `medium` по раскладке; модель `qwen4-max` подтверждена шапкой сессии. Пробелов раскладки нет (`gaps: none`).
- **Статус:** завершён, отчёт пригоден (все обязательные поля на месте).
- **Предмет:** защита инвариантов проекта — diff каждого пункта «Критериев готовности», «Решений», «Рамок», «Ограничений» с корпусом. Общее качество спеки — второй проход, здесь не оценивается.

## Корпус (прочитан живьём)

Локатор-переопределение `docs/reference/critic-corpus.md` в проекте отсутствует; источники читались по путям проекта. Канон-арбитр идентифицирован по определению скилла ship (`.agents/skills/ship/SKILL.md:185–186`: «Канон метода — методная секция бандла»): `.agents/skills/ship/references/method-phases.md`, прочитан целиком (108 строк); проектного переопределения `docs/reference/method-phases.md` нет. Канон текстов `docs/TEXT-STYLE.md` прочитан целиком как стандарт текстов контура.

1. **Канон-арбитр:** `.agents/skills/ship/references/method-phases.md` (целиком).
2. **Онтология:** `docs/ontology.md` — инварианты I1–I6, I8–I10 (I7 вне ядра), словари frontmatter, жанр плана.
3. **`invariant:`-маркеры тестов:** полный греп `tests/` (45 маркеров); прочитаны относящиеся к предмету носители: `tests/test_unica_versions.py`, `tests/test_unica_ping.py`, `tests/test_doctor.py` (шапка и контракт unica), `tests/unit/unica-name.spec.ts`, `tests/test_ops_truth.py`, `tests/test_canon_release.py`, `tests/unit/delivery.spec.ts`, `tests/unit/outcomes.spec.ts`, `tests/unit/no-designer.spec.ts` и шапки остальных охранников.
4. **Закрытые спеки (`unit: done`, 13):** `dsh-contour.md`, `external-epf-loop.md`, `e2e-client-lifecycle.md`, `execute-fragment-limits.md`, `build-out-canon.md`, `tree-base-isolation.md`, `org-regulations-delivery.md`, `1c-db-multistand-stage1.md`, `1c-db-tools-recovery.md`, `bsp-v017-contour.md`, `bsp-api-index.md`, `dap-debugging.md`, `agent-display-sandbox.md`, `ibcmd-delivery-supply.md` — контракты и зоны «Решения»; открытые спеки вне корпуса.
5. **Файлы-носители:** `unica.yaml`, `scripts/unica_versions.py`, `scripts/unica_ping.py`, `scripts/doctor.py` (участок unica), `scripts/install_testpilot.sh`, `package.json`, `README.md`, `docs/dsh-install.md`, `docs/UNICA.md`, `docs/ops/unica-watch.md`, `docs/dsh-gates.md`, `skills/1c-testpilot/SKILL.md`, `skills/1c-contour/SKILL.md`, `skills/1c-unica-artifacts/SKILL.md`, `templates/agents-section.md`, `src/contour.ts`, `src/gates/unica-source.ts`, `src/gates/doc.ts`, `src/index.ts`, `docs/plans/README.md` (индекс).
6. **Первоисточники апстрима (клон `/tmp/unica-018`, тег `v0.18.0`, коммит `be83f80`):** `crates/unica-bootstrap/src/verification.rs`, `crates/unica-application/src/application/v13/tool_catalog.rs`, `crates/unica-application/src/application/v13/dependencies.rs`, `crates/unica-mcp/src/lib.rs`, `crates/unica-artifact-delivery/src/cache.rs`.

Живая механическая проверка: `python3 .agents/skills/kb-search/gitmark.py lint --strict` → «чисто» (242 файла), включая проверяемую спеку.

## Находки

### Н1 — P2 — зона «Решения» не следует жанру канона

- **Место:** `docs/plans/unica-018-dsh-030.md:188–203` («Решения»).
- **Утверждение спеки:** пять записей ненумерованными буллетами, с датами в тексте записи: «Оператор, 2026-12-17: …» (трижды) и «подтверждено план-гейтом 2026-12-17» (дважды).
- **Утверждение корпуса:** канон-арбитр `method-phases.md:16–19` — «Жанр спеки: контрактная зона … + зона записей «Решения» (номер/решение/кто); хроника не пишется, даты решений — git»; `docs/ontology.md:29` (строка `plan`) — то же.
- **Доказательство:** из 13 закрытых спек 11 несут нумерованные записи (таблица или нумерованный список: `dsh-contour`, `dap-debugging`, `agent-display-sandbox`, `org-regulations-delivery`, `e2e-client-lifecycle`, `tree-base-isolation`, `build-out-canon`, `execute-fragment-limits`, `ibcmd-delivery-supply`, `1c-db-multistand-stage1`, `bsp-api-index`); ни одна закрытая спека не пишет дат в зоне «Решения» (проверено awk-выборкой зоны + грепом `20\d\d-\d\d-\d\d` по всем `docs/plans/*.md` с `unit: done`). Проверяемая спека — единственная с датами в записях и без номеров.
- **Что править:** привести зону к жанру «номер/решение/кто», даты убрать из текста записей (даты — git). Содержание решений не менять: решения план-гейта не перепрашиваются.
- **Почему не P1:** это норма жанра канона, а не инвариант онтологии с уровнем ERR; механические охранники (KB lint, тесты) не затронуты — lint зелёный. Отклонение формы документа, не нарушение работающего инварианта.

### Н2 — P3 — «upload/apply/reset» в Рамках двусмысленно против `apply` в Г5

- **Место:** `docs/plans/unica-018-dsh-030.md:121–122` (Рамки) против `:70–71` (Г5).
- **Утверждение спеки:** Рамки — «переход на 0.19 и `upload`/`apply`/`reset` — вне юнита»; Г5 — «правка EPF/ERF через `apply` (форма/реквизит)».
- **Утверждение корпуса:** `docs/UNICA.md:241–243` — «`upload`, `apply`, `reset` как операции `unica.run` недоступны (#1246). … `unica.apply` (MCP) — другое, он правит исходники»; `src/contour.ts:80–94` держит их как операции раннера с замком; `external-epf-loop` (unit: done, Г2/Г5) — правка узлов внешних epf/erf через `unica.apply` есть канон маршрута.
- **Доказательство:** в терминах корпуса противоречия нет (операции раннера против MCP-глагола), но спека термин не разъясняет: буквальное чтение Рамок («apply вне юнита») исключает смоук Г5, а Г5 требует apply. Исполнитель может снять смоук-правку или, наоборот, счесть Г5 выходящей за рамки.
- **Что править:** в Рамках написать «операции `unica.run` `upload`/`apply`/`reset` (поверхность 0.19)» либо оговорить «MCP-глагол `unica.apply` не затрагивается — Г5».

### Н3 — P3 — file:line-якоря в критерии Г4

- **Место:** `docs/plans/unica-018-dsh-030.md:63` (Г4).
- **Утверждение спеки:** «это проверено по исходнику `app/testpilot.py` (строки 52/240/823/907) или живой кнопкой».
- **Утверждение корпуса:** канон-арбитр `method-phases.md:29` — «Никаких якорей `file:line` — они гниют» (норма приёмочных критериев, наследуемых тикетами при нарезке).
- **Доказательство:** якоря указывают в апстрим-исходник без пина тега в самом якоре; при следующем обновлении testpilot строки съедут, критерий унаследует гнилой якорь. Риск ограничен: наблюдаемый факт («причина сохраняется») стабилен на теге v1.10.0, названа альтернатива «живая кнопка»; подтверждение причины в 1.10.0 есть в клоне (строки 52/240/823/907).
- **Что править:** заменить номера строк на тег + греп-символ: «проверено по исходнику тега v1.10.0 (`app/testpilot.py`, греп «The Element selects its own target») или живой кнопкой».

## Расхождение корпуса (не P1 спеки, называется отдельно)

Канон-арбитр требует нумерованных записей «Решения» (номер/решение/кто), но две закрытые спеки несут ненумерованные буллеты: `docs/plans/1c-db-tools-recovery.md` (зона «Решения») и `docs/plans/external-epf-loop.md` («Решения оператора»). Это противоречие между источниками корпуса (канон против закрытых спек), не нарушение проверяемой спеки; решается оператором — канон арбитр приоритета: либо привести две спеки к жанру, либо смягчить норму канона. На текущую спеку не блокирует (Н1 правится по канону независимо).

## Сверенные утверждения без расхождений (diff-проход)

- **Онтология I1–I6, I8–I10:** frontmatter спеки валиден (`node_type: plan` в словаре, `service: _platform`, `status: active`, `unit: open` + `upgrade: record` — допустимая пара по `docs/ontology.md:66–79`); ссылки разрешаются (`part_of: README.md`, `relates_to: ../UNICA.md, ../dsh-install.md, ../ops/unica-watch.md`); спека значится в «Открытых» индекса `docs/plans/README.md:19–21` — контракт `tests/test_ops_truth.py` (индекс не расходится с `unit:`) соблюдён; KB lint --strict зелёный живьём.
- **Инвариант версий** (`tests/test_unica_versions.py:6–7`): Г1 — пины только в `unica.yaml` (KEYS `scripts/unica_versions.py:15`: tag/unica/bsl-analyzer/v8-runner/min); Г7 явно «без литерала текущей версии Unica»; литерал `0.2.2-rc.5` в Г7 — версия DSH-пакета `dsh-mcp-client`, не артефакт Unica, под запрет не попадает; литералы требования DSH (`0.3.0-rc.2+`) — установившаяся практика (`README.md:17`, `docs/dsh-install.md:24` сегодня несут `0.2.2-rc.2+`); клауза «пререлизные пины не возвращаются» относится к ядру (комментарий теста строки 59–60, регексп `0.15.0-(rc|alpha)`).
- **Гейты:** код отказа `CONTOUR_DENIED` существует (`src/index.ts:58`); отказ прямой правки `src/cf` через write/edit — контракт `src/gates/unica-source.ts` (модульная шапка п. 1, `source-edit`); спека гейты не меняет. Новый глагол `dependencies.install` не является мутацией исходников/ИБ: апстрим v0.18.0 — «Install selected pinned dependencies in the managed cache» (`tool_catalog.rs:558–559`), `read_only(false)` (`lib.rs:832`); doc-гейт (`mutations: ['apply','run']`, `src/contour.ts:87`) и замок ИБ (`ib_mutating_ops` по операции раннера, `unica-source.ts:727`) не деградируют — классификация поверхности остаётся корректной.
- **Каталог 12/9:** `verification.rs` v0.18.0 — `EXPECTED_COMPATIBILITY_TOOLS` = 12, включая `unica.dependencies.install`; modern с Tasks — 9 без `task.*`; Г3 называет оба случая. Все носители, фиксирующие число глаголов, перечислены в Г3: `scripts/unica_ping.py` (REQUIRED_VERBS 11 сегодня), `tests/test_unica_ping.py` («ровно 11»), `tests/test_doctor.py`, `docs/UNICA.md` (11/8), `docs/ops/unica-watch.md` (11/8), `skills/1c-contour/SKILL.md`, `skills/1c-unica-artifacts/SKILL.md` («все 11 глаголов»). `templates/agents-section.md` описывает классы маршрутизации (чтение/правка/сборка), число не фиксирует и на 0.18 ложным не становится — правка не требуется.
- **Смоук Г5:** `fetch`/`fetch.accept`/`fetch.drop` — операции раннера 0.18 (`tool_catalog.rs:91–93`); `RETAINED_VERSIONS = 2` — `cache.rs:67`; формулировка про idle-grace хвост и «один демон + один MCP-процесс, дочерний хосту» согласована с каноном одной поставки (`docs/UNICA.md`, `delivery.spec.ts` — доставки `mcp-unica` нет); рестарт — шаг оператора (`docs/UNICA.md:63–64`, `docs/dsh-gates.md:128–129`); живая проба в сессии проекта — контракт `e2e-client-lifecycle` («Ограничения»).
- **testpilot Г4:** именование upstream-версии во frontmatter скилла — установившаяся практика (`skills/1c-testpilot/SKILL.md:6`: «поведение описано для пиннутой версии и перепроверяется при каждом обновлении апстрима»); обход `Client.call` и причина «The Element selects its own target» живут в скилле (строка 165) и сохраняются в 1.10.0 (клон, строки 52/240/823/907); разделение новинок 1.10.0 и наличия 1.9.2 соответствует тегам v1.9.2/v1.10.0 — факт зафиксирован в записи гейта `00-logic-spec.md` с командами сверки (самостоятельно по тегам testpilot не перепроверялся: это факт апстрима, не инвариант корпуса).
- **Закрытые контракты:** `dsh-contour` — «пин версии и паритет-тесты при каждом обновлении» DSH: Г2/Г6 несут `pnpm test` (паритет-векторы) и typecheck; пилот `erp-demo` — прецедент Г7 того же юнита; `external-epf-loop` — правка узлов через `unica.apply` (Г5 следует); `e2e-client-lifecycle` — канон обхода F7 сохранён (Г4), `ONEDB_PIN` не меняется (Г1 меняет только `TESTPILOT_PIN`); `execute-fragment-limits`, `build-out-canon`, `tree-base-isolation`, `org-regulations-delivery`, `1c-db-*`, `bsp-*`, `dap-debugging`, `agent-display-sandbox`, `ibcmd-delivery-supply` — затронутых контрактов нет (DAP отложен и требует раннер 0.18.1, юнит его не поднимает — конфликта нет).
- **Рамки/Ограничения:** запрет локального патча/подмены пакета согласован с контрактом доставки (Unica ставит upstream-плагин, `docs/UNICA.md`); откат пилота — собственный контракт спеки, более строгого в корпусе нет; «цель ровно 0.3.0-rc.2» совместим с `engines.dsh: ^0.3.0-rc.2` (требование-минимум, не пин); исторические отчёты не правятся — согласовано с гигиеной архивных снимков AGENTS.md.

## Вердикт

инварианты сохранены

P1-находок нет: механически охраняемые инварианты (онтология ERR, сторож версий, контракты гейтов, контракты закрытых спек) не затронуты. Н1 (P2) — отклонение от жанра канона в форме записей, Н2/Н3 (P3) — терминологическая двусмысленность и гниющие якоря; все три проходят триаж наряду с членскими находками.
