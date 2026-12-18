# К4.3 — живой смоук testpilot 1.10.0

Среда: `erp-demo`, MCP `1c-testpilot` профиля `web`
(2026-12-18: pid 1057502, ребёнок хоста 1052526, `1c-testpilot 1.10.0`).
`Testpilot.epf` — `/home/prog7/.local/share/testpilot/Testpilot.epf` (110128 байт,
sha256 `39e2d4e34de3fca0916e66bc048b44c93025ebdb5c13bb1fb78f400ec15a4b6d`).

## Состояние helper после сборки контура и рестарта 18.12

После пересборки контура (`lib/delivery/config.js` mtime `2026-12-17 18:55`,
есть `TC1C_FORM_DETAILS: 'true'` и проброс `TC1C_CODE_EPF`) и рестарта хоста
2026-12-18 10:00 MCP-процесс `1c-testpilot` (pid 1057502) получил окружение:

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

Проверено по `/proc/1057502/environ`. Ожидание по helper: `TC1C_FORM_DETAILS=true`
и `TC1C_CODE_EPF` в окружении MCP — выполнено.

## Конфликт файловой базы со стендом `1c-db`

Попытка `launch_client` при поднятом стенде `1c-db` (замок держит процесс 1054667,
операция `start_client`) получила отказ гарда:

```text
launch_client (tc_session) не поднимает второй клиент: база занята
stand-замком (гард файловой базы, stand-lock).
Держатель: .../erp-demo — операция start_client, с 2026-12-18T08:04:39.413790+00:00,
процесс 1054667
```

Поэтому на время testpilot-смоука стенд `1c-db` временно остановлен
`start_1c_db.sh /home/prog7/home/dev/work/erp-demo --stop` (клиент, WM, аренда
дисплея, прокси остановлены), после остановки testpilot-клиента стенд снова
поднят `start_1c_db.sh /home/prog7/home/dev/work/erp-demo` (exit 0; прокси 1071283,
Xvfb :90 pid 1071453, клиент `1cv8c` 1071597). В конце стенд `1c-db` поднят и
отвечает.

## MCP-подключение и прикрепление `Testpilot.epf`

`tc_session {action: "launch_client", profile: "main", wait: 240}`:

```text
ok: true
pid: 1070148
port: 39751
exe: /opt/1cv8/x86_64/8.3.27.1859/1cv8
version: 8.3.27.1859
desktop: isolated
application_ready: true
screen_resolution[2]: 1920,1080
connected: "подключено, сессия e147d646-5482-4c03-a164-19a498136c4e, платформа 8.3.27.1859"
execution_ready: true
connection_id: c1cd24b8953e043a2
profile: main
```

`execution_ready: true` — helper подключён. Командная строка клиента
(pid 1070148/1070151/1070233):

```text
.../1cv8 ENTERPRISE /F.../build/ib /TESTCLIENT -TPort39751 /DisableStartupMessages
  /NАгентРазраб /P... /Execute /home/prog7/.local/share/testpilot/Testpilot.epf /Out /dev/stdout
```

`/Execute /home/prog7/.local/share/testpilot/Testpilot.epf` в cmdline присутствует
(в distrobox-обёртках и самом процессе 1cv8).

## Скриншот

Скриншот выполнен 2026-12-17 через `mcp__1c-testpilot__tc_app`
(`action: "get_screenshot"`, connection_id `c184dc0c69a3948bc`):

```text
ok: true
width: 1918
height: 1008
original_width: 1918
original_height: 1008
scale: 100
source: xcomposite
capture_complete: true
title: "Демо-база / 1С:ERP Управление предприятием 2"
Image sha256:13128ef4b18df334ec7b59543321792b38cfa52089f160a43247fed01e5c8122
```

Первая попытка с `filename: /tmp/t4_testpilot_screenshot.png` 17.12 отказала
`invalid_artifact_filename` (`Use a valid PNG path inside the configured artifact
directory`), повтор без `filename` прошёл. В прогоне 18.12 скриншот не
повторялся.

## Чтение формы и HTML-поле (прогон 18.12)

