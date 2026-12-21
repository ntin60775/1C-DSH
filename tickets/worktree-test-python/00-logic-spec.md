# Логическая вычитка спеки — `worktree-test-python`

- Прогон: ревью спеки перед план-гейтом.
- Маршрут: корневой агент, модель DeepSeek-Flash.
- Спека: `docs/plans/worktree-test-python.md` (draft в рабочем дереве).
- База сверки: коммит `f26bfa5`, вход — ишью 03.

**Вердикт:** критичных логических ошибок нет; найдено четыре замечания
(одна существенная неоднозначность, две неточности формулировок, одно
уточнение полей), все исправлены в спеке до план-гейта.

## Структура аргументации

Тезис: в дереве нужен один интерпретатор testpilot для pytest и MCP, одна
команда прогона `run_e2e.sh`, а неготовность окружения должна быть видна
как FAIL/WARN. Посылки: в контуре нет чтения
`1c.testpilot.python`; `run_e2e.sh` выбирает интерпретатор своим
порядком; доставка запускает скрипт testpilot, чей shebang может
указывать на другой интерпретатор; в каноне есть прямые обходы.
Вывод: единый резолвер, запуск MCP выбранным Python, единая команда
прогона, проверки в `doctor`/`init_worktree.sh`, правка канона.

## Находки

| № | Место | Ошибка или неоднозначность | Триаж | Что сделано |
|---|---|---|---|---|
| 1 | Г1 и Г2 | Резолвер возвращает «отказ», а доставка использует путь даже при отказе: без явного контракта результата это два разных правила | существенно | В Г1 названо, что результат — путь, источник и причина отказа; Г2 говорит, что доставка использует этот путь, а скрипты, `doctor` и `init_worktree.sh` отказ не лечат |
| 2 | Ограничения | «закреплена в секции AGENTS.md проектов» — шаблон попадёт в проекты только после поставки | исправлено | Заменено на шаблон секции `AGENTS.md` с оговоркой о следующей поставке |
| 3 | Цель | «любой агент в любом дереве получает один и тот же интерпретатор» — в разных деревьях `contour.json` может отличаться | исправлено | Уточнено: в одном дереве один интерпретатор и одна команда; правило выбора одинаково для основного дерева и ворктри |
| 4 | Г3, Г5 | Не названы поля выбранного интерпретатора в сводке и машинном отчёте | тривиально | Названы `python`/`python_source` в `E2E_SUMMARY_JSON` и `python`/`pythonSource` в записи сервера `1c-testpilot` |

## Принятые риски

- `TESTPILOT_PYTHON` уступает проектному ключу `1c.testpilot.python` —
  прямое требование ишью 03; переопределить можно только убрав ключ.
- Путь venv testpilot в коммитимом `contour.json` машинный; при смене
  машины его правят в проекте либо оставляют пустым и используют env
  или стандартный venv.
- `DSH_1C_TESTPILOT` должен указывать Python-точку входа testpilot;
  произвольная shell-обёртка не поддерживается.
- `run_e2e.sh` больше не доустанавливает pytest; окружение ставит только
  `scripts/install_testpilot.sh`. Это осознанный fail-loud вместо
  тихой подмены окружения.
- Живой e2e на 1С-базе не входит в юнит: доказательство держится на
  временных деревьях и фейковых интерпретаторах. Реальный импорт модулей
  проверяют `doctor` и тесты с окружением, но не стенд 1С.
- Контракт роли механика в OntoShip правится отдельно; в этом юните
  команда становится обнаружимой через `doctor`, `init_worktree.sh`,
  навыки и шаблон секции `AGENTS.md`.

## Сверка фактов

| Утверждение | Первоисточник | Команда/вывод | Коммит | Вердикт |
|---|---|---|---|---|
| `run_e2e.sh` берёт `TESTPILOT_PYTHON`, затем venv, затем pipx; `contour.json` не читает, путь не печатает; проверяет только `import pytest` и сам ставит pytest | `scripts/run_e2e.sh`, блок «окружение testpilot» | `sed -n 60,73p scripts/run_e2e.sh` — строки с `PY=`, `[ -x ... ]`, `"$PY" -c 'import pytest' 2>/dev/null || ... pip install` | `f26bfa5` | подтверждено |
| `1c.testpilot.python` не читает ни один файл контура | `src`, `scripts`, `skills`, `docs`, `templates`, `workflows` на базе | `git grep -n '1c\.testpilot\.python' HEAD -- src scripts skills docs templates workflows` — «нет совпадений» | `f26bfa5` | подтверждено (в рабочем дереве ключ есть только в новой спеке) |
| В ZCode ключ читал `doctor.py`, а `wire_config` дописывал путь venv | история | `git show ddef60c:scripts/doctor.py` — `contour.get("1c", {}).get("testpilot") ... python`; `git show ddef60c:scripts/wire_config.py` — `scaffold["1c"]["testpilot"] = {"python": ...}` | `ddef60c` | подтверждено |
| Доставка запускает `DSH_1C_TESTPILOT` или `~/.local/bin/1c-testpilot`, shebang выбирает интерпретатор | `src/delivery/config.ts`; `scripts/install_testpilot.sh` | `sed -n 651,671p src/delivery/config.ts` — `const testpilot = ...` и `command: testpilot`; `scripts/install_testpilot.sh` — симлинк на `$VENV/bin/1c-testpilot` | `f26bfa5` | подтверждено (локально shebang указывает на `~/.local/venvs/1c-testpilot/bin/python`) |
| `install_testpilot.sh` ставит `1c-testpilot[allure]` и wheel `1c_onec_db`, создаёт симлинк | `scripts/install_testpilot.sh` | `sed -n 1,50p scripts/install_testpilot.sh` — пины, `VENV=...`, импорт `pytest, testpilot`, `Onedb pin`, `ln -sfn` | `f26bfa5` | подтверждено |
| `doctor` проверяет только наличие команды `1c-testpilot` и профили, импорт и команду прогона не проверяет | `scripts/doctor.py`, `check_testpilot` | `sed -n 1083,1110p scripts/doctor.py` — `configured`, `candidate`, `find_input(root, "testpilot/profiles.yaml")`, нет `import pytest`/`run_e2e` | `f26bfa5` | подтверждено |
| `init_worktree.sh` проверяет только файлы воркспейса; тестовое окружение и команду прогона не проверяет и не печатает | `scripts/init_worktree.sh` | `grep -n "testpilot\|run_e2e\|pytest" scripts/init_worktree.sh` — только профили и копирование/проверка входа; команд `pytest`/`run_e2e` нет | `f26bfa5` | подтверждено |
| В каноне есть прямой `python3 -m pytest` и жёсткие пути venv в примерах | `skills/1c-project-bootstrap/SKILL.md`, `skills/1c-test-contour/SKILL.md`, `workflows/1c-e2e-author.dwf.ts`, `workflows/1c-e2e-run.dwf.ts` | `grep -rn "python3\? -m pytest" ...` — `skills/1c-project-bootstrap/SKILL.md:198`; `grep` по `venvs/1c-testpilot/bin/python` — `1c-test-contour:70`, `1c-e2e-author:71`, `1c-e2e-run:115` | `f26bfa5` | подтверждено |
| `templates/contour.json` не содержит `1c.testpilot.python` | `templates/contour.json` | `grep -n 'testpilot\|"1c"' templates/contour.json` — только `"testpilot": {"profile": "main"}`, `"1c": {"publish":...}` | `f26bfa5` | подтверждено |
