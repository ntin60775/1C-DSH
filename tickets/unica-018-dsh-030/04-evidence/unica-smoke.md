# К4.2 — живой смоук Unica 0.18.0

Среда: сессия проекта `/home/prog7/home/dev/work/erp-demo`, MCP `unica` из профиля
`web` (бандл `@ingvarconsulting/unica` 0.18.0, `dsh-mcp-client 0.2.2-rc.5`).
Все вызовы MCP — через инструменты `mcp__unica__unica_*` этой сессии.

## 1. `unica_ping.py`

```sh
cd /home/prog7/home/dev/work/erp-demo
python3 /home/prog7/home/dev/personal/1C-DSH/.agents/worktrees/unica-018-dsh-030-t4/scripts/unica_ping.py --profile=web --timeout=300
```

Вывод и код:

```text
unica 0.18.0 жив: 12 глаголов
EXIT=0
```

Повтор с `--json`:

```json
{"code": 0, "message": "unica 0.18.0 жив: 12 глаголов", "version": "0.18.0",
 "verbs": ["apply", "check", "dependencies.install", "diff", "docs", "resolve",
           "run", "search", "task.cancel", "task.get", "task.result", "view"]}
```

Ожидание: exit 0, версия из `unica.yaml` (`0.18.0`), 12 инструментов; exit 2 на
первом вызове при докачке рантаймов — повтор. Факт: первый вызов сразу exit 0,
12 глаголов, exit 2 не возникал.

Повтор 2026-12-18 после рестарта хоста (10:00) и сборки контура: тот же вывод
`unica 0.18.0 жив: 12 глаголов`, `code: 0`, exit 0.

## 2. `unica.view` и `fetch`/`fetch.accept`/`fetch.drop`

### `unica.view`

`unica.view {}` вернул workspace:

```text
workspaceRoot: /home/prog7/home/dev/work/erp-demo
sourceSets: main (src/cf), ОбменСБитриксУправлениеСайтомERP,
  ВнешниеПечатныеФормы, Тесты, ПечатнаяФормаЗаказКлиента
effectiveSourceSet: main
dependencies: vanessa missing, yaxunit missing
```

`unica.view {at: "main:Configuration"}` вернул узел конфигурации
(`1С:ERP Управление предприятием 2`, version `2.5.27.81`, 22314 объектов,
`support.editable: false`, `configurationReadOnly`); `unica.view` проходит.

### `fetch`

Словарь `unica.run {}` содержит операции `fetch` / `fetch.accept` / `fetch.drop`
с `support.state: "supported"` (адаптер `v8-runner/0.19.14`), `dryRunRequired: true`.

Вызов:

```json
unica.run {op: "fetch", args: {}, dryRun: false}
```

Ответ — async task `0a944028-689b-477c-86ff-d4f5ce61b029`; `unica.task.result`:

```json
{"ok": false, "at": "fetch",
 "summary": "snapshot operations require the compatible bundled v8-runner",
 "diagnostics": [{"code": "unsupported_operation", "outcome": "goElsewhere"}]}
```

Причина на тот момент: в `$DSH_HOME/unica/runtimes/v8-runner/` был только
`0.19.2--f1d601...`, а манифест бандла требует `0.19.14--80099c...`. После вызова
`unica.dependencies.install` (п. 3) в кэше появился
`v8-runner/0.19.14--80099cb84fee21860500c2c1917ff823a50b4b25c90a1601baca5204a40145c4`
(mtime `2026-12-17 18:36:46`, `.ready.json` совпадает с манифестом).

Повтор `fetch` после остановки клиента `1c-db` (освобождена файловая база) — new task
`680603eb-0266-4b99-aa30-f4259a05b3fb`; `unica.task.result`:

```json
{"ok": false, "at": "fetch",
 "summary": "dump failed for source-set 'main' with exit code 255; stdout: Authentication in the infobase is required to perform the operation\nPassword <redacted>; stderr: Invalid seek",
 "diagnostics": [{"code": "provider_unavailable", "outcome": "needsHuman"}]}
```

Ранее, при работающем клиенте `1c-db`, была та же ошибка
(`task ff04ed0b-c13a-473a-9a19-e9bdf29a8b30`, `provider_unavailable`,
`Authentication in the infobase is required to perform the operation`, `Invalid seek`).

