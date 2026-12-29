---
name: 1c-unica-artifacts
description: "Артефакты рантайма Unica в бандле профиля DSH: манифест ↔ кэш. Диагноз bundled_tool_missing / provider_unavailable у bsl-analyzer и bsl_diagnostics/bsl_index: нужная версия не лежит в кэше после обновления бандла, bootstrap её сам не докачивает. Лечение: unica.dependencies.install {components: [...]}; повтор/bootstrap — только когда кэша нет вовсе. При рассинхроне с unica.yaml — переустановить бандл. Применяй при provider_unavailable, bundled_tool_missing, «bsl-analyzer is not bundled in this workspace», stale bsl_diagnostics, .partial, кодах doctor mcp.unica-plugin-missing, mcp.unica-version, mcp.unica-artifact-missing, mcp.unica-artifact-not-ready."
whenToUse: "bsl_diagnostics/bsl_index не оживает или провайдер отвечает provider_unavailable / bundled_tool_missing; в логах «bsl-analyzer is not bundled in this workspace»; в кэше рантаймов остался .partial; doctor называет коды mcp.unica-plugin-missing, mcp.unica-version, mcp.unica-skills, mcp.unica-runtimes-missing, mcp.unica-artifact-missing, mcp.unica-artifact-not-ready."
---

# Артефакты рантайма Unica: бандл, кэш, provider_unavailable

Unica ставится upstream DSH-плагином `@ingvarconsulting/unica` в профиль;
бинарники живут только в бандле. На пустой машине bootstrap качает рантаймы
при первом старте. После обновления бандла нужную версию движка bootstrap
может не скачать: сервер поднимается и отвечает на ping без артефакта, а
провал всплывает на вызове провайдера (`bundled_tool_missing`, снаружи —
`provider_unavailable`). Тогда ставь компонент через
`unica.dependencies.install`, а не повтором того же вызова.

## Раскладка

| Что | Где |
|---|---|
| Бандл плагина | `$DSH_HOME/profiles/<профиль>/node_modules/@ingvarconsulting/unica` (`DSH_HOME` по умолчанию `~/.dsh`) |
| Манифест поставки | `runtime-manifest.json` в корне бандла, schema 2 |
| Bootstrap — точка входа MCP | `bootstrap/bin/<платформа>/unica-bootstrap` в бандле |
| Кэш артефактов | `$DSH_HOME/unica/runtimes/<артефакт>/<версия>--<sha256>/<платформа>/` |
| Состояние провайдеров | `$DSH_HOME/unica/provider-state` |
| Скиллы Юники | `skills/` бандла |

Манифест schema 2 несёт `pluginVersion`, `release.tag`, `artifacts` →
имя → `version` и `targets.<платформа>` → `asset.sha256` + `files[].path`.
Артефактов три: `unica`, `bsl-analyzer`, `v8-runner`; `rlm-tools-bsl` в
манифесте нет — не искать. Ожидаемые версии — `unica.yaml` контура
(единственный носитель версий); `/1c-doctor` сверяет его с манифестом
бандла.

Платформы — `linux-x64`, `darwin-arm64`, `win-x64`; `linux-arm64` в
манифесте нет.

Каталог MCP — 12 инструментов в legacy-режиме (согласование `2025-11-25`):
9 базовых, включая `dependencies.install`, и 3 `task.*`. Клиент
`2026-07-28` без Tasks получает те же 12 с квитанцией долгого вызова,
с Tasks — 9 без `task.*`. `fetch`/`fetch.accept`/`fetch.drop` — операции
`unica.run`, не инструменты каталога. `readOnlyHint` — аннотация
MCP-каталога Unica, в определения инструментов DSH не пробрасывается.

Суффикс каталога артефакта — ровно `asset.sha256` из манифеста. Маркер
готовности — `.ready.json` внутри каталога платформы
(`<артефакт>/<версия>--<sha256>/<платформа>/.ready.json`): его поля
`version`/`target`/`assetSha256` обязаны совпасть с манифестом. Оборванная
закачка оставляет `$DSH_HOME/unica/runtimes/.partial`.

## Почему провал тихий

- Резолв строгий по версии из манифеста: артефакт другой версии значит
  «артефакта нет». Провайдер сам не докачивает, не откатывается и из чужих
  кэшей не берёт.
- Handshake, `tools/list` и ping зелёные, пока артефакта нет: ошибка
  всплывает только на первом вызове провайдера.
- Версии артефактов меняются вместе с плагином: после установки или
  обновления бандла рассинхрон ожидаем, и до первой диагностики его не
  видно.
