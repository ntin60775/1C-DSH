# T4 — Живой смоук `erp-demo` и зелёный контур

Срез: Г5 и Г6 спеки «Обновление контура 1C-DSH до DSH 0.3.0-rc.2».
Живая установка Unica и рестарт — один визит оператора; код уже сведён
T1–T3.

Блокеры: T1, T2, T3, T6.

## Демо-путь

После T1–T3 и одного визита оператора (обновить `@ingvarconsulting/unica`
в профиле `web` до v0.18.0, положить `Testpilot.epf` из релиза testpilot
v1.10.0, выставить `TC1C_CODE_EPF`, перезапустить DSH, поднять
`erp-demo`) новая сессия проходит протокол: `unica_ping` — 12
инструментов, `unica.view`/`fetch`/`fetch.accept`/`fetch.drop`/
`dependencies.install`, `unica.apply` по EPF/ERF, отказ `right.add` на
перечислении, testpilot (скриншот, HTML-поле, чтение формы, short/full),
гейт `CONTOUR_DENIED`, один процесс/кэш, `/1c-doctor` exit 0; пилот
возвращён в исходный `git status`. Затем зелёные команды Г6.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К4.1 | Г5 | tickets/unica-018-dsh-030/04-evidence/preconditions.md | probe tickets/unica-018-dsh-030/04-evidence/preconditions.md | База T4 — после T1–T3: профиль ещё на Unica 0.17.0, testpilot 1.10.0 установлен, helper в доставке есть, `TC1C_CODE_EPF`/`Testpilot.epf` не заданы. После визита оператора: `runtime-manifest.json` профиля `web` → `pluginVersion: 0.18.0`; зависимость `@deepseek-ai/dsh-mcp-client` — `0.2.2-rc.5`; `Testpilot.epf` из релиза testpilot `v1.10.0` лежит по абсолютному пути в `TC1C_CODE_EPF`; установленный `1c-testpilot` — `1.10.0`; стенд `erp-demo` поднят; перечень узлов EPF/ERF и форма с HTML-полем подтверждены оператором |
| К4.2 | Г5 | tickets/unica-018-dsh-030/04-evidence/unica-smoke.md | probe tickets/unica-018-dsh-030/04-evidence/unica-smoke.md | `unica_ping.py --profile=web --timeout=300` exit 0, версия из `unica.yaml`, 12 инструментов; exit 2 при докачке рантаймов — повтор, не отказ; `unica.view`; `unica.run {op:"fetch", args:{}, dryRun:false}` → `fetch.accept {snapshotId, dryRun:true}` → `fetch.drop {snapshotId, dryRun:false}`; `dependencies.install {components:["yaxunit"]}` успешен, кэш штатный; перед каждым структурным `unica.apply` — непустая `unica.docs`/`unica.search`; правка EPF/ERF (форма/реквизит) через MCP `unica.apply`; `right.add` словаря `unica.apply` на узле роли/перечислении — ожидаемый отказ; на базе T4 живой профиль 0.17.0 и новых операций в нём нет, хотя код/канон из T2 уже есть |
| К4.3 | Г5 | tickets/unica-018-dsh-030/04-evidence/testpilot-smoke.md | probe tickets/unica-018-dsh-030/04-evidence/testpilot-smoke.md | MCP-подключение; скриншот; HTML-поле на названной форме с `Testpilot.epf`; чтение формы; `tools/list` по умолчанию — краткие описания, отдельный stdio-запуск с `TC1C_MCP_DESCRIPTIONS=full` — полные; сценарный запрос вызывает нужный testpilot-инструмент, имя вызова — в протоколе; на базе T4 helper в доставке есть (T3), но `Testpilot.epf`/`TC1C_CODE_EPF` не заданы и профиль 0.17.0 — HTML недоступен |
| К4.4 | Г5 | tickets/unica-018-dsh-030/04-evidence/contour-smoke.md | probe tickets/unica-018-dsh-030/04-evidence/contour-smoke.md | Прямая правка `src/cf/...` через `write`/`edit` — `CONTOUR_DENIED` (`source-edit`), `unica.view` проходит; `ps -eo pid,ppid,args` с фильтром grep по `unica/runtimes/unica` после idle-grace/явной остановки — один демон и один MCP-процесс версии из `unica.yaml`, этот MCP-процесс — ребёнок хоста; в протоколе версия/коммит поставляемого контура, источник значения idle-grace (README установленной версии, при отличии фактическое); в кэше не больше двух последних версий, старого `~/.local/share/unica` нет; путь лога и команда поиска ошибки импорта записаны, ошибок нет; `/1c-doctor` exit 0 |
| К4.5 | Г5 | tickets/unica-018-dsh-030/04-evidence/rollback.md | probe tickets/unica-018-dsh-030/04-evidence/rollback.md | Исходный и итоговый `git status` `erp-demo` совпадают; временные узлы EPF/ERF возвращены; `fetch`-снимок убран `fetch.drop`; `fetch.accept` выполнен с `dryRun:true`; `TC1C_CODE_EPF` снят после смоука; на базе проверки возврата нет |
| К4.6 | Г6 | tickets/unica-018-dsh-030/04-evidence/final-checks.md | probe tickets/unica-018-dsh-030/04-evidence/final-checks.md | Охранник (источник: `AGENTS.md`, «Проверка перед коммитом», и `README.md`/`docs/dsh-install.md` для `pnpm build`): `pnpm test`, `pnpm typecheck`, `pnpm build`, весь python-набор, линт скиллов, KB `lint --strict`, `.forbidden-names.txt` — exit 0; `git diff` юнита только в `1C-DSH` (кроме протокола), исторические отчёты `docs/ops/unica-015-update.md`, `docs/ops/unica-016-update.md`, `docs/migration-map.md` не изменены; на базе приёмочного протокола нет |