### Повтор 2026-12-18 после рестарта хоста и сборки контура

В кэше уже был `v8-runner 0.19.14` (`0.19.14--80099cb84fee...`). Вызов
`unica.run {op: "fetch", args: {}, dryRun: false}` 2026-12-18 дважды дал ту же
ошибку:

- task `a8902164-118b-49aa-a167-e95c0f58f56b` (10:09) → `ok: false`,
  `summary: "dump failed for source-set 'main' with exit code 255; stdout:
  Authentication in the infobase is required to perform the operation\nPassword
  <redacted>; stderr: Invalid seek"`, `diagnostics[0].code: "provider_unavailable"`,
  `outcome: "needsHuman"`;
- task `787a3337-0ad7-4d66-aede-9f8e79962fe9` (10:17–10:20) → точно такой же
  результат (`terminalEpochMs 1797582007028`).

### Диагноз причины `fetch` (18.12)

1. `v8project.local.yaml` содержит для `infobases.origin`:
   `connection: 'File=build/ib'`, `user: АгентРазраб`, поле `password` задано
   (значение в протокол не вывожу). Файл прочитан `v8-runner`.
2. `v8-runner` читает именно этот local-слой и передаёт реквизиты в `ibcmd`.
   Подтверждение — лог действий `build/logs/mcp/actions.log` от ручного
   воспроизведения с `--log-level debug` (2026-12-18 08:14–08:16 UTC):

   ```text
   DEBUG running process command="/opt/1cv8/x86_64/8.3.27.1859/ibcmd infobase --data /home/prog7/home/dev/work/erp-demo/build/ibcmd-data --db-path /home/prog7/home/dev/work/erp-demo/build/ib config export --user *** --password *** --force /tmp/t4-runner-stage-nw8tajvq"
   DEBUG process finished ... exit_code=0 stdout_bytes=143 stderr_bytes=0
   ```

   Ручной запуск `v8-runner --config v8project.yaml --infobase origin --log-level debug
   --json-message pull main --force --publication-stdio /tmp/t4-runner-stage-nw8tajvq
   --snapshot-only --snapshot-platform-from-sources --prepare-merge-baseline` с
   ответами протокола `selected → continue`, `ready → rejected` (как делает Unica
   для `fetch`) выбрал провайдера `ibcmd` (`/opt/1cv8/x86_64/8.3.27.1859/ibcmd`),
   выполнил выгрузку (`duration_ms: 146432`, stage 8.9 ГБ, `ibcmd exit_code=0`,
   `config generation-id` также `exit_code=0`); `exit 2` только из-за намеренного
   `ready → rejected` в моём протокольном скрипте. Ручной stage удалён
   (`rm -rf /tmp/t4-runner-stage-nw8tajvq`). То есть в окружении с нормальной
   локалью `v8-runner` и `ibcmd` работают и credentials передаются.
3. `v8-runner infobase check` (read-only) → `ok: true`,
   `platform_version: "8.3.27.1859"`, exit 0. `status --deep` на живой базе с
   клиентом `1c-db` завис (>120 с, отменён), как отдельный тест не использован.
4. Воспроизведение `ibcmd` с разным окружением (команда
   `ibcmd infobase --data .../build/ibcmd-data --db-path .../build/ib config
   generation-id --user <user> --password <password>`, значения маскированы):

   ```text
   no LANG (как у демона Unica) rc=255
     stdout: Authentication in the infobase is required to perform the operation
             Password for <нечитаемые байты кириллицы>:
     stderr: Invalid seek
   LANG=ru_RU.UTF-8        rc=0  stdout: 294d04421ebbc84a92d9f2a4eb40a2bc00000000
   LANG=C.UTF-8            rc=0  stdout: 294d04421ebbc84a92d9f2a4eb40a2bc00000000
   LC_ALL=ru_RU.UTF-8      rc=0  stdout: 294d04421ebbc84a92d9f2a4eb40a2bc00000000
   ```