Открытие списка документов:

```text
tc_window {action: "execute_command", command: "e1cib/list/Документ.ЭлектронноеПисьмоИсходящее"}
→ window: title "Исходящие электронные письма",
  form_name "Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаСписка"
```

Список пуст; нажата кнопка формы `ФормаСоздать` (ref `ea469a986db7c-6`),
открылось окно `Исходящее письмо (создание)` без записи.

Проверка существующих документов в базе (2026-12-18, до остановки `1c-db`):

```json
mcp__1c-db__execute_query {"query": "ВЫБРАТЬ КОЛИЧЕСТВО(*) КАК Кол ИЗ Документ.ЭлектронноеПисьмоИсходящее"}
→ success: true, Кол: 0
```

`mcp__1c-db__get_metadata {filter: "Документ.ЭлектронноеПисьмоИсходящее"}`:
в документе 39 реквизитов (в том числе `Текст`, `ТекстHTML`), отдельного
реквизита `ТекстВходящегоПисьма` нет — это поле формы. В базе **0 документов**
`ЭлектронноеПисьмоИсходящее`, поэтому выбрать существующий документ и открыть
его форму невозможно; другой формой/документом поле не подменялось, документы
не создавались и не менялись.

`tc_find {action: "find_object", cls: "ManagedForm"}`:
ref `ea469a986db7c-77`, `form_name: "Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента"`.

Чтение формы:

```json
tc_form {"action": "get_context", "ref": "ea469a986db7c-77",
         "result_mode": "full", "read_profile": "structure", "include_commands": false}
```

Результат: `ok: true`, `form_name` совпадает с названной формой,
`elements[66]` из `total_elements: 227`, `complete: true`, `errors: []`.

HTML-поле найдено:

```text
tc_find {action: "find_object", type: "HTMLDocumentField", require_unique: true}
→ ref ea469a986db7c-12e, name ТекстВходящегоПисьма,
  class EditField, type HTMLDocumentField, title "Входящее сообщение"
```

`tc_field get_element_actions` по этому полю показывает 14 HTML-действий
`tc_doc`: `click_html_element`, `click_html_hyperlink`, `click_html_point`,
`download_html_file`, `focus_html_element`, `get_html`, `get_html_context`,
`get_html_diagnostics`, `get_html_screenshot`, `select_html_file`,
`send_html_keys`, `set_html_value`, `wait_html_element`, `write_content_to_file`
(ранее без helper набор был ограничен `click_html_hyperlink,get_html,write_content_to_file`).

Состояние поля:

```text
tc_field {action: "is_visible", ref: "ea469a986db7c-12e", effective: true}
→ ok: true, visible: false, own_visible: false,
  reason: hidden_parent, blocker: {name: ГруппаВходящее, ref: ea469a986db7c-f9}
```

Попытки чтения HTML:

```text
tc_doc {action: "get_html_context", ref: "ea469a986db7c-12e", presentation: "text", limit: 100}
→ ok: false, code: html_field_unavailable,
  error: "The HTML field is hidden or its visibility is unknown.", visible: false

tc_doc {action: "get_html", ref: "ea469a986db7c-12e", limit: 100}
→ ok: false, target: ea469a986db7c-12e, code: unsupported_element_type,
  error: "The test client does not support this action for this element type.", status_code: 10

tc_doc {action: "list_html_pages", root_ref: "ea469a986db7c-77", limit: 20}
→ pages[1]: ea469a986db7c-12e, ТекстВходящегоПисьма, HTMLDocumentField,
  code html_field_unavailable, error "The HTML field is hidden or its visibility is unknown.",
  visible false, available false; total_fields: 1
```

