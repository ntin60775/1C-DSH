# Т1 — Ограничения поверхности Unica в скилле, документации и шаблоне

Срез: Г1–Г4 спеки «Ограничения поверхности Unica: одно ограничение — один рецепт разового обхода».

Блокеры: нет.

## Зачем

Агент ищет причину `not_found` вслепую. Он не находит точного ограничения. Контур не даёт рецепта разового обхода через эскалацию. Тикет закрывает этот пробел текстами и якорным тестом.

## Что делается

- В `skills/1c-contour/SKILL.md` дополняем правило эскалации. Правило записано в инварианте 1 и в таблице «Эскалации и обходы». Правило требует файловых инструментов: эскалация открывает только `write`/`edit`/`apply_patch`. Bash-запись в исходники получает отказ; эскалация её не открывает.
- В `skills/1c-contour/SKILL.md` добавляем раздел «Ограничения поверхности Unica». Раздел указывает на правило эскалации и даёт пять рецептов. Каждый рецепт ведёт к файловому инструменту через эскалацию. Раздел содержит фразу-маркер и условие снятия.
- Рецепт 1 правит `CommandModule.bsl` для команды объекта метаданных. Рецепт 2 правит `Ext/Form.xml` и создаёт `ProgressBarField` (`ПолеИндикатора`). Рецепт 3 правит `Group` команды на `NavigationPanelOrdinary`. Рецепт 4 создаёт `Ext/CommandInterface.xml` с `SubsystemsVisibility`. Рецепт 5 удаляет `CommonCommand` файловым патчем `Delete File` и строкой в `Configuration.xml`.
- В `docs/UNICA.md` добавляем подраздел «Ограничения поверхности Unica, ждущие фикса» в разделе «Известные границы». Подраздел содержит список ограничений, полные ссылки на локальные ишью и ссылки на `#3763`, `#3764`, `#3765`. Рецептов и корня «эскалац» в подразделе нет.
- В `templates/agents-section.md` в разделе «Поверхность Unica» добавляем короткую отсылку к разделу скилла `1c-contour`. Списка и рецептов там нет.
- Создаём `tests/test_unica_surface_limits.py`. Тест содержит трассировку `spec:` в docstring. Тест проверяет тексты и состояние ишью, очереди и индекса. Тест не делает сетевых вызовов.
- Правим канон проходами по `docs/TEXT-STYLE.md` против первоисточников. Оператор принимает формулировки канона. Запись приёмки идёт в `tickets/unica-surface-limits/01-evidence/operator-acceptance.md`.

## Демо-путь