5. Причина: MCP-процесс Unica (pid 1052545, окружение только
   `HOME`, `LOGNAME`, `PATH`, `SHELL`, `USER` + `UNICA_*`, без `LANG`/`LC_ALL`) и
   демон Unica (pid 752939) не имеют UTF-8 локали; `v8-runner` и запускаемый им
   `ibcmd` наследуют это окружение. При кириллическом имени пользователя
   (`АгентРазраб`) `ibcmd` без `LANG`/`LC_ALL` не читает имя, запрашивает пароль
   (`Password for ...:`) и падает с `Invalid seek`; с `LANG=C.UTF-8` или
   `ru_RU.UTF-8` всё работает. Это не ошибка `fetch.rs` (он передаёт `--config`,
   `--publication-stdio`, `--snapshot-only`, `--snapshot-platform-from-sources`,
   `--prepare-merge-baseline`) и не ошибка передачи credentials в `v8-runner`:
   пробел — отсутствие `LANG`/`LC_ALL` в окружении MCP-процесса Unica/демона
   (хост DSH имеет `LANG=ru_RU.UTF-8`, но MCP-процесс Unica его не получает).
   Исправление — оператором/поставщиком (передать `LANG`/`LC_ALL` в env
   MCP-процесса Unica либо использовать ASCII-имя пользователя); я код и конфиги
   не патчил.

### Работа через окружение: демон Unica под UTF-8 и успешный `fetch` (18.12)

Локальный патч Unica запрещён, поэтому проверен путь через окружение демона:

1. Остановлен старый демон `752939` (`kill -TERM 752939`; вышел, endpoint.json
   остался со старым pid).
2. Запущен новый демон той же командной строкой, с добавленной локалью:

   ```sh
   cd /home/prog7/.dsh/unica/provider-state
   setsid env -i HOME=/home/prog7 LOGNAME=prog7 USER=prog7 SHELL=/usr/bin/zsh \
     LANG=ru_RU.UTF-8 LANGUAGE= \
     PATH=... UNICA_ARTIFACT_CACHE=/home/prog7/.dsh/unica/runtimes \
     UNICA_HOST_CONTEXT_REQUIRED=1 \
     UNICA_PROVIDER_STATE_DIR=/home/prog7/.dsh/unica/provider-state \
     UNICA_RUNTIME_CACHE_DIR=/home/prog7/.dsh/unica/runtimes \
     UNICA_RUNTIME_MANIFEST=/home/prog7/.dsh/profiles/web/node_modules/@ingvarconsulting/unica/runtime-manifest.json \
     /home/prog7/.dsh/unica/runtimes/unica/0.18.0--cdf3340c25fbb87e88d02905469f5d7cb9802c657f5193a1cfb73d4f2a3daf18/linux-x64/bin/linux-x64/unica \
     --daemon --state-root /home/prog7/.dsh/unica/provider-state \
     --core-identity d1494f9ef097f3ef48a381390fd7f910d9631e8c712c8cb30a4cfb2925ac48ba \
     --idle-grace-ms 900000
   ```

   Новый демон: pid `1074912` (ppid 1626 после отсоединения от
   bash-обёртки), `/proc/1074912/environ` содержит `LANG=ru_RU.UTF-8`.
   `endpoint.json` обновлён: `pid: 1074912`, `port: 34373`.
   Лог запуска `/tmp/t4-unica-daemon-lang.log`:
   `unica daemon: previous v5 history remains unpublished (permission denied)`
   (не остановило запуск).
3. MCP-процесс `unica` `1052545` (ребёнок хоста `1052526`) переподключился к
   новому демону: после рестарта `unica.view {at: "main:Configuration"}` →
   `ok: true`; повторный `unica.view` на
   `ПечатнаяФормаЗаказКлиента:ExternalDataProcessor` → `ok: true`;
   `python3 scripts/unica_ping.py --profile=web --timeout=300 --json` →
   `{"code":0,"message":"unica 0.18.0 жив: 12 глаголов",...}`, exit 0.
   Демонов Unica в `ps` один — `1074912`; MCP-процесс один — `1052545`.
   Автоматического пересоздания демона без `LANG` не произошло (новый демон —
   запущенный мной с `LANG`).