## Носители

Протоколы в `tickets/unica-018-dsh-030/04-evidence/`, `scripts/unica_ping.py`,
`scripts/doctor.py`, `src/delivery/config.ts`, `tests/` (полный набор),
`docs/plans/unica-018-dsh-030.md`.

## Не входит

Парк проектов, Bearer-аутентификация testpilot, 0.19, операции
`unica.run` `upload`/`apply`/`reset`, PR к Unica, повторная установка
Unica/testpilot после смоука (откат — решение оператора).

## Отчёт прохода

Живой смоук выполнен 17–18.12 на пилоте `erp-demo` после визита оператора:
профиль `web` — Unica `0.18.0` (`runtime-manifest.json`), `dsh-mcp-client`
`0.2.2-rc.5`; опубликован `Testpilot.epf` из релиза testpilot `v1.10.0`
(`/home/prog7/.local/share/testpilot/Testpilot.epf`); `1c-testpilot 1.10.0`;
`TC1C_CODE_EPF` был задан на время смоука и снят после него; хост
перезапускался по ходу смоука. Протоколы — в `04-evidence/`
(`preconditions.md`, `unica-smoke.md`, `testpilot-smoke.md`,
`contour-smoke.md`, `rollback.md`, `final-checks.md`).

Подтверждено живым протоколом: `unica_ping.py --profile=web --timeout=300`
— exit 0, версия из `unica.yaml` (`0.18.0`), 12 инструментов; `unica.view`;
`fetch` (снимок) → `fetch.accept` (`dryRun:true`, `accepted:false`) →
`fetch.drop` (`removed:true`); `dependencies.install {components:["yaxunit"]}`
— успех (YAxUnit 25.12 в `provider-state`); `unica.apply` EPF
(`ПечатнаяФормаЗаказКлиента`, реквизит `Т4СмоукРеквизит`, план и запись
токеном, затем `attribute.remove`); `right.add` на `main:Role.ПолныеПрава`
отказан `bad_value` («no role rights»); testpilot — `launch_client profile=main`,
`/Execute Testpilot.epf`, скриншот, чтение формы, HTML-поле `ТекстПисьма`
через временный исходящий документ (`Т4 смоук HTML` прочитан; документ
удалён), `tools/list` короткие/полные описания; прямая правка `src/cf/...`
заблокирована гейтом (`decision: blocked` в аудите), `unica.view` проходит;
один демон `--daemon` и один MCP-процесс 0.18.0 (ребёнок хоста), кэш —
`0.17.0` и `0.18.0`, старого `~/.local/share/unica` нет; лог хоста без ошибок
импорта; `doctor.py erp-demo` exit 0 (3 WARN); пилот возвращён
(`HEAD c9f2308`, `git status` только `?? .agents/upgrade/lock`),
`TC1C_CODE_EPF` снят, хост перезапущен без переменной. Финальные проверки Г6
(`final-checks.md`, повтор после merge T6): `pnpm test` 573 теста (26 файлов),
`pnpm typecheck`, `pnpm build`, 35 python-файлов, линт скиллов, KB
`lint --strict`, запрещённые имена — exit 0; дифф юнита только в `1C-DSH`,
исторические отчёты не изменены. **P1 закрыт T6**: `06-evidence/pilot-fetch.md`
фиксирует штатный `fetch → fetch.accept → fetch.drop` после рестарта хоста
без ручного перезапуска демона (`LANG` у демона, MCP-процесс без локали);
повтор живого протокола после merge T6 в `main` и `main` в T4 —
`04-evidence/unica-smoke.md` (18.12, демон `1240477`).

