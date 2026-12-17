---
node_type: reference
title: Канал правил обмена КД 2/3 (MCP 1c-kd)
service: _platform
status: active
updated: 2026-12-17
links:
  relates_to: [dsh-install.md, dsh-gates.md]
  implemented_by: [../scripts/install_kd_rules.sh, ../scripts/start_kd_rules.sh, ../scripts/kd_register_project.py, ../src/gates/kd-session-start.ts]
---

# KD-RULES — правила обмена КД 2/3 в контуре (MCP `1c-kd`)

Канал работает с правилами «Конвертации данных» 2 (ПравилаОбмена 2.01, правила
регистрации) и «Конвертации данных» 3 (EnterpriseData, модуль менеджера обмена)
через вендоренную копию [kd-rules-mcp](https://github.com/egordoronchenko/kd-rules-mcp)
(MIT, © egordoronchenko). Сервер детерминированный: разбирает XML-выгрузки
конфигураций, предлагает кандидатов сопоставления, пишет правила и проверяет их;
решения о соответствии — за агентом, каноны работы — скиллы `kd2-rules-build`,
`kd2-exchange-pitfalls`, `kd3-rules`, канон канала — скилл `1c-kd-rules`.

## Архитектура

```
DSH-сессия (проект 1С)                       машина
└─ MCP-запись «1c-kd» доставки контура (url из contour.json → 1c_kd.url)
   └─ http://127.0.0.1:8060/mcp  ← станция ~/.local/share/1c-dsh/kd-rules-mcp
      ├─ код из vendor/kd-rules-mcp (install_kd_rules.sh, uv sync, .venv)
      ├─ projects.yaml (+ projects.local.yaml — машинные пути, не в git)
      ├─ workspace/  ← сервер пишет сюда и в rules_dir проектов (writable)
      └─ cache/      ← кэш структур конфигураций (ключ включает хеш загрузчика)
```

Станция одна на машину; проект несёт входы контура и стиль-пак, скиллы и
MCP-записи доставляет доставка контура, код сервера не вендорится. Сервис
stateless к сессиям: рестарт сессии соединение пересоздаёт, состояние
станции (открытые проекты правил — снимки в `workspace`) не теряет.

## Разводка и конфигурация

- MCP-запись `1c-kd` собирает доставка (`src/delivery/config.ts`): URL из
  `.dsh/1c/contour.json → 1c_kd.url` (умолчание `http://127.0.0.1:8060/mcp`).
- Сервер настраивается только env `KD2_*` (`KD2_HOST/KD2_PORT/KD2_PROJECTS_FILE/
  KD2_WORKSPACE/KD2_CACHE_DIR/KD2_REFERENCE_DIR/KD2_TOKEN/KD2_LOG_LEVEL`):
  первые шесть задаёт `start_kd_rules.sh`, `KD2_TOKEN`/`KD2_LOG_LEVEL` —
  по потребности; в конфиге проекта настраивается лишь URL.
- `projects.yaml` станции — описания проектов; первый старт создаёт пустой
  каркас (`projects: {}`). Проект подключает `kd_register_project.py` из
  корня 1С-проекта: авто-детект выгрузок (`src/*/Configuration.xml`,
  расширения `src/cfe/*/`), запись в projects[.local].yaml, проверка
  загрузчиком станции. Правки выгрузок существующего подключения сервер
  подхватывает на лету (projects.yaml перечитывается на вызов); НОВЫЙ
  проект требует рестарта — список папок (projects.local.yaml) читается
  один раз на старте. `projects.local.yaml` (машинные абсолютные пути)
  в git не попадает.

## Эксплуатация

```bash
scripts/install_kd_rules.sh     # код станции + uv sync (пин сверяется с pyproject)
scripts/start_kd_rules.sh       # старт; --status/--stop/--print-config; лог станции
python3 scripts/doctor.py .     # секция mcp: станция/живость (мягкая зависимость)
```

Подъём автоматический: гейт `kd_session_start`
(`src/gates/kd-session-start.ts`, событие `agent/created`) в проекте с
разведённым `1c-kd` пробует URL и будит спящую станцию фоном
(`start_kd_rules.sh --url`); готовности не ждёт, станции нет на машине —
молча, ошибки сессию не роняют. Повтор подъёма — не чаще раза в 30 с на
ключ станции. Граница: http-подключение MCP происходит на старте
сессии — в будящей сессии инструменты могут появиться только после
перезапуска; станция гейтом не гасится (`--stop` руками по окончании работы
с правилами). Обновление станции: `install_kd_rules.sh` (пересинхронизирует
код, состояние не трогает) + `start_kd_rules.sh --stop` и старт. Кэш
структур пересобирается сам, если код загрузчика сменился (ключ кэша
включает его хеш).

## Хранение правил в проекте

Каталог `kd2-rules/` в корне — канонное место файлов правил КД 2: XML правил
обмена, регистрации и корреспондента, zip-комплекты для загрузки через БСП,
обёртки обработчиков. Git-tracked по инварианту контура «каталожные
AGENTS.md вместо .gitkeep» — история правил живёт рядом с кодом. Заводится
компонентом `kd2-rules` навыка 1c-project-layout (`scaffold structure
--components kd2-rules`); при бутстрапе его предлагает шаг 3 скилла
1c-project-bootstrap. `kd_register_project.py` подхватывает существующий
каталог в `rules_dir` станции автоматически — инструменты `rules_save`/
`handlers_export` пишут правила прямо в git проекта.

Загрузка в базу: `rules_pack` отдаёт ZIP и поле `load_with` — чем его грузить; рядом с ZIP
пишется `<имя>.manifest.json` (версия сервера, хеши архива и файлов, проект и структуры сборки),
в ответе — поле `manifest` (внутрь ZIP манифест не кладётся). На
БСП 3.1.12+ (БП 3.0.207, ЗУП 3.1.38) формы загрузки правил файл не принимают: ZIP из
трёх файлов грузит расширение `kd2-rules-file-load.cfe` из
[релиза апстрима](https://github.com/egordoronchenko/kd-rules-mcp/releases/latest/download/kd2-rules-file-load.cfe)
(в репо только исходники, `extensions/`), пара правил конвертации —
`live_rules_install` или код `ЗагрузитьПравила`.

## Синк апстрима

Правки вендор-кода запрещены (минимальный diff) — вся интеграция снаружи: env,
скрипты, разводка, скиллы. Новый релиз апстрима — по `vendor/kd-rules-mcp/UPSTREAM.md`
(замена копии, forbidden-names, тесты, пин `KD_PIN` в install-скрипте, журнал).

## Границы

- Пакет MCP comol (vibecoding1c) не поставляется: код обработчиков пишется через
  unica, синтаксис — каналами BSL контура.
- `kd_check`/`bsp_check` (загрузка правил в базу КД/БСП) — опциональные проверки
  Windows с платформой; без них сервер полноценен.
- Апстрим-скилл `kd-install` не переносится (чужой канон установки через Docker/клон) —
  установка контура: `install_kd_rules.sh` + `start_kd_rules.sh`.
- Ссылки на файлы `download_link`/`upload_link` берут адрес из `KD2_PUBLIC_URL`;
  станция петлевая, переменная не задаётся — ссылка годна процессу на той же машине.
