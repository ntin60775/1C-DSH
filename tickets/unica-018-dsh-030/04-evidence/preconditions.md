# К4.1 — предусловия живого смоука `erp-demo`

Проверка выполнена 2026-12-17 в сессии проекта `/home/prog7/home/dev/work/erp-demo`
после визита оператора (обновление Unica в профиле `web`, `Testpilot.epf`,
`TC1C_CODE_EPF`, рестарт DSH, подъём стенда). Продолжение 2026-12-18: хост DSH
перезапущен в 10:00, контур пересобран, стенд поднят заново (см. ниже).

## Состояние до визита (база T4)

Факты до визита оркестратор снял 2026-12-17 до обновления профиля:

```text
$ python3 -c "import json; d=json.load(open('/home/prog7/.dsh/profiles/web/node_modules/@ingvarconsulting/unica/runtime-manifest.json')); print(d.get('pluginVersion'))"
0.17.0
$ python3 -c "import json; d=json.load(open('/home/prog7/.dsh/profiles/web/node_modules/@ingvarconsulting/unica/package.json')); print(d.get('version'), d.get('dependencies'))"
0.17.0 {'@deepseek-ai/dsh-mcp-client': '0.2.2-rc.5', '@modelcontextprotocol/client': '2.2.0'}
$ env | grep -E '^(DSH_HOME|TC1C_CODE_EPF|DSH_PROFILE|DSH_1C_)=' 
DSH_PROFILE=web
DSH_HOME=/home/prog7/.dsh
(TC1C_CODE_EPF нет)
$ find /home/prog7/home/dev/work -maxdepth 3 -iname 'Testpilot.epf'
(пусто)
$ ~/.local/venvs/1c-testpilot/bin/python -c "import importlib.metadata as m; print(m.version('1c-testpilot'))"
1.10.0
$ bash scripts/start_1c_db.sh /home/prog7/home/dev/work/erp-demo --status
порт 6003: свободен; процессы с базой в cmdline: не найдено;
лок 1Cv8.1CL: нет; stand-замок: свободен; дисплей: не занят
```

То есть до визита: профиль `web` держал Unica `0.17.0` с зависимостью
`@deepseek-ai/dsh-mcp-client 0.2.2-rc.5`, `1c-testpilot 1.10.0` установлен,
`TC1C_CODE_EPF` и `Testpilot.epf` не заданы, стенд не поднят. Helper T3 был в
исходниках доставки (`src/delivery/config.ts`), но работающий `lib/` был от
2026-12-09 и его не содержал (см. ниже). Ниже — факты после визита.

## Бандл Unica в профиле `web`

Команда:

```sh
python3 -c "import json; m=json.load(open('/home/prog7/.dsh/profiles/web/node_modules/@ingvarconsulting/unica/runtime-manifest.json')); print(m['pluginVersion'], m['release']['tag'], m['source']['commit'])"
```

Вывод:

```text
0.18.0 v0.18.0 be83f80a658ae7bcb0e203832103d4fb50a48a5f
```

`package.json` бандла: `"version": "0.18.0"`, зависимость
`"@deepseek-ai/dsh-mcp-client": "0.2.2-rc.5"`.
Фактически установленный пакет зависимости:
`/home/prog7/.dsh/profiles/web/node_modules/@deepseek-ai/dsh-mcp-client/package.json`
→ `"version": "0.2.2-rc.5"`.

Ожидание К4.1: `pluginVersion: 0.18.0`, зависимость `dsh-mcp-client 0.2.2-rc.5`.
Факт: совпадает.

## Хост DSH и окружение

- Процесс хоста: `783863 783862 node --import tsx/esm apps/cli/src/bin.ts web --no-open`.
- Лог хоста `/run/user/1000/dsh-web.log`: последний старт
  `2026-12-17T18:26:41+02:00 dsh web supervisor: supervising server (pid 783862)`.
  До этого `dsh web supervisor: server stopped (code 0)` в `18:26:38` — рестарт был.
