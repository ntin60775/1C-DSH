# Отчёт члена консилиума: окружение

- маршрут: deepseek-flash (слот pool активной раскладки; provider/model в брифе не назван)
- уровень: не передан в брифе
- проекция: окружение
- статус: выполнен; находок 8 (P1 — 2, P2 — 4, P3 — 2)

Спека: `docs/plans/unica-018-dsh-030.md` (утверждена на план-гейте 2026-12-17).

## Находки

### 1. Окружение testpilot 1.10 в критериях не подготовлено

- проекция: окружение
- приоритет: P1
- место: `docs/plans/unica-018-dsh-030.md:30-35` (Г1), `:65-75` (Г5); `scripts/install_testpilot.sh:11`
- утверждение: Г5 предполагает живой смоук на testpilot 1.10.0 (краткие описания по умолчанию, HTML-поля, чтение формы), но в критериях нет шага установки 1.10.0 в окружение контура; Г1 меняет только дефолт `TESTPILOT_PIN`.
- доказательство: установленный venv контура — `~/.local/venvs/1c-testpilot/lib/python3.13/site-packages/1c_testpilot-1.9.2.dist-info` (1.9.2). `scripts/install_testpilot.sh` — единственный установщик (`~/.local/venvs/1c-testpilot`, симлинк `~/.local/bin/1c-testpilot`), его запуск в спеке не назван. `TC1C_MCP_DESCRIPTIONS` и HTML-действия есть только в 1.10 (`README` upstream v1.10.0, стр. 369 и 887-893 TOOLS); в 1.9.2 их нет. Пока не выполнены `scripts/install_testpilot.sh` с пином v1.10.0 и перезапуск MCP-сервера, Г4/Г5 проверяют старую версию.
- что править: добавить в критерии/ограничения шаг «выполнить `scripts/install_testpilot.sh`, в протокол записать установленную версию (`1c_testpilot-1.10.0.dist-info`)»; заказать порядок: установка testpilot → установка Unica → рестарт DSH → смоук (иначе MCP-сервер testpilot остаётся на 1.9.2).

### 2. HTML-поле через MCP testpilot не получит Testpilot.epf: предусловие Г5 недостижимо

- проекция: окружение
- приоритет: P1
- место: `docs/plans/unica-018-dsh-030.md:65-68` (Г5), `:113-116` (Рамки), `:129-132` (Ограничения); `src/delivery/config.ts:669-676`; pilot `.dsh/1c/testpilot/profiles.yaml`
- утверждение: Г5 называет предусловием «оператор берёт asset релиза и подключает на форме с HTML-полем»; этого достаточно для HTML-действий MCP testpilot? Нет: контурная доставка MCP-сервера testpilot принудительно выключает выполнение и не задаёт путь к обработке, а testpilot 1.10 без включённого helper не открывает `Testpilot.epf` при запуске клиента.
- доказательство: testpilot v1.10.0 `app/_code_execution.py`: `Settings.enabled` = code OR query OR metadata_enabled OR functions OR `form_details == 'true'` (строки 71-72); `launch_path()` при `not python_api and not SETTINGS.enabled` возвращает `None` (строки 239-246), т.е. `/Execute <Testpilot.epf>` не добавляется (`app/_runtime.py:1767`). В MCP-пути `python_api=False` (`_execution` устанавливается только в Python `Runtime.call`), а явный параметр `code_epf` в MCP `launch_client` запрещён: `profile_only_setting` (`app/_runtime.py:11207-11208`). Контурная доставка задаёт `TC1C_CODE_EXECUTION: 'false'`, `TC1C_QUERY_EXECUTION: 'false'`, `TC1C_METADATA: 'false'`, `TC1C_FUNCTIONS: 'false'` и не задаёт `TC1C_FORM_DETAILS` (`src/delivery/config.ts:669-676`), поэтому по умолчанию `enabled=False`; `TC1C_CODE_EPF` не пробрасывается доставкой. В профиле пилота `main` нет `code_epf`, `desktop: isolated` (`.dsh/1c/testpilot/profiles.yaml`); править профиль проекта Рамки запрещают (`:113-116`). По `docs/TOOLS.md` v1.10 (стр. 887-893) DOM-действия HTML и `form_details` появляются только у подключённой Testpilot.epf; для MCP нужны `TC1C_CODE_EPF` и `TC1C_FORM_DETAILS=true`. При этом `_form_details.py` (CAPABILITY `form_details_projection`) тоже требует helper.
- что править: назвать реальный путь подключения. Минимум — добавить в доставку `TC1C_FORM_DETAILS: 'true'` (`src/delivery/config.ts`, это репозиторий контура) и назвать, откуда оператор задаёт путь (`TC1C_CODE_EPF` в окружении хоста до рестарта либо `code_epf` в профиле, но профиль проекта — решение оператора вне юнита); при ручном подключении — назвать видимый дисплей/профиль и форму с HTML-полем. В протокол смоука — конкретный узел/форма и что 1С-клиент запущен с обработкой.

