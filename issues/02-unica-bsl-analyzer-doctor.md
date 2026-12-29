# Unica 0.18: bsl-analyzer не докачивается сам, doctor не сверяет артефакты с манифестом

- Статус: closed
- Метки: bug
- Источник: сессия
- Проекция: https://github.com/ntin60775/1C-DSH/issues/36

## Что не так

После обновления бандла Unica до 0.18.0 на машине с прежним кэшем вызов
`unica.check` по общему модулю вернул `provider_unavailable`:

```
bundled_tool_missing: bsl-analyzer is not available for linux-x64: its file
is not on this machine; install bsl-analyzer with unica.dependencies.install
```

Манифест бандла требует `bsl-analyzer` 0.4.8 (sha256
`8a917cd4be31dc28f74e9caf436f76b9b42de5969d20c825adb74838010d4c16`), в кэше
`$DSH_HOME/unica/runtimes/bsl-analyzer/` лежал только каталог
`0.4.7--bb11dc47d4722de36f00f0634817ad310847789703b76cef6c92afc425be09bd` от
0.17.0. Bootstrap при первом вызове новый артефакт не скачал:
`.partial/bsl-analyzer` и `.attempts/bsl-analyzer` остались пустыми со старой
датой. Вызов `unica.dependencies.install {components: ["bsl-analyzer"]}`
поставил 0.4.8; `.ready.json` и sha256 файла совпали с манифестом.

`scripts/doctor.py` проверяет только существование каталога `unica/runtimes`
и показывает ok, хотя готового артефакта из манифеста нет; код
`mcp.unica-runtimes-missing` выдаётся только при отсутствии всего кэша.
Дрейф после обновления плагина проходит зелёным и всплывает лишь на
`unica.check`/`unica.search`.

Скилл `1c-unica-artifacts` и `docs/UNICA.md` говорят, что bootstrap
докачивает ядро и движки при первом старте, а первым ходом предлагают
повторить вызов. Для `bsl-analyzer` в 0.18 этого не достаточно: сам Unica
на ошибке подсказывает `unica.dependencies.install`.

## Что сделать

1. `scripts/doctor.py`: сверять для трёх артефактов манифеста (`unica`,
   `bsl-analyzer`, `v8-runner`) наличие каталога
   `<artefact>/<version>--<assetSha256>/<target>/`, файлов из `files[]` и
   `.ready.json` (`version`/`target`/`assetSha256`); отсутствие или
   несовпадение — отдельный FAIL/WARN-код вместо ok по каталогу кэша. Тест в
   `tests/test_doctor.py`: манифест + пустой кэш и кэш со старой версией.
2. Скилл `1c-unica-artifacts` и `docs/UNICA.md`: при
   `bundled_tool_missing`/`provider_unavailable` после обновления бандла
   штатно ставить недостающий компонент через
   `unica.dependencies.install {components: [...]}`; повтор вызова/bootstrap
   оставить только для случая, когда каталога артефакта нет вовсе.
3. Если это дефект bootstrap — отдельно проверить, почему при несовпадении
   версии в кэше новый артефакт не скачивается; контурный фикс — пункты 1–2.

## Закрытие

Выполнено прямой правкой через ship без панели ревью (команда оператора).

1. `scripts/doctor.py`: при существующем каталоге `runtimes` вызывается
   проверка `check_unica_runtime_artifacts` для `unica`, `bsl-analyzer`,
   `v8-runner`. Сверяются каталог `<версия>--<asset.sha256>/<платформа>/`
   по `runtime-manifest.json`, все файлы `files[]` и поля `.ready.json`
   (`version`, `target`, `assetSha256`) внутри каталога платформы. Пустой
   кэш или каталог только прежней версии дают FAIL
   `mcp.unica-artifact-missing`; неполные файлы или неверный `.ready.json` —
   FAIL `mcp.unica-artifact-not-ready`. Оба кода дают `dependencies.install`
   и скилл `1c-unica-artifacts` в подсказке. Отсутствие всего каталога кэша
   остаётся WARN `mcp.unica-runtimes-missing`. Проверка на живой машине с
   кэшем Unica 0.18.0 зелёная.
2. Скилл `1c-unica-artifacts` и `docs/UNICA.md` ведут при `bundled_tool_missing`
   и `provider_unavailable` после обновления бандла на
   `unica.dependencies.install {components: [...]}`; повтор/bootstrap
   оставлен только для случая, когда каталога кэша нет вовсе. Заодно
   исправлен путь маркера: `.ready.json` лежит внутри каталога платформы,
   а не рядом с ним.
3. Пункт 3 (причина поведения bootstrap): по коду `dsh/tools.mjs` плагина
   Unica закачка cold bootstrap идёт синхронно до MCP-handshake на старте
   процесса. На уже поднятом сервере вызов инструмента эту закачку не
   перезапускает: провайдер сразу отвечает `bundled_tool_missing` и сам
   предписывает `unica.dependencies.install`. Внутренний переход внутри
   нативного бинаря без исходников не проверялся — контурной части это не
   блокирует: имя компонента `"bsl-analyzer"` подтверждено схемой параметра
   `components` инструмента `unica.dependencies.install`.

Доказательства (коммит `7f88b9c`, запушен в `origin/main`): красный прогон
новых проверок на прежнем коде (9 в `test_doctor.py` и 10 в
`test_unica_artifacts_skill.py`), зелёный прогон после правки, `pnpm test`
(626 зелёных), `pnpm typecheck`, линтер контурных скиллов и KB strict.
В Python-наборе 40 из 41 файла зелёные; `test_process_skills.py` падает по
прежнему рассинхрону фронтматтера УТР-скилла в поставке OntoShip — вынесено
в ишью 30. Проекция GitHub #36 закрыта.