**Факт:** helper `Testpilot.epf` подключён и HTML-инструменты доступны
(`execution_ready: true`, `/Execute Testpilot.epf` в cmdline, 14 HTML-действий,
`get_html_context` отвечает `html_field_unavailable`); само поле
`ТекстВходящегоПисьма` в форме `Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента`
скрыто (`hidden_parent`, группа `ГруппаВходящее`) в новой пустой исходящей форме,
поэтому чтение HTML-содержимого не выполняется: `html_field_unavailable`
(у `get_html` — `unsupported_element_type`, status 10). Это ограничение
видимости поля в пустом документе, а не отсутствие helper; для чтения HTML нужен
документ/состояние формы, где группа «Входящее» видима.
Проверено дополнительно: в базе нет ни одного документа
`Документ.ЭлектронноеПисьмоИсходящее` (`execute_query`: `Кол = 0`, список
testpilot пуст), поэтому существующего документа с заполненным
`ТекстВходящегоПисьма` нет; HTML-пункт остаётся непроверенным по данным базы.

## Проверка второго HTML-поля `ТекстПисьма` на форме исходящего (18.12)

Проверена именно форма `Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента`
(нецелевая попытка с входящим заменена этими фактами). Клиент testpilot:
`launch_client profile=main` → pid `1097695`, port `41427`,
`execution_ready: true`, connection `c9979b08e0f2d48b6`.

1. Открыт новый исходящий документ: `tc_window execute_command
   e1cib/list/Документ.ЭлектронноеПисьмоИсходящее` → список; кнопка
   `ФормаСоздать` (ref `e171819cec9d0-6`, title «Создать») нажата →
   окно «Исходящее письмо (создание)» (ref `e171819cec9d0-76`), форма
   `Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента`.
2. В форме найдены:
   - **`ТекстПисьма`** — ref `e171819cec9d0-fd`, `EditField`, live-тип
     **`TextDocumentField`**, title «Текст письма»; находится на странице
     `СтраницаОбычныйТекст` (ref `e171819cec9d0-fb`) в `СтраницыТекстПисьма`
     (ref `e171819cec9d0-f8`); `get_current_page` → текущая страница
     `СтраницаОбычныйТекст`;
   - **`ТекстВходящегоПисьма`** — ref `e171819cec9d0-12e`, `EditField`,
     тип **`HTMLDocumentField`**, title «Входящее сообщение»; `is_visible
     effective=true` → `visible: false`, `own_visible: false`,
     `reason: hidden_parent`, blocker `ГруппаВходящее`
     (`e171819cec9d0-f9`).
   В `Ext/Form.xml` формы: `HTMLDocumentField name="ТекстПисьма" id="25"` на
   `СтраницаОбычныйТекст` (строки 850–932), `HTMLDocumentField
   name="ТекстВходящегоПисьма" id="203"` (строка 1133) и
   `FormattedDocumentField name="ТекстПисьмаФорматированныйДокумент" id="200"`
   на `СтраницаФорматированныйДокумент` (строка 962).
3. **`ТекстПисьма` в новом черновике видно, но это не HTML-поле:**
   `tc_field is_visible effective=true` → `visible: true`, `own_visible: true`;
   при этом live-тип `TextDocumentField`. HTML-инструменты по нему:
   - `tc_doc get_html_context` (`presentation: text`, `limit: 100`) →
     `ok: false`, `code: unsupported_element_type`,
     `error: Use a managed form HTML-document field.`;
   - `tc_doc get_html` → `ok: false`, `code: unsupported_element_type`,
     `kind: TextDocumentField`, `error: HTML reading requires a
     formatted-document or HTML-document field.`;
   - `tc_doc list_html_pages` → 1 поле: `ТекстВходящегоПисьма`
     (`HTMLDocumentField`), `visible: false`, `available: false`,
     `code: html_field_unavailable` («The HTML field is hidden or its
     visibility is unknown.»). `ТекстПисьма` в список HTML-полей не попадает.
4. **Штатный переключатель формата проверен:** кнопка `ФорматHTML`
   (ref `e171819cec9d0-91`, title «HTML») — `is_visible: true`,
   `is_enabled: true`; нажата (`tc_field click`), окно стало
   «Исходящее письмо (создание) *». После переключения:
   - `get_current_page` → `СтраницаФорматированныйДокумент`
     (`e171819cec9d0-fc`);
   - `ТекстПисьмаФорматированныйДокумент` (`e171819cec9d0-104`,
     `FormattedDocumentField`) — `is_visible effective=true` →
     `visible: true`;
   - `ТекстПисьма` — `is_visible effective=true` → `visible: false`,
     `own_visible: true`, `reason: inactive_page`, blocker
     `СтраницаОбычныйТекст`, тип остался `TextDocumentField`;
   - для форматированного документа `get_html_context` →
     `unsupported_element_type` («Use a managed form HTML-document field.»),
     `get_html` → `html_static_visibility_unknown` («This markup uses
     stylesheets. Read live text with get_html_context.»).