### 3. Установка Unica 0.18.0 в профиль опирается на пин, который делается не в unica.yaml

- проекция: окружение
- приоритет: P2
- место: `docs/plans/unica-018-dsh-030.md:65-69` (Г5), `:129-131` (Ограничения), `:159` (Контекст)
- утверждение: спека говорит «после установки Unica 0.18.0 в профиль и рестарта DSH», но не называет, что именно обновляется в профиле `web` и каким способом.
- доказательство: в `~/.dsh/profiles/web/package.json` плагин `@ingvarconsulting/unica` привязан не к тегу/индексу, а к `github:IngvarConsulting/unica-marketplace#71e1d418dd87aaa6f1d69337fef1a1eb1a98ebb0&path:/plugins/unica`; `pnpm-lock.yaml` фиксирует этот же коммит и версию `0.17.0`. По `unica-marketplace` тег v0.17.0 → коммит `71e1d418…`, тег v0.18.0 → `7a929a4976cbeca505032b6cd440278bd84709e5`. Установленный `runtime-manifest.json` имеет `pluginVersion: 0.17.0`. Процедура в `docs/UNICA.md` (раздел «Установка и обновление») описывает кастомный индекс и тег, а фактический профиль стоит прямой GitHub-зависимостью на коммит. Обновление только `unica.yaml` + рестарт оставит бандл 0.17.0, и `unica_ping.py --profile web` покажет 0.17.0.
- что править: назвать оператору точное действие обновления плагина в профиле `web` (обновить `@ingvarconsulting/unica` до коммита marketplейса тега v0.18.0/индекса v0.18.0) и включить в протокол проверку `runtime-manifest.json` → `pluginVersion: 0.18.0` до смоука.

### 4. Команда проверки процессов даёт ложные совпадения

- проекция: окружение
- приоритет: P2
- место: `docs/plans/unica-018-dsh-030.md:78-86` (Г5)
- утверждение: `ps -eo pid,ppid,args | grep '[u]nica'` докажет «один демон `--daemon` и один MCP-процесс этой же версии, дочерний хосту».
- доказательство: команда ловит любой процесс, в аргументах которого есть `unica`. Живой пример на этом хосте: кроме демона (pid 8128, `--daemon`) и MCP-процесса (pid 521345, ppid 521303 — хост), в вывод попадает сторонний `tsx`-процесс pid 638823, в командной строке которого есть `unica.yaml`. Сейчас демон и MCP оба 0.17.0, т.е. вывод соответствует и ложными строками. Родительский PID хоста в критерии не назван.
- что править: фильтровать по исполняемому пути/аргументу (`runtimes/unica/.../bin/linux-x64/unica` с `--daemon` и без) или проверять `/proc/<pid>/exe`; назвать PID хоста и считать только строки с путём кэша `$DSH_HOME/unica/runtimes`.

### 5. Проверка `TC1C_MCP_DESCRIPTIONS=full` требует второго запуска MCP-сервера; путь переключения не назван

