# T6 — Демон Unica с UTF-8 локалью

Срез: Г10 спеки «Обновление контура 1C-DSH до DSH 0.3.0-rc.2». Плагин
Unica отдаёт своему MCP-процессу окружение без `LANG`/`LC_ALL`; демон
Unica и `v8-runner`/`ibcmd` наследуют это окружение, и с кириллическим
пользователем базы `fetch` падает на аутентификации. Контур сам
обеспечивает демону Unica UTF-8 локаль, не правя пакет Unica.

Блокеры: нет.

## Демо-путь

После обычного запуска DSH (без ручных действий с Unica) в живом хосте
демон Unica запущен с `LANG`/`LC_ALL` в UTF-8; на `erp-demo` вызов
`unica.run {op:"fetch", args:{}, dryRun:false}` проходит (`ok`, `snapshotId`),
`fetch.accept {dryRun:true}` и `fetch.drop` — успешны. При доступных
MCP-процессе и runtime отсутствующий демон запускается, а демон без
UTF-8 локали перезапускается; когда недоступны MCP-процесс, runtime,
манифест или демон, сессия работает как прежде, в лог — предупреждение.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К6.1 | Г10 | tickets/unica-018-dsh-030/06-evidence/daemon-locale-tests.log | probe tickets/unica-018-dsh-030/06-evidence/daemon-locale-tests.log | Контур перед вызовом инструмента Unica проверяет демон Unica: запущенный без UTF-8 локали перезапускает с ней, отсутствующий запускает; берёт аргументы/манифест живого MCP-процесса Unica, `LANG` хоста при UTF-8 или `C.UTF-8`; недоступные Unica/runtime/демон — предупреждение, сессия не падает; юнит-тесты на выбор локали и сборку окружения и на решение «перезапустить/запустить/не трогать» зелёные; на базе 645868f тест красный |
| К6.2 | Г10 | tickets/unica-018-dsh-030/06-evidence/final-checks.md | probe tickets/unica-018-dsh-030/06-evidence/final-checks.md | `pnpm test`, `pnpm typecheck`, `pnpm build`, весь python-набор, линт скиллов, KB `lint --strict`, проверка запрещённых имён — exit 0; дифф только в `1C-DSH`; пакеты Unica и её код не изменены (сверка `git status` профиля/`pnpm-lock.yaml` профиля и диффа юнита); документация поведения — в `docs/UNICA.md` |
| К6.3 | Г10 | tickets/unica-018-dsh-030/06-evidence/pilot-fetch.md | probe tickets/unica-018-dsh-030/06-evidence/pilot-fetch.md | На пилоте `erp-demo` после обычного запуска DSH на собранном контуре (`lib/`) живой `ps -eo pid,ppid,args`/`/proc/<pid>/environ` показывает демон Unica с `LANG` UTF-8; `unica.run {op:"fetch", args:{}, dryRun:false}` через MCP — `ok:true` и `snapshotId` (без ручного перезапуска демона); `fetch.accept {snapshotId, dryRun:true}` — `ok:true`, `accepted:false`; `fetch.drop` — `ok:true`, `removed:true`; `git status` пилота после — как до (`?? .agents/upgrade/lock`); на базе T6 без правки `fetch` падает на аутентификации (факт из T4) |

## Носители

`src/index.ts`, новый модуль контура (локаль/демон Unica), `tests/unit/`,
`docs/UNICA.md` (или соответствующий документ канона), при необходимости
`docs/dsh-gates.md`.

## Не входит

Правка плагина Unica и её пакетов, PR к Unica, ишью поставщику (T5),
переписывание provider-настроек проекта, изменение пользователей базы.