Агент получает отказ `not_found / logical module owner descriptor is absent` при записи модуля команды. Он открывает скилл `1c-contour` и раздел «Ограничения поверхности Unica». Он видит точное ограничение и рецепт. Рецепт требует файловой правки через `.dsh/1c/unica-gate-escalations.txt`. Запуск `python3 tests/test_unica_surface_limits.py` подтверждает тексты и инварианты.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К1.1 | Г1, Г3 | tickets/unica-surface-limits/01-evidence/surface-limits-texts.log | probe tickets/unica-surface-limits/01-evidence/surface-limits-texts.log | `python3 tests/test_unica_surface_limits.py` завершается с кодом 0. Тест находит в разделе «Ограничения поверхности Unica» скилла `1c-contour` текст `not_found / logical module owner descriptor is absent`, `CommandModule.bsl`, `ProgressBarField`, `ПолеИндикатора`, `FormNavigationPanelGoTo`, `NavigationPanelOrdinary`, `SubsystemsVisibility`, `CommonCommand`, `Group`, `Ext/Form.xml`, `Ext/CommandInterface.xml`, `Configuration.xml`, `Delete File`, `.dsh/1c/unica-gate-escalations.txt`, правило снять строку после правки, ссылку на правило эскалации в каждом из пяти рецептов, фразу-маркер «Фикс — у поставщика Unica; контур срок не обещает», условие снятия после закрытия ишью и выпущенной версии. Правило эскалации того же скилла называет файловые инструменты `write`/`edit`/`apply_patch`, блокировку bash и `sed -i`. В `docs/UNICA.md` тест берёт срез подраздела «Ограничения поверхности Unica, ждущие фикса». Срез содержит пять полных ссылок `../issues/07-unica-commandmodule-bsl.md`, `../issues/08-unica-command-group.md`, `../issues/09-unica-subsystem-visibility.md`, `../issues/10-unica-progressbar-field.md`, `../issues/11-unica-commoncommand.md` и ссылки `#3763`, `#3764`, `#3765`. Срез содержит фразу-маркер. Срез не содержит `unica-gate-escalations.txt`, корня «эскалац» и путей `CommandModule.bsl`, `Ext/Form.xml`, `Ext/CommandInterface.xml`, `Configuration.xml`. Тест берёт срез раздела «Поверхность Unica» шаблона `templates/agents-section.md`. Срез ссылается на раздел `1c-contour`. Срез не содержит маркеров `CommandModule.bsl`, `Ext/Form.xml`, `Ext/CommandInterface.xml`, `Configuration.xml`, `CommandModule`, `ProgressBarField`, `SubsystemsVisibility`, `CommonCommand`. В docstring теста есть трассировка `spec: docs/plans/unica-surface-limits.md#...`. Исходник теста не содержит сетевых вызовов: `urllib`, `requests`, `http.client`, `socket`. На базовом коммите теста нет, проверка падает. |
| К1.2 | Г2, Г3 | tickets/unica-surface-limits/01-evidence/issues-index.log | probe tickets/unica-surface-limits/01-evidence/issues-index.log | `python3 tests/test_unica_surface_limits.py` завершается с кодом 0. Тест проверяет шапки ишью 07–11: `Статус: open`, проекции `#3763` для 07–09, `#3764` для 10 и `#3765` для 11. Тест проверяет строку очереди `issues/README.md` с «Ждёт Unica», с номерами 07–11 и проекциями `#3763`, `#3764`, `#3765`. Строки о черновике нет. Тест проверяет спеку в индексе `docs/plans/README.md` по полю `unit:`: в «Открытых» при `unit: open`, в «Завершённых» при `unit: done`. На базовом коммите теста нет, проверка падает. На базе grep по этим файлам зелёный. Мутационная проба временно убирает статус `open`, проекцию из шапки или строку очереди. Тест после пробы падает. Файлы после пробы возвращены; `git status` чист. В логе `issues-index.log` есть вывод `gh issue view 3763/3764/3765 --repo IngvarConsulting/unica`: все ишью `OPEN`. |
| К1.3 | Г3, Г4 | tickets/unica-surface-limits/01-evidence/checks.log | probe tickets/unica-surface-limits/01-evidence/checks.log | Охранная проверка Г4 (инвариант спеки). Команды завершаются с кодом 0: `python3 tests/test_unica_surface_limits.py`, `python3 tests/test_unica_versions.py`, `python3 scripts/lint_skill_frontmatter.py`, `python3 scripts/lint_skill_frontmatter.py .agents/skills`, `python3 .agents/skills/kb-search/gitmark.py lint --strict`, `pnpm test`, `pnpm typecheck`, `python3 tests/test_no_designer.py`, `python3 tests/test_ops_truth.py`, `python3 tests/test_unica_worktree_skill.py`, `python3 tests/test_unica_artifacts_skill.py`. Греп `.forbidden-names.txt` по поставляемому слою чист. `git diff --name-only main...HEAD` содержит только пути Г4: `skills/1c-contour/SKILL.md`, `docs/UNICA.md`, `templates/agents-section.md`, `issues/README.md`, `docs/plans/README.md`, `docs/plans/unica-surface-limits.md`, `tickets/unica-surface-limits/`, `tests/test_unica_surface_limits.py`. Для общих индексов `git diff --unified=0 main...HEAD -- issues/README.md docs/plans/README.md` показывает только строки своего юнита или пуст. Мутационная проба добавляет изменение в `src/` и строку в `docs/plans/README.md`. Проверка находит неразрешённый путь и чужую строку. Пробу откатить; дерево чисто. |
| К1.4 | Г3 | tickets/unica-surface-limits/01-evidence/operator-acceptance.md | probe tickets/unica-surface-limits/01-evidence/operator-acceptance.md | Внешний шаг. Файл содержит раздел «Приёмка формулировок оператором». В разделе есть дата, цитата ответа оператора и список принятых текстов: раздел скилла, подраздел docs, отсылка в шаблоне. В файле записаны проходы по `docs/TEXT-STYLE.md` против первоисточников до приёмки. |