- Окружение хоста (`/proc/783863/environ`):
  `TC1C_CODE_EPF=/home/prog7/.local/share/testpilot/Testpilot.epf`,
  `DSH_PROFILE=web`, `DSH_HOME=/home/prog7/.dsh`.

### Рестарт 2026-12-18 10:00

Лог `/run/user/1000/dsh-web.log`:

```text
2026-12-18T09:59:15+02:00 dsh web supervisor: server stopped (code 0)
=== launcher start 2026-12-18T10:00:11+0200
2026-12-18T10:00:12+02:00 dsh web supervisor: supervising server (pid 1052525)
2026-12-18T10:00:12+02:00 dsh web supervisor: starting server
```

Фактические процессы после рестарта:

```text
1052526 1052525 node --import tsx/esm apps/cli/src/bin.ts web --no-open
1052545 1052526 .../unica/runtimes/unica/0.18.0--cdf3340c.../linux-x64/unica
```

Окружение хоста `/proc/1052526/environ`:
`LANG=ru_RU.UTF-8`, `TC1C_CODE_EPF=/home/prog7/.local/share/testpilot/Testpilot.epf`.

## `Testpilot.epf`

```text
/home/prog7/.local/share/testpilot/Testpilot.epf 110128 2026-12-17 17:29:37.781097523 +0200
sha256 39e2d4e34de3fca0916e66bc048b44c93025ebdb5c13bb1fb78f400ec15a4b6d
```

Путь совпадает с `TC1C_CODE_EPF`. Происхождение — ассет релиза, проверено
командами:

```sh
$ gh release view v1.10.0 -R ROCTUP/1c-testpilot --json assets \
    --jq '.assets[] | "\(.name) \(.size) \(.url)"'
Testpilot.epf 110128 https://github.com/ROCTUP/1c-testpilot/releases/download/v1.10.0/Testpilot.epf
$ gh release download v1.10.0 -R ROCTUP/1c-testpilot -p Testpilot.epf \
    -D /home/prog7/.local/share/testpilot --clobber
$ sha256sum /home/prog7/.local/share/testpilot/Testpilot.epf
39e2d4e34de3fca0916e66bc048b44c93025ebdb5c13bb1fb78f400ec15a4b6d  .../Testpilot.epf
```

Размер файла (`110128`) совпадает с ассетом релиза; sha256 снят с
загруженного файла.

## Установленный `1c-testpilot`

```sh
/home/prog7/.local/venvs/1c-testpilot/bin/python -m pip show 1c-testpilot
```

```text
Name: 1c-testpilot
Version: 1.10.0
Location: /home/prog7/.local/venvs/1c-testpilot/lib/python3.13/site-packages
```

Ожидание: `1.10.0`. Факт: совпадает. `importlib.metadata.version('1c-testpilot')`
также вернул `1.10.0`.

Примечание: MCP-сервер в handshake сообщает
`serverInfo: {"name":"1c-testpilot","version":"1.30.0"}` — строка версии сервера
не совпадает с версией пакета; версия установленного пакета по `pip show` и
`importlib.metadata` — `1.10.0`.

## Стенд `erp-demo`

На старте смоука (до моей остановки для testpilot/fetch) `start_1c_db.sh --status`:

```text
url: http://127.0.0.1:6003/mcp
контур: test (источник marker)
порт 6003: слушает pid 787400 (python) — прокси тулкита
процессы с базой в cmdline (3):
  pid 787615 (distrobox): File=/home/prog7/home/dev/work/erp-demo/build/ib
  pid 787621 (podman): File=/home/prog7/home/dev/work/erp-demo/build/ib
  pid 787708 (1cv8c): File=/home/prog7/home/dev/work/erp-demo/build/ib
база: File=/home/prog7/home/dev/work/erp-demo/build/ib
дисплей: :90 (pid 787562, корень /home/prog7/home/dev/work/erp-demo)
канал: клиент опрашивает канал — last_seen_seconds_ago: 0.364
```