4. Протокол `fetch` через MCP после этого:

   **`unica.run {op:"fetch", args:{}, dryRun:false}`** → task
   `f0feb0ac-3285-4463-9baf-56723f4e7a64`; `unica.task.result`:

   ```json
   {"ok": true,
    "summary": "fetch exported source set `main` of the infobase into .build/unica/fetch/0b81f6a54864430abbb8f24a73ee15f0; the sources, the runner's memory and the infobase are unchanged",
    "data": {"op": "fetch", "dryRun": false,
             "snapshotId": "0b81f6a54864430abbb8f24a73ee15f0",
             "snapshot": ".build/unica/fetch/0b81f6a54864430abbb8f24a73ee15f0",
             "sourceSet": "main", "extension": null, "target": "src/cf",
             "performedMode": "full",
             "sourceFingerprint": "sha256:cd4111a45e13bbb2ef11df3aae603978358ba6be42319ea9d0f78786aa8fc404",
             "generation": "294d04421ebbc84a92d9f2a4eb40a2bc00000000"},
    "changed": [{"path": ".build/unica/fetch/0b81f6a54864430abbb8f24a73ee15f0", "kind": "created"}]}
   ```

   **`unica.run {op:"fetch.accept", args:{"snapshotId":"0b81f6a54864430abbb8f24a73ee15f0"}, dryRun:true}`**
   → task `8a8c569b-75bf-41e9-89d3-6a0a18296e7d`; `unica.task.result`:

   ```json
   {"ok": true,
    "summary": "fetch.accept verified that the snapshot still matches the infobase generation",
    "data": {"op": "fetch.accept", "dryRun": true,
             "snapshotId": "0b81f6a54864430abbb8f24a73ee15f0",
             "sourceSet": "main", "extension": null,
             "generation": "294d04421ebbc84a92d9f2a4eb40a2bc00000000",
             "ready": true, "accepted": false}}
   ```

   Принятая база не менялась (`accepted: false`), сверка генерации успешна.

   **`unica.run {op:"fetch.drop", args:{"snapshotId":"0b81f6a54864430abbb8f24a73ee15f0"}, dryRun:false}`**
   → task `8334dedc-bfd4-49b4-bb06-ad9911b4ab19`; `unica.task.result`:

   ```json
   {"ok": true,
    "summary": "fetch.drop deleted the snapshot .build/unica/fetch/0b81f6a54864430abbb8f24a73ee15f0",
    "data": {"op": "fetch.drop", "dryRun": false,
             "snapshotId": "0b81f6a54864430abbb8f24a73ee15f0",
             "snapshot": ".build/unica/fetch/0b81f6a54864430abbb8f24a73ee15f0",
             "removed": true},
    "changed": [{"path": ".build/unica/fetch/0b81f6a54864430abbb8f24a73ee15f0", "kind": "deleted"}]}
   ```

   После `fetch.drop` в `.build/unica/fetch` осталась только пустая служебная
   `.fetch-cleanup`; она и `.build/unica/fetch` удалены `rmdir` (exit 0), каталога
   нет. `git status` `erp-demo` не изменился (`?? .agents/upgrade/lock`,
   HEAD `c9f230803401f98522500ce9820d3a37932f9c6c`).

### Штатный протокол после T6 (18.12, хост 1240267, демон 1240477)

T6 (`1795531` в `main`, `main` смержен в T4 `7d43d58`) закрыл дефект штатно:
после обычного рестарта DSH контур сам поднял демон Unica с UTF-8 локалью,
ручного перезапуска не было. Стенд `1c-db` и testpilot-клиент при этом не
поднимались; `erp-demo` оставался в исходном состоянии.

Процессы и окружение:

- хост DSH `1240267` (ppid `1240266`), `/proc/1240267/environ`:
  `LANG=ru_RU.UTF-8`, `LANGUAGE=`;
- демон Unica: один процесс `1240477 1240267 .../unica --daemon --state-root
  /home/prog7/.dsh/unica/provider-state --core-identity d1494f9ef...`;
  `/proc/1240477/environ` содержит `LANG=ru_RU.UTF-8`; `unica --daemon` —
  одна строка;
- MCP-процесс Unica `1240288 1240267 .../unica`; в его `/proc/1240288/environ`
  `LANG`/`LC_*`/`LANGUAGE` отсутствуют — остаётся только extra-набор
  `UNICA_*` + `HOME/LOGNAME/PATH/SHELL/USER`;
- `unica.run`-вызовы шли через MCP в сессии `erp-demo`; руками демон не
  перезапускался.

