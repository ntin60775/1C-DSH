# Список модулей testpilot продублирован в doctor, init_worktree и run_e2e

- Статус: closed
- Метки: enhancement
- Источник: панель ревью тикета 03 юнита worktree-test-python
- Проекция: —

## Что не так

Список `pytest`, `onec_db`, `testpilot` задан отдельно в
`scripts/doctor.py`, `scripts/init_worktree.sh` и `scripts/run_e2e.sh`.
Новый модуль придётся добавлять в трёх местах, а расхождение списков
даст разный вердикт готовности у проверок одного дерева.

## Что сделать

1. Вынести список модулей testpilot в общий python-слой
   `scripts/contour_paths.py`.
2. Использовать его в `doctor.py`, `init_worktree.sh` и `run_e2e.sh`.
3. Тест: перечень модулей в трёх проверках берётся из одного источника.

## Сделано

Перечень вынесен в `scripts/contour_paths.py` (`TESTPILOT_MODULES`);
`doctor.py`, `init_worktree.sh` и `run_e2e.sh` берут его оттуда; тест —
в `tests/test_testpilot_python.py`.
