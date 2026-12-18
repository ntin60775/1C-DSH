# Ворктри 1С: скрипт инициализации не переносит все локальные входы

- Статус: closed
- Метки: bug
- Источник: сессия
- Проекция: https://github.com/ntin60775/1C-DSH/issues/34

## Что не так

Актуализировано на текущем `main` (18.12.2026).

Ворктри наследует только файлы под git; машино-локальные входы проекта в git не живут (gitignore) и после `git worktree add` отсутствуют. Их переносит `scripts/init_worktree.sh`, а навыки (`1c-unica-worktree`, `1c-contour`, `1c-project-bootstrap`) описывают создание в два шага: `git worktree add` + `init_worktree.sh`.

Текущий `init_worktree.sh` уже переносит: `v8project.local.yaml` (с нормализацией абсолютного `File=` и `base` профилей), профили testpilot, `db-instances.yaml`, `.agents/skills`, `build/tools/`, файловую базу (копия из основного дерева, `--empty-ib`, `--share-base`), `build/hash-storages/` по условию, `.dsh/1c/contour` и `.dsh/1c/db-share`. `contour.local.json` не копируется намеренно.

Чего после init нет и что сломано:

1. `.agents/packs` не копируется.
2. `tools/` неполный: в основном дереве каталог целиком в `.gitignore`, в git живут только ранее добавленные файлы; машино-локальные `tools/ibsrv.sh`, `tools/mcp/`, `tools/syntax-check-excludes.txt`, `tools/AGENTS.md` в ворктри не попадают.
3. `build/.ibsrv/ibases.json` не генерируется. KB проекта ссылается на него как на файл (erp-mini: `docs/ops/publish-ibsrv.md`, `docs/services/ext-er/`, `docs/reference/contour.md`), поэтому в свежем ворктри KB-линт красный, пока не поднят стенд. Файл генерирует `scripts/publish_ib.sh start`; в нём путь базы дерева, поэтому копировать его из основного дерева нельзя.
4. Проверка в конце init смотрит только `v8project.local.yaml`, `v8project.yaml`, `.dsh/1c/contour.json`, профили, `build/tools/`, `.agents/skills/`. Отсутствие `.agents/packs`, локальных `tools/` и `ibases.json` даёт `rc 0` — тихая деградация; при ошибке печатается счётчик, а не точный список недостающего.
5. Повторный запуск init портит `build/tools/`: `cp -r` в существующий каталог создаёт `build/tools/tools/…` (та же форма в `build/hash-storages/`). Существующие файлы `tools/` не защищены от перезаписи.
6. Создание ворктри — два шага; второй легко забыть. Гейт `worktree_hint` после `git worktree add` только подсказывает работать в ворктри и init не запускает. Единой команды создания нет.

Проверено на временной фикстуре 18.12.2026: после `init_worktree.sh` с полным набором локальных входов присутствуют `.agents/skills`, `build/tools/`, база, `build/hash-storages/`; отсутствуют `.agents/packs`, игнорируемые `tools/*`, `build/.ibsrv/ibases.json`; init возвращает 0. В erp-mini ворктри `ticket-01-vpf-exchange` создавался так же: `.agents/skills` и локальные `tools/` в нём потом докопированы вручную.

## Что сделать

1. `scripts/init_worktree.sh`: добавить `.agents/packs`; переносить `tools/` только отсутствующими файлами (существующие не перезаписывать), `build/tools/` и `build/hash-storages/` по условию — merge без перезаписи и без вложенной копии при повторном запуске. Сохранить текущее покрытие (`v8project.local.yaml` с нормализацией, профили testpilot, `db-instances.yaml`, `.agents/skills`, база: копия по умолчанию, `--empty-ib`/`--share-base` явные исключения).
2. `build/.ibsrv/ibases.json`: генерировать конфиг под базу ворктри при init, не копировать из основного дерева; генерация одна — переиспользовать `publish_ib.sh`. Тогда KB-ссылка резолвится без поднятого стенда.
3. Не копировать производное и тяжёлое: `build/.ibsrv` (кроме сгенерированного `ibases.json`), `.gitmark`, `*-map.html`, `.scratch`, `test-results`, `__pycache__`. `vendor/` и `.local/` не переносить: vendor — тяжёлые `.cf`/`.cfe` (в erp-mini ~3 ГБ), `.local/` — память раннера и хеши базы, у копии своя.
4. Проверка в конце init — по всем перенесённым входам, включая `.agents/packs`, локальные `tools/` и `ibases.json` при файловой базе; при ошибке точный список недостающего. Отсутствие необязательного входа в основном дереве — сообщение, не ошибка.
5. Единая команда: `scripts/worktree_new.sh <путь> -b <ветка>` — `git worktree add` и `init_worktree.sh` с пробросом `--empty-ib`/`--share-base`; навыки и документация описывают один вызов.
6. Тесты: расширить `tests/test_init_worktree.py` (`.agents/packs`, `tools/` без перезаписи, `build/tools`/`hash-storages` без вложенной копии при повторе, `--empty-ib`/`--share-base`, генерация `ibases.json` с путём ворктри, точный список недостающего при ошибке); отдельный тест `worktree_new.sh`. Проверки: `pnpm test`, `pnpm typecheck`, python-набор, линт скиллов, KB-линт.
7. Обновить `1c-unica-worktree`, `1c-contour`, `1c-project-bootstrap`, `docs/reference/contour-components.md`, `docs/UNICA.md` под единый вызов и полный состав переноса.

## Сделано

- `scripts/init_worktree.sh` переносит `.agents/packs` и локальные `tools/` (только отсутствующие), дополняет `.agents/skills`, `build/tools/` и `build/hash-storages/` без перезаписи и вложенной копии при повторе, генерирует `build/.ibsrv/ibases.json` под базу ворктри; в конце — проверка входов и точный список недостающего. `vendor/`, `.local/` и производное не переносятся.
- `scripts/worktree_new.sh <путь> -b <ветка>` создаёт ворктри и запускает init; `--empty-ib` и `--share-base` пробрасываются.
- `scripts/publish_ib.sh config` — единая генерация конфига публикации без запуска ibsrv.
- Тесты: `tests/test_init_worktree.py` (новые копии, отсутствие перезаписи, повторный init, `--empty-ib`, точный список недостающего, `worktree_new.sh`), `tests/test_publish_ib.py` (`config`).
- Скиллы `1c-unica-worktree`, `1c-contour`, `1c-project-bootstrap` и документация обновлены под единый вызов.
- Проверки: `pnpm test` (573 теста), `pnpm typecheck`, python-набор (35 файлов), линт скиллов, KB-линт — зелёные.