Протокол:

1. **`unica.run {op:"fetch", args:{}, dryRun:false}`** → task
   `d1ae3f1b-c629-4d12-b24a-3b08c7d5c119`: `ok: true`,
   `snapshotId: f346c0368f054a669a2883773a2bdd55`, `summary`:
   ``fetch exported source set `main` of the infobase into .build/unica/fetch/f346c0368f054a669a2883773a2bdd55; the sources, the runner's memory and the infobase are unchanged``.
   `data`: `sourceSet: main`, `performedMode: full`,
   `sourceFingerprint: sha256:cd4111a45e13bbb2ef11df3aae603978358ba6be42319ea9d0f78786aa8fc404`,
   `generation: 294d04421ebbc84a92d9f2a4eb40a2bc00000000`; `changed: created`.
2. **`unica.run {op:"fetch.accept", args:{"snapshotId":"f346c0368f054a669a2883773a2bdd55"}, dryRun:true}`**
   → task `98bf8646-ea32-451b-a85b-b424058c0c10`: `ok: true`,
   `summary: fetch.accept verified that the snapshot still matches the infobase generation`,
   `ready: true`, `accepted: false`,
   `generation: 294d04421ebbc84a92d9f2a4eb40a2bc00000000`.
3. **`unica.run {op:"fetch.drop", args:{"snapshotId":"f346c0368f054a669a2883773a2bdd55"}, dryRun:false}`**
   → task `4dd1af26-6c38-4e71-b0f6-72036ee10324`: `ok: true`,
   `summary: fetch.drop deleted the snapshot .build/unica/fetch/f346c0368f054a669a2883773a2bdd55`,
   `removed: true`, `changed: deleted`.

После drop в `.build/unica/fetch` осталась только пустая `.fetch-cleanup`;
удалена `rmdir .build/unica/fetch/.fetch-cleanup .build/unica/fetch` (exit 0).
`git -C /home/prog7/home/dev/work/erp-demo status --porcelain=v1` →
`?? .agents/upgrade/lock`; `git diff --stat` пуст, `git diff --quiet` — exit 0.

**Статус LANG-пробела (история и закрытие):** старый факт выше (MCP-процесс
Unica и демон без `LANG`, `fetch` → `provider_unavailable` на кириллическом
пользователе `ibcmd`; ручной перезапуск демона с `LANG` как обход) сохранён как
база. После T6 контур сам обеспечивает демону `LANG=ru_RU.UTF-8`, MCP-процесс
по-прежнему без локали; штатный `fetch` проходит без вмешательства.

Итог `fetch` (исторический, до работы через окружение): снимок не был создан.
`fetch.accept` с `{snapshotId, dryRun: true}` и `fetch.drop` с
`{snapshotId, dryRun: false}` **не вызывались** (нет `snapshotId`). После ошибок
остался пустой каталог `.build/unica/fetch/.fetch-cleanup`; он удалён (`rmdir`
успешен, `fetch` отсутствует). Временные lock-файлы `src/.dump-*.lock` появились
на время dump и исчезли сами; в итоговом `git status` их нет.

## 3. `unica.dependencies.install {components: ["yaxunit"]}`

```json
unica.dependencies.install {"components": ["yaxunit"]}
```

Ответ — async task `9e28f301-d6cb-41b3-bdc9-c4360e94278a`; `unica.task.result`:

```json
{"ok": true, "summary": "pinned dependencies are ready",
 "data": {"components": [{"component": "yaxunit", "version": "25.12",
   "asset": "YAxUnit-25.12.cfe",
   "assetSha256": "805a2277c997a3c24be0b0d080696479e91e4a15ed7e27aaf3991a7346522d70",
   "path": "/home/prog7/.dsh/unica/provider-state/dependencies/tools/pinned-v1/c221438c78d1a90f270c73a24cf9b2a485b206733f9d0f368997dfd301fa8ed8/YAxUnit.cfe",
   "reused": false}]}}
```

Ожидание: успешный результат, кэш остаётся штатным состоянием. Факт: успех;
файл `YAxUnit.cfe` лежит в штатном кэше `provider-state/dependencies/tools/pinned-v1/...`,
`provider-state/dependencies/yaxunit-25.12-805a....json` записан; в git пилота
ничего не изменилось.