Находки и отклонения: окружение MCP-процесса Unica не содержит `LANG`
(upstream плагин передаёт транспорту только свой extra-набор, SDK без
`LANG`/`LC_ALL`), из-за чего до T6 `ibcmd` с кириллическим пользователем базы
отказывал в аутентификации при `fetch`; проверка в T4 выполнена после
перезапуска демона Unica с `LANG=ru_RU.UTF-8` (демон затем остановлен),
локальный патч пакета не делался — это находка окружения/поставщика. T6
закрывает её штатно: контур сам держит демон Unica с UTF-8 локалью при
MCP-процессе без неё. Собранный `lib/`
контура отставал от `src/` (пересобран 17.12 18:55). Полный перезапуск с
ярлыка один раз подхватил старую команду из кэша меню KDE
(`ExecStart=/usr/bin/env TC1C_CODE_EPF=…`); после `kbuildsycoca6 --noincremental`
хост поднят с чистым окружением. Гейт отказа блокирует правку и пишет аудит
`unica-source-gate`, но модель-видимый текст не содержит литералов
`CONTOUR_DENIED`/`source-edit`. HTML-поле на согласованной форме включается
только у не-черновика; временный документ создан с разрешения оператора и
удалён. Механические гейты паков: паков нет, гейтов ноль.

Панель: reviewer-spec → cash-plan-high, high (вернуть, P1); reviewer-tests → cash-plan-high, high (принять с находками); reviewer-code — пропуск (нет кода в срезе); reviewer-kb — пропуск (нет документов KB в срезе)

## Находки и закрытие

- **P1 — закрыт T6.** Живой `fetch` на `erp-demo` до T6 падал на
  аутентификации `ibcmd` из-за отсутствия `LANG` у MCP-процесса/демона
  (`provider_unavailable`). T6 (`main` `1795531`, merge в T4 `7d43d58`)
  штатно запускает демон Unica с `LANG=ru_RU.UTF-8`; живой протокол
  `fetch → fetch.accept → fetch.drop` — в `06-evidence/pilot-fetch.md`
  (демон `1240477`, MCP без локали, без ручного вмешательства). Повтор
  после merge — в `04-evidence/unica-smoke.md` (snapshot
  `f346c0368f054a669a2883773a2bdd55`, снимок удалён, пилот чист).
- **P2/P3 — закрыты правками `32e67ef`.** В протоколах T4 добавлена
  непустая сверка `unica.docs` перед каждой структурной правкой EPF
  (`attribute.add` и `attribute.remove`, повтор цикла в `unica-smoke.md`);
  зафиксирован отказ гейта `unica-source-gate` на обоих входах записи,
  включая `edit` на `src/cf/Configuration.xml` (файл не изменён —
  `contour-smoke.md`); закрыт HTML-сценарий: второе поле `ТекстПисьма`
  проверено на временном исходящем документе, HTML прочитан через
  `get_html_context`/`get_html`/`list_html_pages`, документ удалён и пилот
  возвращён (`testpilot-smoke.md`, `rollback.md`); актуализированы база
  проверки и предусловия (`final-checks.md`, `preconditions.md`).

sync: origin = `git@github.com:ntin60775/1C-DSH.git`; ветка
`unica-018-dsh-030-t4` не запушена и пока не влита в `main`; T6 влит в
`main` (`1795531`), `main` смержен в T4 (`7d43d58`); правки протоколов T4
закоммичены локально в эту ветку, push и merge — после команды оператора.
