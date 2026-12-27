# Ишью — локальный трекер

Ишью — отдельный запрос на улучшение или дефект вне среза юнита. Источник истины — этот каталог: markdown под git. Платформенные ишью (GitHub, GitLab, Bitbucket) — опциональная проекция при наличии remote, не второй источник; ветки «если remote иначе» нет.

## Файл

Один ишью — один файл `issues/NN-<slug>.md`: `NN` — номер в трекере, `<slug>` — короткое имя через дефис. Новый ишью берёт следующий свободный номер; платформенный номер на имя файла не влияет — он живёт в шапке. Шапка после заголовка:

- `Статус:` — `open` или `closed`;
- `Метки:` — через запятую; нет меток — `—`;
- `Источник:` — отчёт, тикет, сессия или `GitHub #N`;
- `Проекция:` — URL платформенного ишью; нет проекции — `—`.

Тело — что не так и что сделать; ссылка на доказательство вместо пересказа.

## Индекс

Одна строка на файл: `- [NN — заголовок](NN-slug.md) — open; метки: bug`. Новый ишью добавляет строку; закрытие меняет статус в файле и в строке.

## Ишью

- [01 — Ворктри 1С: скрипт инициализации не переносит все локальные входы](01-worktree-ignored-inputs.md) — closed; метки: bug
- [02 — Unica 0.18: bsl-analyzer не докачивается сам, doctor не сверяет артефакты с манифестом](02-unica-bsl-analyzer-doctor.md) — open; метки: bug
- [03 — Ворктри 1С: прогон pytest требует venv тестпилота, команда не воспроизводится между агентами](03-worktree-test-python.md) — closed; метки: bug
- [04 — Поставка расширения: навыки вели на unica.run push, push падает на Form.xml](04-push-vs-ibcmd-extension.md) — open; метки: bug
- [05 — Ворктри 1С: init_worktree оставляет профиль testpilot для неперенесённой базы](05-worktree-init-secondary-base-profile.md) — closed; метки: bug
- [06 — После мержа тикета основная тестовая ИБ остаётся со старой версией расширения](06-post-merge-main-infobase.md) — open; метки: enhancement
- [07 — Unica не создаёт CommandModule.bsl команд объекта метаданных](07-unica-commandmodule-bsl.md) — open; метки: bug
- [08 — Unica command.set не задаёт Group: команды раздела получают неверную группу](08-unica-command-group.md) — open; метки: bug
- [09 — Unica не умеет включать видимость подсистемы расширения в командном интерфейсе](09-unica-subsystem-visibility.md) — open; метки: bug
- [10 — Unica item.add не создаёт ProgressBarField (ПолеИндикатора)](10-unica-progressbar-field.md) — open; метки: bug
- [11 — Unica: у CommonCommand нельзя задать Group/синоним и удалить команду](11-unica-commoncommand.md) — open; метки: bug
- [12 — unica-source-gate блокирует чтение src через sed как запись](12-source-gate-blocks-sed-read.md) — closed; метки: bug
- [13 — Гейт visible-launch блокирует pgrep по тексту команды](13-visible-launch-gate-false-positive.md) — closed; метки: bug
- [14 — Ворктри до подъёма своего стенда смотрит 1c_db.url в основную ИБ](14-worktree-db-url-main.md) — closed; метки: bug
- [15 — Сессия стартует с погашенным 1c-db: MCP-инструменты не смонтированы до ручного подъёма](15-1c-db-proxy-not-started.md) — open; метки: enhancement
- [16 — 1С: post-merge bsl-анализ и review-worktree для Unica Designer](16-post-merge-analyzer-designer-review.md) — open; метки: enhancement
- [17 — Список модулей testpilot продублирован в doctor, init_worktree и run_e2e](17-testpilot-module-list-duplication.md) — closed; метки: enhancement
- [18 — Идентификатор поставки контура: коммит вместо статичной версии и памятка по тегам](18-contour-identity-commit.md) — closed; метки: enhancement

- [19 — Unica не задаёт HorizontalStretch группе формы и AutoMaxWidth поля без пересоздания](19-unica-form-group-stretch.md) — open; метки: bug
- [20 — Общий реестр ограничений Unica и эскалаций: классы из контура, различия из проекта](20-unica-escalation-registry.md) — open; метки: enhancement
- [21 — Кулинарная книга 1С: примеры кода для таблиц формы и testpilot](21-cookbook-form-table-examples.md) — open; метки: documentation, enhancement
- [22 — Токенизированный канал 1c-db в e2e: ложный комментарий о raw-режиме, маскировка имён ошибок NER и жизненный цикл прокси](22-e2e-token-channel-and-proxy-lifecycle.md) — open; метки: bug, e2e, 1c-db, анонимизация, оркестрация

## Очередь

Наши открытые задачи по волнам; порядок волн — по эффекту на разработку 1С.

- **Волна 1 — ворктри и основная ИБ.** 06 — юнит: контурная часть, обёртка обновления основной ИБ и канон.
- **Волна 2 — диагностика и маршруты.** 02 — прямая правка; 04 — расследование и прямая правка; 22 — прямая правка (комментарий канала и проверка PID в `launch_proxy` уже сделаны, открытые варианты — в теле ишью).
- **Волна 3 — процесс и удобство.** 16 — юнит: контурная часть; 15 — прямая правка; 20 — юнит, план готов.

Закрыты: 01, 03, 05, 12, 13, 14, 17, 18.

## Ждёт Unica

Ждёт Unica (контурная часть сделана, юнит `unica-surface-limits` закрыт): 07, 08, 09 (проекция — `IngvarConsulting/unica#3763`), 10 (`#3764`), 11 (`#3765`), 19 (`#3770`).
