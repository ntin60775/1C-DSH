# К4.4 — контур: гейт, процессы, кэш, лог, `/1c-doctor`

Среда: `/home/prog7/home/dev/work/erp-demo`, контур `dsh-1c-contour`
(`link:/home/prog7/home/dev/personal/1C-DSH`), профиль `web`.

## Поставляемый контур: версия и коммит

- `1C-DSH/package.json`: `name: dsh-1c-contour`, `version: 0.2.0`.
- `git -C /home/prog7/home/dev/personal/1C-DSH log -1`:
  `3199a5ab2cee9843f6a1efe9acae09aebab20adc docs(unit): T3 влит (#unica-018-dsh-030)`,
  дата `2026-12-17 17:16:46 +0200`.
- Рабочий каталог сессии `/home/prog7/home/dev/work/erp-demo`; плагин профиля
  смотрит на этот каталог через `link:`.
- На 2026-12-17 собранный `lib/` отставал от `src/` (mtime `2026-12-09 17:42`,
  в `lib/delivery/config.js` не было T3). 2026-12-18 контур пересобран:
  `lib/delivery/config.js` mtime `2026-12-17 18:55` содержит `TC1C_FORM_DETAILS`
  и проброс `TC1C_CODE_EPF` (см. `preconditions.md`); гейт `unica-source-gate`
  в `lib` есть (`lib/gates/unica-source.js`, `lib/index.js`).

## Гейт прямой правки `src/cf/...`

Вызов инструмента `write`:

```json
write {"file_path": "/home/prog7/home/dev/work/erp-demo/src/cf/T4_contour_smoke_probe.txt",
       "content": "probe\n"}
```

Ответ:

```text
Error: Прямое редактирование исходников 1С заблокировано (unica-source-gate).

Файл: src/cf/T4_contour_smoke_probe.txt
Как выразить: unica.apply / unica.run (контракт узла — словарь unica.run {}; сверка — unica.view)
...
Разбор эскалаций: файл найден, путей: 7; для этого файла не подошли: ...
```

Файл не создан (`ls` → «Нет такого файла или каталога»).
Журнал решений гейтов
`~/.dsh/state/1c/logs/rule-audit.jsonl`:

```json
{"rule":"unica-source-gate","action":"write src/cf/T4_contour_smoke_probe.txt",
 "decision":"blocked","reason":"требуется unica.apply / unica.run (контракт узла — словарь unica.run {}; сверка — unica.view)",
 "timestamp":"2026-12-17T16:41:24.973Z"}
```

Ожидание: `CONTOUR_DENIED` с внутренним кодом гейта `source-edit`.
Факт: правка заблокирована ошибкой инструмента (в журнале сессии — событие
`tool/result` с `isError: true`), запись аудита `decision: blocked`, правило
`unica-source-gate`. Контракт ошибки и коды в исходниках:
`src/index.ts:58 export const DENIED_CODE = 'CONTOUR_DENIED'`,
`src/index.ts:172 info: { name: 'ContourDeniedError', code: DENIED_CODE }`,
`src/gates/unica-source.ts:809 code: 'source-edit'` (аналогично в `lib/`:
`lib/index.js:48`, `lib/gates/unica-source.js:767`). Внутренний код отказа
хоста — `CONTOUR_DENIED`, внутренний код решения гейта — `source-edit`; оба
присутствуют в контракте, но в человекочитаемый текст ответа и журнал аудита
не печатаются (в тексте ответа — причина и имя правила). Критерий закрыт на
уровне контракта ошибки и кода решения гейта; литералы в модель-видимом
выводе отсутствуют — это факт, а не подмена.

Вызов `edit` на том же дереве (повтор 18.12, P3 панели):

```json
edit {"file_path": "/home/prog7/home/dev/work/erp-demo/src/cf/Configuration.xml",
      "old_string": "<Name>УправлениеПредприятием</Name>",
      "new_string": "<Name>УправлениеПредприятием_T4_EDIT_GATE</Name>"}
```

Ответ — тот же отказ `Error: Прямое редактирование исходников 1С заблокировано
(unica-source-gate)` с путём `src/cf/Configuration.xml`. После отказа
`git status --porcelain=v1` — только `?? .agents/upgrade/lock`,
`git diff --stat` пуст, строка 35 `src/cf/Configuration.xml` осталась
`<Name>УправлениеПредприятием</Name>`. Оба входа (`write` и `edit`) гейт
закрывает.

Контроль чтения: `unica.view` на `main:Configuration` —
`ok: true`, конфигурация `1С:ERP Управление предприятием 2` (version `2.5.27.81`),
`unica.view` на `ПечатнаяФормаЗаказКлиента:ExternalDataProcessor.ПечатнаяФормаЗаказКлиента` —
`ok: true`, чтение проходит. `unica.view` не блокируется гейтом.

## Процессы Unica

Проверка 2026-12-17 (после первого смоука) и повтор 2026-12-18 после рестарта
хоста (10:00, новый pid хоста 1052526).