- Пустая выдача диагностики не доказывает чистоту: когда анализ не
  выполнялся, сервер называет это в статусе (`code-diagnostics`), а ноль
  находок при `unproven` — не «чисто».

## Симптомы

- `bsl_diagnostics`/`bsl_index` вечно `stale`, файлов под ними не
  появляется.
- Вызов провайдера отвечает `provider_unavailable`, «BSL analysis did not
  complete, so the module is unproven».
- В логах демона: «bsl-analyzer is not bundled in this workspace».
- Не дефект: `symbol`-поиск отвечает `dependencyPending`/`buildingIndex` —
  индекс строится (первый прогон на большой конфигурации — десятки минут);
  повторяй тот же запрос, артефакт тут ни при чём.

## Диагноз

1. `python3 "$DSH_1C_ROOT/scripts/unica_ping.py" --profile=<профиль>` — жив
   ли сервер и все 12 глаголов. Код 2 или таймаут на первом прогоне —
   bootstrap качает рантаймы, повтори позже; код 1 с «бандл не найден» —
   установка, а не артефакты.
2. `/1c-doctor`: `mcp.unica-plugin-missing` — бандла нет в профиле;
   `mcp.unica-version` — `unica.yaml` разошёлся с манифестом;
   `mcp.unica-skills` — скиллы бандла не дошли до сессии;
   `mcp.unica-runtimes-missing` — каталог кэша `runtimes` не создан вовсе;
   `mcp.unica-artifact-missing` — в кэше нет каталога нужного артефакта
   `<версия>--<sha256>/<платформа>` (лежит только прежняя версия или пусто);
   `mcp.unica-artifact-not-ready` — каталог версии есть, но нет файла из
   `files[]` или `.ready.json` отсутствует либо не совпадает с манифестом.
3. Что требует манифест: `artifacts.<имя>.version` и
   `targets.<платформа>.asset.sha256` в
   `$DSH_HOME/profiles/<профиль>/node_modules/@ingvarconsulting/unica/runtime-manifest.json`.
4. Что лежит в кэше: `ls "$DSH_HOME/unica/runtimes/<имя>/"`. Каталога
   `<версия>--<sha256>` нет — диагноз подтверждён.
5. `.partial` в `$DSH_HOME/unica/runtimes/.partial` — след начавшейся и
   оборванной закачки; типичная причина — недоступность github releases
   (повторные попытки падают так же).

## Лечение

- При `bundled_tool_missing` или `provider_unavailable` после обновления
  бандла (и при `mcp.unica-artifact-missing` / `mcp.unica-artifact-not-ready`)
  первый ход — `unica.dependencies.install {components: [...]}` с именами
  недостающих артефактов из ошибки Unica или отчёта doctor (например,
  `{"components": ["bsl-analyzer"]}`). Затем проверь `/1c-doctor` и повтори
  исходный вызов (`unica.check`/`unica.search`). Повтор исходного вызова без
  установки не ставит бинарь: в Unica 0.18 bootstrap его не докачивает, сама
  ошибка `bundled_tool_missing` прямо указывает `unica.dependencies.install`.
- Повтор первого вызова и ожидание bootstrap оставляй только для случая,
  когда каталога кэша `runtimes` нет вовсе (`mcp.unica-runtimes-missing`,
  свежая машина): первый вызов начинает стартовую закачку, на медленной сети
  не гаси DSH и повтори `unica_ping.py` позже с большим `--timeout=`. Если
  после этого нужный каталог версии так и не появился — ставь через
  `unica.dependencies.install`.
- Нет сети до github releases — закачка не пройдёт; `.partial` появится
  снова. Дождаться сети и повторить, а не чинить кэш руками.
- Рассинхрон с `unica.yaml` (`mcp.unica-version`) — переустановить бандл
  через каталог плагинов:
  в DSH открыть экспериментальный каталог «Custom plugin indexes» →
  marketplace Ingvar → пин на тег из `unica.yaml`, затем рестарт DSH и
  `/1c-doctor`. Отдельного установщика рантайма и `--prune` контур не
  несёт: установка и обновление идут только через каталог плагинов.
- Каталоги прежних версий в кэше инертны: резолв строгий по манифесту, и
  сносить их руками не требуется.

## Грабли

- Пустой ответ провайдера ≠ «чисто»: `provider_unavailable` значит
  «анализ не выполнялся». Не переписывай код по находкам, которых не было.
- `.partial` сам по себе не мешает (пересоздаётся при каждой неуспешной
  закачке), но это маркер того, что закачка на машине не работает.
- Артефакты — не отказ сервера: если ping не отвечает, диагноз начинается
  с бандла и профиля (`mcp.unica-plugin-missing`), а не с кэша.
