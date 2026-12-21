# Ворктри 1С: init_worktree оставляет профиль testpilot для неперенесённой базы

- Статус: closed
- Метки: bug
- Источник: сессия
- Проекция: —

## Что не так

18.12.2026 ворктри `site-integration-01` проекта erp-mini создан
`enter_worktree` + `init_worktree.sh`. `init_worktree.sh` скопировал
`.dsh/1c/testpilot/profiles.yaml`, нормализовав `base` профиля `base2` в
относительный `../../../build/ib-base2`, но саму вторую базу
`build/ib-base2` в ворктри не копирует — переносится только основная
`build/ib`. В результате `doctor .` в ворктри даёт:

```
FAIL mcp: профили testpilot: base не резолвится в каталог — «base2»:
«../../../build/ib-base2» →
/home/prog7/home/dev/work/erp-mini/.agents/worktrees/site-integration-01/build/ib-base2;
относительный base считается от каталога profiles.yaml
```

Юнит `site-integration` базу `base2` не использовал; профиль `base2` убран
из локального `profiles.yaml` ворктри вручную, после чего `doctor` стал
зелёным (с WARN). Любое другое дерево с несколькими базами получит тот же
FAIL.

## Что сделать

1. `scripts/init_worktree.sh`: при переносе `profiles.yaml` не оставлять
   профили баз, чьих каталогов нет в ворктри (удалять/помечать
   невыбираемыми), либо копировать явно перечисленные `--instance` /
   `--share-base`; для `base2` из `db-instances.yaml` — то же.
2. `scripts/doctor.py`: отсутствие необязательной второй базы в ворктри не
   считать FAIL, если профиль не выбран/не объявлен; или давать точное
   указание, что сделать.
3. Тест в `tests/test_init_worktree.py`: основное дерево с профилями `main` и
   `base2`, ворктри без `base2` → init и doctor не падают, битого профиля не
   остаётся.

## Сделано

- `scripts/init_worktree.sh`: при переносе `db-instances.yaml` абсолютный
  `File=` под основным деревом нормализуется в относительный, как у
  профилей. Шаг 3б убирает из копий профили и инстансы, чья файловая база не
  перенесена в ворктри, и называет убранные в выводе.
- `scripts/doctor.py`: FAIL `mcp.testpilot-base` называет, что делать: убрать
  профиль или скопировать каталог базы в ворктри.
- `tests/test_init_worktree.py`: кейс `secondary` — профиль и инстанс `base2`
  убраны, `main` остался, `doctor` не ругается на base профилей.