5. Причина по модулю формы (`Ext/Form/Module.bsl`):
   `ОпределитьСпособРедактированияПисьма` для нового черновика в формате
   «Обычный текст» ставит `Элементы.ТекстПисьма.Вид =
   ВидПоляФормы.ПолеТекстовогоДокумента` (строка ~2015) и текущую страницу
   `СтраницаОбычныйТекст`; для формата HTML — текущую страницу
   `СтраницаФорматированныйДокумент` и `Объект.ТипТекста = HTML` (строка ~1977),
   работая с `ТекстПисьмаФорматированныйДокумент`. Вид `ПолеHTMLДокумента`
   элементу `ТекстПисьма` присваивается только в ветке не-черновика
   (`Если Объект.СтатусПисьма <> Перечисления.СтатусыИсходящегоЭлектронногоПисьма.Черновик`
   и `Объект.ТипТекста = HTML`, строки ~1311–1319). В базе 0 документов
   `Документ.ЭлектронноеПисьмоИсходящее` (`execute_query`: `Кол = 0`, проверено
   до и после), поэтому открыть существующее не-черновиковое HTML-письмо нельзя.
6. Документ не записывался: при закрытии изменённой формы на вопрос
   «Данные были изменены. Сохранить изменения?» отвечено «Нет»; клиент
   остановлен `stop_client` (`pid: 1097695`, `shutdown: graceful`); после
   подъёма стенда `execute_query` снова дал `Кол = 0` для исходящих.

**Итог по `ТекстПисьма`:** поле видно в новом черновике, но live-тип —
`TextDocumentField`; `get_html_context`/`get_html` отвечают
`unsupported_element_type`, `list_html_pages` показывает только скрытое
`ТекстВходящегоПисьма` (`html_field_unavailable`). В HTML-режиме видно
`ТекстПисьмаФорматированныйДокумент` (`FormattedDocumentField`), но live
HTML-контекст helper по нему не поддерживает (`unsupported_element_type` /
`html_static_visibility_unknown`). HTML-содержимое не прочитано; для живого
HTMLDocumentField `ТекстПисьма` нужно не-черновиковое исходящее письмо с
`ТипТекста = HTML` (в базе таких нет).

## Живое чтение HTML через временный исходящий документ (18.12, разрешение оператора)

Оператор разрешил временный документ (вариант 1) и оставил право оставить его;
для возврата пилота в исходное состояние (К4.5) документ после проверки удалён.

1. Создан один документ через MCP `1c-db` (`execute_code`, `Док.Записать()`):
   - `Тема = "Т4 смоук HTML"`;
   - `Комментарий = "Т4 смоук HTML: временный документ для проверки HTML-поля
     ТекстПисьма"`;
   - `Текст = "Т4 смоук HTML"`;
   - `ТекстHTML = "<html><body><p>Т4 смоук HTML</p></body></html>"`;
   - `ТипТекста = Перечисления.ТипыТекстовЭлектронныхПисем.HTML`;
   - `СтатусПисьма = Перечисления.СтатусыИсходящегоЭлектронногоПисьма.Отправлено`;
   - `Кодировка = "utf-8"`, `Дата = ТекущаяДатаСеанса()`.
   Результат записи: `OK`; презентация «Т4 смоук HTML от 18.12.2026 (Исходящее
   письмо)», **UUID `af1dde6a-fac4-11f1-8d5b-d85ed3523c22`**, `Номер
   00-00000001`, `Дата 18.12.2026 12:23:28`, `СтатусПисьма = Отправлено`,
   `ТипТекста = HTML`. Навигационная ссылка:
   `e1cib/data/Документ.ЭлектронноеПисьмоИсходящее?ref=8d5bd85ed3523c2211f1fac4af1dde6a`.
   Проверка `execute_code`: фактический `ТекстHTML` совпадает с ожидаемым
   (`СтрДлина = 46`, `СовпадаетСОжидаемым = ДА`, `ЕстьУгловыеСкобки = ДА`,
   первый символ — `<`, код 60).