- проекция: окружение
- приоритет: P2
- место: `docs/plans/unica-018-dsh-030.md:72-75` (Г5)
- утверждение: в одном смоуке testpilot `tools/list` по умолчанию отдаёт краткие описания и `TC1C_MCP_DESCRIPTIONS=full` — полные.
- доказательство: testpilot v1.10 README (стр. 369): «Для смены режима перезапустите MCP-сервер». Контурная доставка не передаёт `TC1C_MCP_DESCRIPTIONS` в явном env (`src/delivery/config.ts:669-676`); DSH собирает env дочернего процесса как `scrubbedParentEnv() + config.env` (`deepseek-harness/packages/mcp/mcp-client/src/transport.ts:21`), поэтому переменная дойдёт только из окружения самого хоста DSH на момент старта или при отдельном запуске `~/.local/bin/1c-testpilot`. Один и тот же живой MCP-процесс не переключит режим.
- что править: назвать в протоколе два запуска (по умолчанию и с `TC1C_MCP_DESCRIPTIONS=full`) с рестартом MCP-сервера, либо отдельную ручную stdio-проверку `1c-testpilot` с этой переменной; зафиксировать, что переменная не входит в доставку контура.

### 6. PDF-отчёты testpilot 1.10 требуют extra `[pdf]`, которого нет в установщике контура

- проекция: окружение
- приоритет: P3
- место: `docs/plans/unica-018-dsh-030.md:56-60` (Г4); `scripts/install_testpilot.sh:11`
- утверждение: скилл должен назвать PDF-отчёты новинкой 1.10.0; контур ставит testpilot 1.10.0 и может считать их доступными.
- доказательство: testpilot v1.10 README (стр. 504-506): PDF — отдельный отчёт, установка `pip install "1c-testpilot[pdf]"`. Установщик контура ставит `1c-testpilot[allure] @ git+…@v1.10.0` (после Г1), `[pdf]` там нет. В текущем venv 1.9.2 extras только `test`/`allure`.
- что править: либо добавить `[pdf]` в пин/установщик (решение объёма), либо в скилле явно написать, что PDF-отчёт требует `1c-testpilot[pdf]` и в контуре по умолчанию не установлен; обещание PDF не делать безусловным.

### 7. В критериях нет `pnpm build`, а живой хост грузит `lib/`, не `src/`

- проекция: окружение
- приоритет: P2
- место: `docs/plans/unica-018-dsh-030.md:36-42` (Г2), `:92-95` (Г6); `package.json` (`main: lib/index.js`), `.gitignore:8`, `tsconfig.json` (`outDir: lib`)
- утверждение: «Контур собран и проверен на DSH 0.3.0-rc.2»; доказательства — `pnpm install`, `pnpm typecheck`, `pnpm test` и смоук.
- доказательство: `lib/` в `.gitignore`, `pnpm test`/`typecheck` его не пересобирают; профиль `web` держит `dsh-1c-contour` симлинком на репозиторий и исполняет `lib/index.js`. `README.md:21` требует `pnpm install && pnpm build`, `docs/dsh-install.md:38` — тоже. Если в юните появится правка `src/` (например, проброс testpilot env из находки 2), после рестарта хоста смоук проверит старый `lib/` и зелёный результат будет ложным.
- что править: включить `pnpm build` в Г2/Г6 (или в предусловие смоука) и зафиксировать, что живой хост работает с пересобранным `lib/`.

### 8. «В логе хоста нет ошибки импорта» — путь лога не назван

- проекция: окружение
- приоритет: P3
- место: `docs/plans/unica-018-dsh-030.md:87-90` (Г5)
- утверждение: доказательство отсутствия ошибки импорта Unica — лог хоста.
- доказательство: фиксированного лога DSH в `~/.dsh` нет; у текущего процесса хоста (pid 521303, запущен из `apps/cli/src/bin.ts web`) stdout/stderr направлены в `/run/user/1000/dsh-web.log` (симлинки `/proc/521303/fd/1`, `fd/2`). Путь одноразовый: после рестарта оператором лог может уйти в другое место; в критерии не указано, что именно читать.
- что править: назвать в протоколе путь лога конкретного рестарта (или перенаправить stdout/stderr хоста в известный файл) и команду поиска ошибки импорта.