Стенд поднят: прокси `:6003`, клиент 1С на Xvfb `:90`, MCP `1c-db` отвечает.
Позже (см. `testpilot-smoke.md` и `rollback.md`) стенд останавливался
`start_1c_db.sh --stop` из-за файловой базы и перезапускался. 2026-12-18
оркестратор поднял стенд заново (прокси 6003, клиент `1cv8c` 1054757 на `:90`);
на время testpilot-смоука я снова временно останавливал и перезапускал стенд
(см. `testpilot-smoke.md`); к концу проверки стенд поднят (`прокси 1071283`,
`Xvfb :90 pid 1071453`, клиент `1cv8c 1071597`).

## Исходники пилота

```text
HEAD c9f230803401f98522500ce9820d3a37932f9c6c
git status --porcelain=v1:
?? .agents/upgrade/lock
```

Контур проекта: `.dsh/1c/contour` = `test`; база `File=build/ib`.

## Helper в доставке (T3) и живой профиль

В исходниках контура (`/home/prog7/home/dev/personal/1C-DSH/src/delivery/config.ts`):

```text
657:  const codeEpf = processEnv['TC1C_CODE_EPF']
679:          TC1C_FORM_DETAILS: 'true',
680:          ...(codeEpf ? { TC1C_CODE_EPF: codeEpf } : {}),
```

то есть helper HTML-полей в коде доставки есть.

2026-12-18 контур пересобран: `/home/prog7/home/dev/personal/1C-DSH/lib/delivery/config.js`
имеет mtime `2026-12-17 18:55` и содержит обе строки T3:

```text
lib/delivery/config.js:476: const codeEpf = processEnv['TC1C_CODE_EPF'];
lib/delivery/config.js:497: TC1C_FORM_DETAILS: 'true',
lib/delivery/config.js:498: ...(codeEpf ? { TC1C_CODE_EPF: codeEpf } : {}),
```

Фактическое окружение MCP-процесса `1c-testpilot` (pid 1057502, ребёнок хоста 1052526):

```text
TC1C_CODE_EPF=/home/prog7/.local/share/testpilot/Testpilot.epf
TC1C_TRANSPORT=stdio
TC1C_PROFILES_FILE=/home/prog7/home/dev/work/erp-demo/.dsh/1c/testpilot/profiles.yaml
TC1C_CODE_EXECUTION=false
TC1C_QUERY_EXECUTION=false
TC1C_METADATA=false
TC1C_FUNCTIONS=false
TC1C_FORM_DETAILS=true
```

Ожидание К4.1 («helper в доставке есть») после пересборки и рестарта 18.12
выполнено: `TC1C_FORM_DETAILS=true` и `TC1C_CODE_EPF` приходят в MCP-процесс.
Ранее (17.12) работающий `lib/` был от 2026-12-09 и этих переменных не содержал;
это исправлено сборкой 17.12 18:55 и рестартом 18.12 10:00.

## Подтверждение оператора

Подтверждено оператором (ответ на вопрос оркестратора): временно править
реквизит внешней обработки `src/epf/ПечатнаяФормаЗаказКлиента` (EPF; ERF в
проекте нет), форму с HTML-полем проверять на
`Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента`, после смоука всё
откатить. 18.12 оператор подтвердил замену формы для HTML на
`Документ.ЭлектронноеПисьмоВходящее.Форма.ФормаДокумента` (форма не открылась:
документов в базе нет), затем разрешил временно создать исходящий документ
через `1c-db` с правом оставить его (создан и удалён; см. `rollback.md`,
`testpilot-smoke.md`).

Итог К4.1: версии/пути/стенд/подтверждение — совпадают; helper в доставке —
есть и в `src/`, и в пересобранном `lib/` (`TC1C_FORM_DETAILS=true` и
`TC1C_CODE_EPF` в MCP-процессе после рестарта 18.12 10:00).