## 4. `unica.apply`: EPF-реквизит и отказ `right.add`

### 4.1. Правка реквизита EPF `ПечатнаяФормаЗаказКлиента`

Сверка перед структурной правкой (непустая): `unica.docs` с запросом
`"реквизит внешней обработки attribute.add"`, `ok: true`, три секции с
совпадениями (`platform-syntax-help` syntax-context returned 2/total 15488,
platform-guides 2/271, `v8std` 1/11; `searchComplete: true`).

`unica.view {at: "ПечатнаяФормаЗаказКлиента:ExternalDataProcessor.ПечатнаяФормаЗаказКлиента"}`
показал ветки и `can`: `props.set`, `attribute.add`, `tabularSection.add`,
`form.add`, `form.set`, `template.add`; контракт `Can.attribute.add` прочитан.

План:

```json
unica.apply {
  at: "ПечатнаяФормаЗаказКлиента:ExternalDataProcessor.ПечатнаяФормаЗаказКлиента",
  ops: [{"op": "attribute.add", "args": {"items": [{
    "name": "Т4СмоукРеквизит",
    "synonym": "ru = 'Т4 смоук'; en = 'T4 smoke'",
    "type": {"variants": [{"kind": "string", "length": 50, "allowedLength": "variable"}]}
  }]}}]
}
```

Результат: `ok: true`, `mode: "preview"`, `executionToken: "3dca4ddf-7266-4fcb-8ab8-da27338ef7d6"`,
`changedFiles: ["ПечатнаяФормаЗаказКлиента.xml"]`.
`unica.diff` по токену показал до/после: добавлен
`<Attribute uuid="a975d915-be58-4b1c-85cb-d83000994414">` с `Name Т4СмоукРеквизит`.
Запись токеном: `ok: true`, `mode: "published"`, `metadata apply published atomically`,
`changedFiles: ["ПечатнаяФормаЗаказКлиента.xml"]`.
Пост-чтение `unica.view` ветки `Attribute`: `total: 1`, элемент
`Т4СмоукРеквизит` с `synonym` и типом string(50, variable). `git diff` пилота:
1 файл, +42 строки, только `ПечатнаяФормаЗаказКлиента.xml`.

### 4.2. `right.add` на узле роли с перечислением — ожидаемый отказ

Перед вызовом снова непустая сверка: `unica.docs` с запросом
`"права роли перечисление right.add"` (`ok: true`, три секции с совпадениями,
например `platform-syntax-help` 2/1725, `platform-guides` 2/311, `v8std` 1/54).

`unica.view {at: "main:Role.ПолныеПрава"}`:
`can`: `right.add` с `blocked: {"reason": "configurationReadOnly"}` (узел роли в
основной конфигурации на поддержке/read-only), а также список `Right` count 2945.
`unica.view {at: "main:Enum"}` отдал, в частности, `main:Enum.ВидыЦенностей`.

Вызов плана:

```json
unica.apply {
  at: "main:Role.ПолныеПрава",
  ops: [{"op": "right.add", "args": {"items": [
    {"object": "Enum.ВидыЦенностей", "rights": {"View": true}}
  ]}}]
}
```

Фактический отказ:

```json
Error: {"summary": "metadata object `Enum.ВидыЦенностей` has no role rights",
        "diagnostics": [{"code": "bad_value", "outcome": "fixCall",
                         "message": "metadata object `Enum.ВидыЦенностей` has no role rights"}]}
```

Ожидание: операция `right.add` на узле роли/перечисления ожидает отказ. Факт:
отказ получен; диагностика `bad_value` — у перечисления нет прав роли (платформенное
правило; отдельный отказ `configurationReadOnly` на этом вызове не сработал,
поскольку сначала проверяется отсутствие прав у перечисления).

## Повтор цикла EPF с сверкой перед обеими правками (18.12)

Первый откат EPF (17.12) выполнен без записанной сверки `unica.docs` перед
`attribute.remove` — это замечание панели. Цикл повторён со сверкой перед
каждой правкой:

