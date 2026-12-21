# Ворктри 1С: прогон pytest требует venv тестпилота, команда не воспроизводится между агентами

- Статус: closed
- Метки: bug
- Источник: сессия
- Проекция: —

## Что не так

Контекст: erp-mini, юнит `site-integration`, тикет 01, ворктри
`site-integration-01` (создан `enter_worktree`, инициализирован
`init_worktree.sh`, своя база `build/ib`, свой прокси `:6004`, профиль
testpilot `main` смотрит на базу ворктри). Тесты тикета —
`tests/e2e/test_site_integration_01.py` — импортируют `onec_db` и
`testpilot` (Python API testpilot). Пути в ворктри верные; проблема не в них.

Воркер отчитался прогоном `python -m pytest tests/e2e/test_site_integration_01.py -q`
(6 passed). Независимый механик в том же ворктри эту команду повторить не смог:

```
$ python -m pytest tests/e2e/test_site_integration_01.py -q
exit 127
bash: строка 1: python: команда не найдена

$ python3 -m pytest tests/e2e/test_site_integration_01.py -q
exit 2
ModuleNotFoundError: No module named 'onec_db'
```

`/usr/bin/python3` — 3.13.5, в нём нет `onec_db` и `testpilot`. Оба пакета
(и pytest 9.1.1) стоят в venv тестпилота
`/home/prog7/.local/venvs/1c-testpilot/bin/python`; этот же путь записан в
`.dsh/1c/contour.json` как `1c.testpilot.python`. С ним тесты импортируются
и прогон возможен. Таким образом, результат зависит от того, какой
интерпретатор взял агент, а названная в отчёте команда между сессиями и
ролями не воспроизводится.

Канонический раннер `$DSH_1C_ROOT/scripts/run_e2e.sh` умеет venv, но
механик об этом не знает: в контракте роли сказано только «запускает
написанные тесты и отдаёт отчёт», а `run_e2e.sh` упомянут лишь в навыке
`1c-test-contour`, который механик не получает. При этом сам `run_e2e.sh`
берёт интерпретатор из `TESTPILOT_PYTHON` или жёстких
`~/.local/venvs/1c-testpilot`/pipx, а не из
`contour.json → 1c.testpilot.python`, которым пользуется MCP testpilot:
две настройки одного интерпретатора могут разойтись.

Сопутствующий факт (не дефект контура, исправлен в проекте): тест
первого прохода брал адрес БД из `ONEC_DB_URL`/`.dsh/1c/contour.local.json`,
а при отсутствии файла молча падал на `127.0.0.1:6003` основного дерева.
Это тот же класс ошибки «тест ушёл в чужую базу»; при проверке правил
ворктри его стоит помнить.

## Что сделать

1. Один интерпретатор тестов: резолвер в `scripts/run_e2e.sh` (и в общем
   слое) читает `1c.testpilot.python` из `.dsh/1c/contour.json`, затем
   явный `TESTPILOT_PYTHON`, затем известные venv-пути; отчёт раннера
   называет выбранный путь. MCP testpilot и pytest идут через один и тот же
   интерпретатор.
2. Единая команда прогона: в навыках `1c-test-contour`,
   `1c-unica-worktree`, документации и шаблоне секции `AGENTS.md` назвать
   `run_e2e.sh` единственным способом запуска pytest; прямые
   `python`/`python3 -m pytest` — неподдерживаемый обход, потому что пакеты
   живут в venv тестпилота. OntoShip не меняется: его роль механика
   доменно-независима, команду получает проект из шаблона секции `AGENTS.md`.
3. Обнаружимость: `init_worktree.sh` и/или `doctor` проверяют импорт
   `pytest, onec_db, testpilot` в выбранном интерпретаторе и печатают
   готовую команду `run_e2e.sh` для дерева; неготовность — FAIL/WARN с
   именем интерпретатора, а не молчаливый зелёный.
4. Тесты: резолвер интерпретатора (`contour.json` приоритетнее, явный
   `TESTPILOT_PYTHON`, несуществующий путь — громкий отказ); прогон pytest
   в ворктри с нестандартным `1c.testpilot.python`; проверка сообщения
   `init_worktree.sh`/`doctor` о команде прогона.

## Сделано

Закрыто юнитом `worktree-test-python`
([спека](../docs/plans/worktree-test-python.md)): резолвер интерпретатора,
единый `run_e2e.sh`, MCP-запись на том же интерпретаторе, проверки `doctor`
и `init_worktree.sh`, канон, шаблон секции `AGENTS.md` и тесты влиты в
`main` 21.12. OntoShip не менялся: его роль механика остаётся
доменно-независимой.