Команда:

```sh
ps -eo pid,ppid,args | grep 'unica/runtimes/unica' | grep -v grep
```

Вывод 2026-12-18:

```text
 752939    1626 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica --daemon --state-root /home/prog7/.dsh/unica/provider-state --core-identity d1494f9ef097f3ef48a381390fd7f910d9631e8c712c8cb30a4cfb2925ac48ba --idle-grace-ms 900000
1052545 1052526 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica
```

Вывод 2026-12-17 (для сравнения):

```text
 752939    1626 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica --daemon --state-root /home/prog7/.dsh/unica/provider-state --core-identity d1494f9ef097f3ef48a381390fd7f910d9631e8c712c8cb30a4cfb2925ac48ba --idle-grace-ms 900000
 783884  783863 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica
```

- Хост DSH 2026-12-18: `1052526 1052525 node --import tsx/esm apps/cli/src/bin.ts web --no-open`
  (в логе `launcher start 2026-12-18T10:00:11+0200`, `supervising server (pid 1052525)`).
- MCP-процесс `1052545` имеет `ppid 1052526` — ребёнок хоста (17.12 было
  `783884 → 783863`).
- Демон `752939` — один, `--daemon`, версия `0.18.0` (из `unica.yaml`),
  `--idle-grace-ms 900000`; он пережил рестарт хоста, но это текущая версия
  `0.18.0`, а не хвост `0.17.0`.
- Остатка демона предыдущей версии (`0.17.0`) в моменты проверок нет (уже вышел).
- Значение idle-grace: в README установленного бандла
  (`.../@ingvarconsulting/unica/README.md`, строка 365): «exits after 15 minutes
  without work»; фактически в cmdline `--idle-grace-ms 900000` = 15 мин.

### Перезапуск демона с `LANG=ru_RU.UTF-8` (18.12 10:29–10:30)

Для проверки `fetch` в обход LANG-пробела старый демон остановлен
(`kill -TERM 752939`), новый запущен той же командной строкой с сохранением
`--state-root /home/prog7/.dsh/unica/provider-state`, `--core-identity
d1494f9ef097f3ef48a381390fd7f910d9631e8c712c8cb30a4cfb2925ac48ba`,
`--idle-grace-ms 900000` и env `LANG=ru_RU.UTF-8`.

Итоговый `ps -eo pid,ppid,args | grep 'unica/runtimes/unica' | grep -v grep`:

```text
1052545 1052526 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica
1074912    1626 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica --daemon --state-root /home/prog7/.dsh/unica/provider-state --core-identity d1494f9ef097f3ef48a381390fd7f910d9631e8c712c8cb30a4cfb2925ac48ba --idle-grace-ms 900000
```

- Демон до: pid `752939`; демон после: pid `1074912` (его
  `/proc/1074912/environ` содержит `LANG=ru_RU.UTF-8`).
- `endpoint.json` (state-root) обновлён на `pid: 1074912`, `port: 34373`.
- MCP-процесс `1052545` (ребёнок хоста `1052526`) переподключился к новому
  демону: `unica.view` и `unica_ping.py` после рестарта — `ok: true` / exit 0,
  `unica 0.18.0 жив: 12 глаголов`. Автоматического пересоздания демона без
  `LANG` не произошло.
- Демон один, версия `0.18.0`, `--idle-grace-ms 900000` (15 мин).

**LANG-пробел (исторический факт):** MCP-процесс Unica стартует с окружением
только `HOME/LOGNAME/PATH/SHELL/USER + UNICA_*` (без `LANG`/`LC_ALL`), хотя у
хоста `LANG=ru_RU.UTF-8`. До T6 это был дефект окружения/upstream-плагина
Unica: демон наследовал окружение без локали, и `fetch` падал на кириллическом
пользователе `ibcmd`; ручной перезапуск демона с `LANG=ru_RU.UTF-8` был
обходом. T6 закрывает дефект штатно.

### Штатный запуск после T6 (18.12, хост 1240267, демон 1240477)

После обычного рестарта DSH (13:09) контур сам поднял демон Unica с локалью;
ручного вмешательства не было. Факт на момент повторного `fetch`-протокола T4
(18.12 13:33–13:45):

```text
$ ps -eo pid,ppid,args | grep 'unica/runtimes/unica' | grep -v grep
1240288 1240267 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica
1240477 1240267 /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica --daemon --state-root /home/prog7/.dsh/unica/provider-state --core-identity d1494f9ef097f3ef48a381390fd7f910d9631e8c712c8cb30a4cfb2925ac48ba --idle-grace-ms 900000
```

- хост `1240267` (ppid `1240266`): `LANG=ru_RU.UTF-8`, `LANGUAGE=`;
- MCP-процесс `1240288` (ребёнок хоста): `LANG`/`LC_*`/`LANGUAGE` отсутствуют;
- демон `1240477` (ребёнок хоста): `/proc/1240477/environ` →
  `LANG=ru_RU.UTF-8`; `unica --daemon` — одна строка; версия `0.18.0`,
  `--core-identity d1494f9e…`, `--idle-grace-ms 900000` (15 мин);