## Проверено по окружению (подтверждает утверждения спеки)

- Живой хост: DSH `0.3.0-rc.2`, процесс запущен из `/home/prog7/home/dev/contrib/forks/deepseek-harness` (`apps/cli/src/bin.ts web`), GUI `127.0.0.1:3080`, профиль `web`.
- Профиль `web`: `@ingvarconsulting/unica` 0.17.0 (marketplace-коммит `71e1d418…`), вложенная зависимость `@deepseek-ai/dsh-mcp-client` 0.2.2-rc.5; других профилей с Unica нет. Host-кэш `$DSH_HOME/unica/runtimes/unica/` содержит один каталог `0.17.0--6c050a17…`; `~/.local/share/unica` отсутствует.
- Версии npm для Г2 существуют: `@deepseek-ai/cordis@4.2.0`, `@deepseek-ai/dsh-{agent,session,tools,working-directory}@0.3.0-rc.2`.
- Unica `v0.18.0` — стабильный релиз 2026-12-14; marketplace-манифест `pluginVersion: 0.18.0`, `bsl-analyzer: 0.4.8`, `v8-runner: 0.19.14`; пакет плагина по-прежнему зависит от `@deepseek-ai/dsh-mcp-client 0.2.2-rc.5`, `dsh/tools.mjs` импортирует `resolveReconnectPolicy`.
- Каталог Unica 0.18 по исходнику `v0.18.0`: 9 нативных (`view`, `apply`, `resolve`, `search`, `check`, `diff`, `run`, `docs`, `dependencies.install`) и 12 compatibility (плюс `task.get/result/cancel`); прямой `2026-07-28` без Tasks — 12, с Tasks — 9; `readOnlyHint` — аннотация MCP-каталога (`only_non_mutating_tools_declare_read_only_hint`). Подтверждено.
- `RETAINED_VERSIONS = 2` подтверждён по исходнику Unica v0.18.0 (`crates/unica-artifact-delivery/src/cache.rs`); уборка идёт после успешной установки, по артефакту.
- Testpilot `v1.10.0` — стабильный релиз 2026-12-14, asset `Testpilot.epf` присутствует; `TC1C_MCP_DESCRIPTIONS` — default `short`, `full` — полные описания; строки `app/testpilot.py` 52/240/823/907 с «The Element selects its own target» совпадают с v1.10.0 (в файле шесть таких мест: 52, 240, 823, 838, 867, 907).
- Пилот `erp-demo` (`/home/prog7/home/dev/work/erp-demo`): платформа 8.3.27.1859 установлена, `HTMLDocumentField` в формах есть, профиль testpilot `main` есть, `git status` исходный (только `.agents/upgrade/lock`); `.dsh/1c/testpilot/profiles.yaml` не содержит `code_epf`.
- `gh` авторизован под `ntin60775` со scope `repo`; открытой ишью в `IngvarConsulting/unica` про `resolveReconnectPolicy`/`dsh-mcp-client` не найдено (поиск по ишью — 0); комментарий внутренней ишью #32 с описанием снятого экспорта на месте. Upgrade guide DSH `v0.3.0-rc.2` для `resolveReconnectPolicy` есть (`docs/upgrade-guide/v0.3.0-rc.2/mcp-client-reconnect-policy-export-removed/guide.md`) и даёт явный объект политики по умолчанию (`enabled: true, initialDelayMs: 500, maxDelayMs: 30_000, maxAttempts: 10`).

## Не проверено

- Живая установка Unica 0.18.0 и testpilot 1.10.0, реальный смоук Г5, HTML-действия через MCP, режим `TC1C_MCP_DESCRIPTIONS=full`, PDF-отчёт — требуют рестарта хоста/установки, в этой сессии не выполнялись.
