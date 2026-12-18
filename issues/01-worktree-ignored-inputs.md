# Ворктри 1С: игнорируемые входы (скиллы, паки, tools) не копируются автоматически

- Статус: open
- Метки: bug
- Источник: сессия
- Проекция: https://github.com/ntin60775/1C-DSH/issues/34

## Что не так

При создании ворктри (ветки и checkout) сервис ворктри DSH переносит только файлы, отслеживаемые git. Игнорируемые входы проекта в новый checkout не попадают: `.agents/skills`, `.agents/packs`, `tools/`, `v8project.local.yaml`, профили testpilot, инстансы, `build/tools`. Это штатное поведение сервиса ворктри DSH.

Плагин контура 1С ворктри сам не инициализирует:

- `scripts/init_worktree.sh` копирует часть игнорируемых входов, но запускается только вручную; скилл `1c-unica-worktree` предписывает запускать его после `git worktree add`;
- гейт `worktree_hint` после bash-команды `git worktree add` выдаёт только заметку;
- гейт `session_context` только сообщает, что сессия находится в ворктри;
- при создании ворктри через UI DSH (Forge-панель, сервис ворктри) bash-команды нет, поэтому нет ни заметки, ни запуска init.

Скрипт также не покрывает `.agents/packs`, `tools/`, `build/.ibsrv/ibases.json`, `.local`, `vendor/`.

## Воспроизведение и доказательство

Проект erp-mini, ворктри `.agents/worktrees/ticket-01-vpf-exchange`, создан в DSH. После создания в нём не было:

- `.agents/skills` (12 скиллов OntoShip);
- `.dsh/1c/testpilot/profiles.yaml` и `.dsh/1c/db-instances.yaml`;
- `build/tools/`;
- `tools/ibsrv.sh`, `tools/mcp/`, `tools/syntax-check-excludes.txt`, `tools/AGENTS.md`;
- `build/.ibsrv/ibases.json`.

KB-линт ворктри падал с ошибками I4 на ссылках на `tools/ibsrv.sh` и `build/.ibsrv/ibases.json`. После ручного копирования `.agents/skills` и запуска `init_worktree.sh` остались 6 ошибок I4; после докопирования `tools/` и `build/.ibsrv/ibases.json` (путь базы переписан на ворктри) `gitmark lint --strict` — чисто, 146 файлов.

Доказательства: `/home/prog7/home/dev/work/erp-mini/.scratch/ontoship-deploy/2026-12-17/`.

## Что сделать

1. Расширить `scripts/init_worktree.sh`: копировать `.agents/packs` и отсутствующие файлы `tools/` (без перезаписи существующих файлов ворктри); добавить режим `--local-only` для быстрой инициализации локальных входов без работы с базой, `build/hash-storages` и маркером тест-контура.
2. В плагине `dsh-1c-contour` автоматически инициализировать локальные входы при входе сессии в связанный ворктри проекта 1С. Точка подключения — `working-directory/access`: она срабатывает и при создании ворктри через DSH, и при смене cwd на ворктри. Запуск один на ворктри (single-flight), ошибка копирования не блокирует переход каталога, основное дерево не трогается.
3. Автоматически не копировать `build/ib` (объём и выбор «пустая / копия / общая» — решение оператора), а также `vendor/`, `.local/`, `build/.ibsrv/ibases.json`, `registry.local.json`, `contour.local.json`.
4. Тесты: расширить `tests/test_init_worktree.py`, добавить тест условия автозапуска; прогнать `pnpm test`, `pnpm typecheck`, python-тесты, линт скиллов, KB-линт.
5. Обновить скиллы (`1c-unica-worktree`, `1c-contour`, `1c-project-bootstrap`) и документацию.

## Известный отдельный вопрос

`build/.ibsrv/ibases.json` — генерируемый файл публикации с путём к базе дерева; в свежем ворктри его нет, пока не поднят стенд. KB проекта ссылается на него как на файл, поэтому линт в свежем ворктри будет красным до публикации. Решить отдельно: либо ссылка в KB не должна требовать локальный генерируемый файл, либо инициализация стенда должна его создавать.
