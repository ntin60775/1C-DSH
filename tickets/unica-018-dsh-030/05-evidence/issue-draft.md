# Черновик ишью в IngvarConsulting/unica

Статус: утверждён оператором и опубликован агентом по его поручению 18.12.2026: https://github.com/IngvarConsulting/unica/issues/3742

## Заголовок

DSH 0.3.0: плагин импортирует снятый resolveReconnectPolicy и закрепляет dsh-mcp-client 0.2.2-rc.5

## Тело

Ниже — точный текст тела для публикации (от `## Проблема` до `## Ссылки`).

---

## Проблема

DSH-плагин Unica собирается с `@deepseek-ai/dsh-mcp-client` `0.2.2-rc.5`: зависимость закреплена в `plugins/unica/package.json`, а `plugins/unica/dsh/tools.mjs` импортирует из корня пакета `resolveReconnectPolicy` (строка 3) и вызывает его в `apply` (строка 91). На `0.18.0` и `main` пакет и импорт те же.

В DSH `0.3.0-rc.2` корневой экспорт `resolveReconnectPolicy` у `@deepseek-ai/dsh-mcp-client` снят: функция осталась внутренней, типы `ReconnectConfig` и `ResolvedReconnectPolicy` экспортируются как раньше. Плагин на DSH `0.3.0-rc.2` пока загружается только потому, что его собственная зависимость приносит `0.2.2-rc.5` в дерево пакетов плагина: импорт разрешается в эту копию, а не в хостовую `0.3.0-rc.2`. При резолве в хостовый пакет импорт падает, а в хосте и плагине одновременно живут две версии `dsh-mcp-client`.

## Предлагаемое изменение

1. Убрать `resolveReconnectPolicy` из value-импорта `@deepseek-ai/dsh-mcp-client` в `plugins/unica/dsh/tools.mjs` (строка 3); в импорте остаётся только `createMcpToolDefinition`.
2. Заменить вызов `resolveReconnectPolicy(undefined, 'Unica')` (строка 91) локальной константой с дефолтами, которые давал вызов с `undefined`: `{ enabled: true, initialDelayMs: 500, maxDelayMs: 30_000, maxAttempts: 10 }`. Поля `policy.*` ниже не менять: `maxAttempts`, `initialDelayMs`, `maxDelayMs` используются в цикле переподключения.
3. Поднять `@deepseek-ai/dsh-mcp-client` в `plugins/unica/package.json` с `0.2.2-rc.5` до `0.3.0-rc.2` (соответственно обновить зависимость при сборке релиза).
4. Проверить `createMcpToolDefinition`: в `0.3.0-rc.2` он по-прежнему экспортируется из корня, форма `McpToolDefinitionOptions` та же (`name`, `rawName`, `description`, `inputSchema`, `outputSchema?`, `taskRequired?`, `call`). В `dsh/tools.mjs` вызов уже передаёт эти поля, менять его не требуется.

## Что проверить

- плагин загружается на DSH `0.3.0-rc.2` без ошибки отсутствующего экспорта;
- в разрешении импорта нет отдельной копии `0.2.2-rc.5`: используется `0.3.0-rc.2` (хост или та же версия в дереве плагина);
- после замены политика реконнекта совпадает с прежней: включена, 500 мс, 30 с, 10 попыток;
- `unica` по-прежнему регистрирует инструменты (`mcp__unica__*`) и отвечает на `tools/list` MCP-сервера;
- MCP-клиент пакета `0.3.0-rc.2` не снял и не переименовал `createMcpToolDefinition` (сейчас он экспортирован из корня).

## Обходные пути

Сейчас на DSH `0.3.0-rc.2` плагин работает на собственной копии `@deepseek-ai/dsh-mcp-client` `0.2.2-rc.5`. Это не снимает расхождение версий и держит вторую копию пакета; подмена пакета в профиле не предлагается.

## Ссылки

- DSH 0.3.0-rc.2, release: https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.3.0-rc.2
- DSH 0.3.0-rc.2, upgrade guide «resolveReconnectPolicy is removed from the root» (публичная копия): https://github.com/ntin60775/deepseek-harness/blob/master/docs/upgrade-guide/v0.3.0-rc.2/mcp-client-reconnect-policy-export-removed/guide.md
- `@deepseek-ai/dsh-mcp-client` 0.3.0-rc.2, корневые экспорты: https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/mcp/mcp-client/src/index.ts

---

## Примечания для оператора

- В upstream DSH (deepseek-ai/deepseek-harness) upgrade guide для этой миграции нет (проверено 2026-12-18: запрос содержимого каталога `docs/upgrade-guide/v0.3.0-rc.2` и файла guide возвращает 404). Гайд лежит в публичном форке DSH; ссылка в теле ведёт туда. Если форк-ссылку не хотим показывать поставщику, её можно убрать, оставив текст миграции в «Предлагаемом изменении» и ссылку на release/исходники.
- Правок перед публикацией не требуется: в теле нет URL проекта, локальных путей и имён баз; пути `plugins/unica/...` — пути репозитория Unica.

## Комментарий-ссылка в issue #32 (после публикации ишью)

Заголовок комментария не нужен; предлагаемый текст:

```
## Ишью поставщику Unica

Заведено ишью на адаптацию плагин-моста к DSH 0.3.0-rc.2: <URL ишью>

Предложенное изменение: убрать value-импорт `resolveReconnectPolicy`, заменить
вызов явным объектом политики по умолчанию из upgrade guide DSH 0.3.0, поднять
`@deepseek-ai/dsh-mcp-client` до `0.3.0-rc.2` и проверить
`createMcpToolDefinition`. Локального патча и PR к коду Unica нет; ссылка
добавлена в `docs/UNICA.md`, раздел «Долг плагин-моста Unica».
```