1. `unica.docs {query: "attribute.add реквизит внешней обработки
   ExternalDataProcessor", limit: 5}` → `ok: true`, `searchComplete: true`;
   совпадения: platform-syntax-help/syntax-context 2/16452,
   platform-syntax-help/platform-guides 2/279, v8std/public-standards 1/11.
   `unica.apply` `attribute.add` (реквизит `Т4СмоукРеквизит`, string 50) →
   план `ok: true`, `executionToken: 33458771-2ad6-462d-9eb6-894d7de50b1f`,
   `changedFiles: ["ПечатнаяФормаЗаказКлиента.xml"]`; запись токеном →
   `ok: true`, `summary: metadata apply published atomically`, `mode:
   published`, `operationCount: 1`; `unica.view` ветки `Attribute` → `total: 1`.
2. `unica.docs {query: "attribute.remove реквизит внешней обработки
   ExternalDataProcessor", limit: 5}` → `ok: true`, `searchComplete: true`;
   совпадения: platform-syntax-help/syntax-context 2/16377,
   platform-syntax-help/platform-guides 2/273, v8std/public-standards 1/11.
   `unica.apply` `attribute.remove` (узел `...Attribute.Т4СмоукРеквизит`) →
   план `ok: true`, `executionToken: c02ff83e-d2fe-4f00-9e3e-e321a4814156`;
   запись токеном → `ok: true`, `summary: metadata apply published atomically`,
   `operationCount: 1`; `unica.view` корня EPF → `Attribute` count `0`,
   `Template` 1, `Module` 1; `git status` пилота — только
   `?? .agents/upgrade/lock`, `git diff --stat` пуст.

Обе структурные правки повтора выполнены после непустой сверки `unica.docs`;
пилот в исходном состоянии.

## Замечание о базе T4

Пункт критерия «на базе T4 живой профиль 0.17.0 и новых операций в нём нет, хотя
код/канон из T2 уже есть». Проверено 2026-12-17 до визита:

```text
$ python3 -c "import json; d=json.load(open('/home/prog7/.dsh/profiles/web/node_modules/@ingvarconsulting/unica/runtime-manifest.json')); print(d.get('pluginVersion'))"
0.17.0
$ git -C /home/prog7/home/dev/personal/1C-DSH/.agents/worktrees/unica-018-dsh-030-t4 show 3199a5a:unica.yaml | sed -n '6,10p'
tag: v0.18.0          # тег релиза IngvarConsulting/unica; он же тег каталога
unica: 0.18.0         # ядро (MCP-оркестратор)
bsl-analyzer: 0.4.8   # движок BSL-анализа
v8-runner: 0.19.14    # раннер 1С
min: 0.18.0           # минимальное ядро, ниже которого контур не работает
$ git ... show 3199a5a:scripts/unica_ping.py | sed -n '39,43p'
REQUIRED_VERBS = { "view", "apply", "resolve", "search", "check", "diff", "run", "docs",
  "dependencies.install", "task.get", "task.result", "task.cancel" }
$ grep -rn "dependencies.install|fetch.accept" /tmp/unica-017/crates --include='*.rs' | wc -l
0   (клон тега v0.17.0; в клоне v0.18.0 оба глагола есть)
```

То есть на базе T4 (после T2) в дереве уже 12 глаголов и `unica.yaml` v0.18.0,
а живой профиль до визита — 0.17.0; новых операций `dependencies.install` /
`fetch*` в исходниках 0.17.0 нет, в 0.18.0 они есть. После визита живой
профиль — 0.18.0, новые операции в словаре присутствуют.

Итог К4.2: ping/view/dependencies.install/apply EPF/отказ `right.add` — выполнены;
`fetch` до рестарта демона под `LANG` падал (`unsupported_operation` до появления
v8-runner 0.19.14; затем `provider_unavailable` — `ibcmd` не аутентифицирует
кириллического пользователя без UTF-8 локали). После перезапуска демона с
`LANG=ru_RU.UTF-8` полный протокол `fetch → fetch.accept (dryRun:true) →
fetch.drop` прошёл через MCP; снимок убран, `git status` пилота не изменился.
После T6 тот же штатный протокол прошёл без ручного перезапуска: демон `1240477`
запущен контуром с `LANG=ru_RU.UTF-8`, MCP-процесс `1240288` — без локали,
`fetch`/`fetch.accept`/`fetch.drop` — `ok`, снимок удалён, пилот чист.