Разбор расхождений: не было — прогоны критериев К1.1–К1.3 совпали с ожидаемым результатом; замечания панели ревью исправлены в той же ветке. К1.4 — внешний шаг приёмки оператором, запись в `operator-acceptance.md` после панели.

## Носители

`skills/1c-contour/SKILL.md`, `docs/UNICA.md`, `templates/agents-section.md`, `tests/test_unica_surface_limits.py` (новый), evidence-логи `tickets/unica-surface-limits/01-evidence/`.

## Не входит

- Правка кода и скиллов Unica.
- Правка гейтов, раннера и контракта операций.
- Новые ишью в Unica, поставка контура в проекты парка, живой повтор сценария на Unica.

## Панель

Панель: reviewer-spec → minimax-high, high; reviewer-tests → minimax-high, high; reviewer-code → minimax-high, high; reviewer-kb → minimax-high, high. Паков нет, ролей паков нет.

Агрегат прогона 1:
- P2 — раздел ограничений пересказывает правило эскалации (reviewer-spec, reviewer-kb): раздел заменён ссылкой на правило, канал назван в инварианте 1.
- P2 — нет файла приёмки оператора для К1.4 (reviewer-spec): создан `01-evidence/operator-acceptance.md`.
- P2 — нет лога красноты на базовом коммите (reviewer-tests): в `surface-limits-texts.log` и `issues-index.log` добавлены прогон на `2fdf7cd` и зелёный grep на базе.
- P2 — проверка трассировки `spec:` тавтологична (reviewer-tests, reviewer-code): тест разбирает docstring и сверяет якоря со спекой.
- P2 — маркеры `bash`/`sed -i` зелёные уже на базе (reviewer-code): проверка канала эскалации ограничена абзацем правила, на базе красная.
- P2 — нет строки «разбор расхождений» (reviewer-tests): добавлена строка в тикет.
- P3 — `docs/UNICA.md` не обновлён `updated` (reviewer-kb): дата обновлена.
- P3 — строка 91 символ при лимите 80 (reviewer-kb): переносы расставлены.

Все замечания исправлены в этой ветке. Повторного прогона панели нет.

## Отчёт прохода

Сделано: раздел «Ограничения поверхности Unica» в скилле `1c-contour`, дополнение правила эскалации каналом, подраздел в `docs/UNICA.md`, отсылка в шаблоне, якорный тест `tests/test_unica_surface_limits.py`, логи в `01-evidence/`.

Проверки: `python3 tests/test_unica_surface_limits.py` exit 0; `python3 tests/test_unica_versions.py` exit 0; оба линта фронтматтера exit 0; KB-линт `lint --strict` чисто; `pnpm test` exit 0 (624 теста); `pnpm typecheck` exit 0; весь python-набор exit 0; охранники `test_no_designer`, `test_ops_truth`, `test_unica_worktree_skill`, `test_unica_artifacts_skill` exit 0; греп `.forbidden-names.txt` по поставляемому слою чист; `git diff --name-only main...HEAD` — только пути Г4. Паков нет (`.agents/packs` отсутствует). Проверки prod тикетом не названы.

К1.4: приёмка формулировок оператором записана в `01-evidence/operator-acceptance.md`.

Открытых зацепок нет.

sync: origin настроен; ветка влита в main 21.12; push выполнен.

Статус: влит 21.12.
