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