2. `1c-db` остановлен; testpilot `launch_client profile=main` → pid `1112156`,
   port `42403`, `execution_ready: true`, connection `c443c72b63224475a`.
   Открытие по ссылке существующего документа:
   `tc_window execute_command e1cib/data/Документ.ЭлектронноеПисьмоИсходящее?ref=8d5bd85ed3523c2211f1fac4af1dde6a`
   → `ok: true`, окно «Т4 смоук HTML (Исходящее)», форма
   `Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента`.
3. В форме:
   - **`ТекстПисьма`** — ref `efee3436b1a31-88`, `EditField`, live-тип
     **`HTMLDocumentField`**, title «Текст письма»; `tc_field is_visible
     effective=true` → `visible: true`, `own_visible: true`; `get_current_page`
     → `СтраницаОбычныйТекст`;
   - `ТекстВходящегоПисьма` — ref `efee3436b1a31-b9`, `HTMLDocumentField`,
     скрыт (`visible: false`, `own_visible: false`, `reason: hidden_parent`,
     blocker `ГруппаВходящее`).
4. HTML-инструменты на видимом `ТекстПисьма`:
   - `tc_doc get_html_context` (`presentation: text`, `limit: 100`) →
     `ok: true`, `document_id: a13f49d6-10ce-4e6d-86df-310a54d847b5`,
     `items[1]`: `text: "Т4 смоук HTML\n"`, `match_index: 0`,
     `truncated: false`;
   - `tc_doc list_html_pages` (`limit: 10`) → `total_fields: 2`:
     `ТекстПисьма` — `HTMLDocumentField`, `document_id:
     a13f49d6-10ce-4e6d-86df-310a54d847b5`, `url: ""`, `ready_state:
     complete`, `empty_body: false`, `available: true`; `ТекстВходящегоПисьма`
     — `code: html_field_unavailable`, `visible: false`, `available: false`;
   - `tc_doc get_html` (`limit: 100`) → `ok: true`, `offset: 0`,
     `total_chars: 59`, `next_cursor: null`,
     `html: <html><head></head><body><p>Т4 смоук HTML</p></body></html>`.
   HTML-мост на видимом HTML-поле работает: содержимое прочитано
   (`Т4 смоук HTML`). HTML-пункт К4.3 закрыт.
5. Клиент testpilot остановлен: `stop_client connection_id
   c443c72b63224475a` → `ok: true`, `stopped_pid: 1112156`,
   `shutdown: graceful`. Стенд `1c-db` поднят обратно: прокси `1116505`,
   `Xvfb :92 pid 1117037`, клиент `1cv8c 1117216`.
6. Удаление временного документа через MCP `1c-db` `execute_code`:
   `Ссылка = ...; Док = Ссылка.ПолучитьОбъект(); Док.Удалить()` → успех
   (`DELETED`); контрольные запросы: `Кол = 0` по теме «Т4 смоук HTML» и
   общий `Кол = 0` по `Документ.ЭлектронноеПисьмоИсходящее`. Документ
   `af1dde6a-fac4-11f1-8d5b-d85ed3523c22` удалён, пилот возвращён в исходное
   состояние (`git status` `erp-demo` не изменился).

## `tools/list`: краткие и полные описания

Отдельный stdio-запуск `/home/prog7/.local/bin/1c-testpilot` (handshake
`initialize 2025-11-25` → `initialized` → `tools/list`, stdin держится открытым
до ответа; env `TC1C_TRANSPORT=stdio`, `TC1C_PROFILES_FILE=.../profiles.yaml`,
флаги `false`, `TC1C_FORM_DETAILS=true`, `TC1C_CODE_EPF=.../Testpilot.epf`).