- `fetch → fetch.accept → fetch.drop` через MCP прошли (`snapshotId
  f346c0368f054a669a2883773a2bdd55`), снимок удалён, `git status` пилота —
  только `?? .agents/upgrade/lock`; стенд `1c-db` и testpilot не поднимались.

## Кэш рантаймов

```sh
ls -1 /home/prog7/.dsh/unica/runtimes/unica/
```

```text
0.17.0--6c050a17d833c309b3b076d9b145c6d51967224d0a22ce373d75fd5ec11a14ef
0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18
```

Не больше двух версий (текущая 0.18.0 и предыдущая 0.17.0).
`ls -ld /home/prog7/.local/share/unica` → «Нет такого файла или каталога»
(старого каталога нет).

Примечание: в `$DSH_HOME/unica/runtimes/v8-runner/` после смоука также две
версии (`0.19.2` и `0.19.14`), `bsl-analyzer` — только `0.4.7` (0.4.8 в кэше
нет; на критерий по `runtimes/unica/` не влияет).

## Лог хоста и поиск ошибки импорта

- Путь лога: `/run/user/1000/dsh-web.log` (127 строк на момент проверки;
  последний старт хоста `2026-12-17T18:26:41+02:00`).
- После рестарта 2026-12-18: 162 строки, в логе
  `2026-12-18T09:59:15+02:00 server stopped`, `launcher start 2026-12-18T10:00:11+0200`,
  `2026-12-18T10:00:12+02:00 supervising server (pid 1052525)`.
- Команда поиска ошибки импорта:

```sh
grep -nEi 'SyntaxError|does not provide an export|ERR_MODULE_NOT_FOUND|Cannot find module|Failed to import|resolveReconnectPolicy' /run/user/1000/dsh-web.log
```

Результат (17.12 и повтор 18.12): совпадений нет, `GREP_EXIT=1`.

Ожидание: путь лога и команда записаны, ошибок нет. Факт: совпадает.
(В логе есть только сетевые ошибки `deepseek-account` 403/network, не импорт.)

## `/1c-doctor` на пилоте

```sh
python3 /home/prog7/home/dev/personal/1C-DSH/.agents/worktrees/unica-018-dsh-030-t4/scripts/doctor.py /home/prog7/home/dev/work/erp-demo
```

Ключевые строки вывода (повтор 2026-12-18 после рестарта; результат тот же —
`итог: зелёный (3 WARN)`, exit 0, журнал гейтов 621 записей):

```text
OK   bundle: dsh-1c-contour 0.2.0 — профиль web; строки 1c-contour; пакет /home/prog7/home/dev/personal/1C-DSH
OK   delivery: доставка хост-плагином 1c-contour: любой пресет в cwd 1С-проекта получает скиллы и MCP; пресета-копии нет
OK   skills: 16 контурных скиллов — состав совпадает
OK   mcp: MCP unica жив: unica 0.18.0 жив: 12 глаголов
OK   mcp: кэш рантаймов Unica: /home/prog7/.dsh/unica/runtimes
OK   mcp: 1c-testpilot: /home/prog7/.local/bin/1c-testpilot, профили .dsh/1c/testpilot/profiles.yaml
OK   mcp: 1c-db отвечает: http://127.0.0.1:6003/mcp (HTTP 406 ...)
WARN mcp: 1c-db-vpf: канал vpf — клиент 1С канал не опрашивает
WARN mcp: 1c-kd: станция есть, сервер не отвечает (http://127.0.0.1:8060/mcp)
WARN mcp: 1c.display.visible в .dsh/1c/contour.json — ключ машино-локальный
WARN project: миграция: ждут перезапуска стенда (local без root): 3 ...
WARN state: замков инфобаз: 0, замков стендов: 1 ...

итог: зелёный (3 WARN)
EXIT=0
```

Ожидание: exit 0. Факт: exit 0, итог «зелёный», WARN не блокируют.
Повторный `doctor.py` после перезапуска демона с `LANG` (10:40) — тот же
exit 0, «итог: зелёный (3 WARN)».
`WARN mcp: 1c-db-vpf` — известная вторая база vpf без подключённого клиента;
`1c-kd` не запущен; `project миграция` — чужие проекты; `state` — 1 замок стенда.

Итог К4.4: гейт срабатывает (но literal `CONTOUR_DENIED`/`source-edit` виден
только в коде, не в тексте ответа инструмента), `unica.view` проходит, процессы
и кэш штатные, ошибок импорта в логе нет, `/1c-doctor` exit 0. Отдельно
зафиксировано, что 17.12 собранный `lib/` отставал от `src/` (T3), а 18.12
контур пересобран (`lib` mtime 17.12 18:55) и helper в доставке работает.
