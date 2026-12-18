# T5 — Долг моста Unica и ишью поставщику

Срез: Г7 и Г8 спеки «Обновление контура 1C-DSH до DSH 0.3.0-rc.2».
Живой смоук от этого тикета не зависит; внешнее действие оператора —
утверждение и публикация ишью — названо в критерии, а не в блокерах T4.

Блокеры: T2 (общий `docs/UNICA.md`; T2 его правит первым).

## Демо-путь

В `docs/UNICA.md` записан долг плагин-моста Unica (старый пин
`dsh-mcp-client`, импорт снятого `resolveReconnectPolicy`, своя копия,
исправление у поставщика) без литерала текущей версии Unica; в
`IngvarConsulting/unica` создана ишью с точным предложением, ссылка на
неё есть в `docs/UNICA.md` и issue #32.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К5.1 | Г7 | tickets/unica-018-dsh-030/05-evidence/bridge-debt.txt | probe tickets/unica-018-dsh-030/05-evidence/bridge-debt.txt | В `docs/UNICA.md` без литерала текущей версии Unica названо: текущая версия пинит `@deepseek-ai/dsh-mcp-client 0.2.2-rc.5`, импортирует снятый в DSH 0.3.0 `resolveReconnectPolicy`, работает на своей копии пакета, исправление у поставщика, локального патча нет; `python3 tests/test_unica_versions.py` exit 0; на базе текста нет |
| К5.2 | Г8 | tickets/unica-018-dsh-030/05-evidence/supplier-issue.txt | probe tickets/unica-018-dsh-030/05-evidence/supplier-issue.txt | Ишью создана в `IngvarConsulting/unica` с точным предложенным изменением (убрать импорт, константа из upgrade guide, пакет до `0.3.0-rc.2`, проверка `createMcpToolDefinition`); текст утверждён и опубликован оператором; ссылка есть в `docs/UNICA.md` и issue #32; PR к коду Unica не входит; на базе ишью и ссылок нет |

## Носители

`docs/UNICA.md`, issue #32, ишью `IngvarConsulting/unica`.

## Не входит

Пины и каталог Unica (T2), PR к коду Unica, повторный смоук и профиль.

## Панель и результат

Панель (18.12.2026): reviewer-spec → «вернуть» (обязательные правки:
в `supplier-issue.txt` проверка базы без команд; в `bridge-debt.txt`
остался ISSUE_URL вместо финальной ссылки), reviewer-kb → «принять с
находками» (та же устаревшая проба), reviewer-code — пропуск (кода в
срезе нет), reviewer-tests — пропуск (новых тестов нет; K5.1 проверяет
существующий `tests/test_unica_versions.py`).

Правки после панели: в `supplier-issue.txt` проверка базы переснята с
командами; `bridge-debt.txt` и `docs/UNICA.md` пересняты с финальной
ссылкой; в тексте долга уточнено, что гайд — публичная копия в форке
DSH; у опубликованной ишью убран хвостовой разделитель. Повторный прогон
панели не делался.

Оператор утвердил текст и поручил публикацию агенту: ишью
https://github.com/IngvarConsulting/unica/issues/3742, комментарий-ссылка
в issue #32 — https://github.com/ntin60775/1C-DSH/issues/32#issuecomment-7839617045.
Ссылка на ишью есть в `docs/UNICA.md` (раздел «Долг плагин-моста Unica»).
Локального патча и PR к коду Unica нет.

sync: origin настроен; ветка влита в `main` 18.12 (merge `7e3f5fb`).

Статус: влит 18.12.