По умолчанию (без `TC1C_MCP_DESCRIPTIONS`):
- 11 инструментов: `tc_session`, `tc_app`, `tc_window`, `tc_field`, `tc_doc`,
  `tc_table`, `tc_form`, `tc_calendar`, `tc_keyboard`, `tc_scenario`, `tc_find`;
- длины `description`: `tc_session` 2948, `tc_app` 3453, `tc_doc` 7195,
  `tc_form` 6004.

С `TC1C_MCP_DESCRIPTIONS=full`:
- те же 11 инструментов;
- длины `description`: `tc_session` 5591, `tc_doc` 14089, `tc_form` 13944
  (полные описания длиннее кратких).

Ожидание: по умолчанию краткие, при `TC1C_MCP_DESCRIPTIONS=full` полные.
Факт: совпадает.

## Сценарный запрос чтения формы/скриншота

Сценарий смоука (постановка оркестратора сессии пилота): «подключиться к
тест-клиенту профиля `main`; сделать скриншот; открыть форму
`Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента`, прочитать её;
проверить HTML-поле `ТекстПисьма`». Ответ агента на запросы и вызванные
инструменты:
- запрос «прочитай форму» → `mcp__1c-testpilot__tc_form`
  (`action: "get_context"`) с `result_mode: full` (форма
  `Документ.ЭлектронноеПисьмоИсходящее.Форма.ФормаДокумента`, 66 элементов);
- запрос «сделай скриншот» → `mcp__1c-testpilot__tc_app`
  (`action: "get_screenshot"`, окно 1918×1008, `complete: true`);
- запрос «прочитай HTML-поле» → `mcp__1c-testpilot__tc_doc`
  (`get_html_context`, `presentation: text`,
  `document_id: a13f49d6-10ce-4e6d-86df-310a54d847b5`, `items[1].text:
  "Т4 смоук HTML\n"`, `get_html` — 59 символов, `list_html_pages` —
  `available: true`);
- дополнительно `mcp__1c-testpilot__tc_session`
  (`launch_client`/`stop_client`/`list_profiles`),
  `mcp__1c-testpilot__tc_window` (`execute_command`),
  `mcp__1c-testpilot__tc_find` (`find_object`/`find_objects`),
  `mcp__1c-testpilot__tc_field` (`click`/`is_visible`/`get_element_actions`),
  `mcp__1c-testpilot__tc_doc` (`get_html_context`/`get_html`/`list_html_pages`).

## Завершение клиента

`tc_session {action: "stop_client", connection_id: "c1cd24b8953e043a2"}`:
`ok: true`, `stopped_pid: 1070148`, `shutdown: graceful`.
Форма нового документа не сохранялась; данные пилота не менялись.
Процессов `1cv8 ... /TESTCLIENT` и клиентского процесса testpilot нет.

Итог К4.3: MCP-подключение, helper (`TC1C_FORM_DETAILS=true`,
`TC1C_CODE_EPF`, `/Execute Testpilot.epf`, `execution_ready: true`), скриншот,
чтение формы, краткие/полные описания — выполнены. HTML-поле найдено в структуре
формы, HTML-действия helper доступны, но в новой пустой исходящей форме поле
скрыто (`html_field_unavailable`), а существующих документов
`ЭлектронноеПисьмоИсходящее` в базе 0 (`Кол = 0`), поэтому содержимое HTML не
прочитано в новом черновике. На временном не-черновиковом документе
`Т4 смоук HTML` (`СтатусПисьма = Отправлено`, `ТипТекста = HTML`) поле
`ТекстПисьма` стало `HTMLDocumentField`, `is_visible = true`;
`get_html_context` вернул текст «Т4 смоук HTML», `get_html` —
`<html><head></head><body><p>Т4 смоук HTML</p></body></html>`,
`list_html_pages` — `available: true`. HTML-пункт К4.3 закрыт; временный документ
`af1dde6a-fac4-11f1-8d5b-d85ed3523c22` после проверки удалён (`Кол = 0`),
пилот возвращён в исходное состояние.
