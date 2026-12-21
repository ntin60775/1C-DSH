# Т4 — Канон: одна команда прогона и один интерпретатор

Срез: Г7 спеки «Один интерпретатор тестов testpilot и единая команда
прогона pytest».

Блокеры: 1, 2, 3.

## Зачем

В каноне остались прямые обходы: `skills/1c-project-bootstrap` предлагает
собирать набор через `python3 -m pytest`, `skills/1c-testpilot` советует
передавать pytest опцию напрямую, а примеры разведки в
`skills/1c-test-contour` и workflow называют жёсткий путь venv. Без правки
документации агент и механик разных ролей снова получат разные
интерпретаторы и обход раннера.

## Что делается

- Перечисленные в Г7 навыки, workflow, шаблоны и документация
  переписываются: pytest — только через `run_e2e.sh`; исполнимых примеров
  `python -m pytest`/`python3 -m pytest` нет; жёсткий путь стандартного
  venv не задан единственным способом; интерпретатор берётся правилом
  выбора; MCP-запись `1c-testpilot` и pytest используют один
  интерпретатор.
- В `skills/1c-testpilot` строка про `--tc-client-scope=session` и
  передачу pytest напрямую переписывается или снимается.
- В `skills/1c-project-bootstrap` убрана проверка прямым pytest,
  описываются ключ `1c.testpilot.python` в JSON-форме и проверка
  `doctor`. `templates/contour.json` показывает ключ с пустым значением
  (пусто — авто). `templates/agents-section.md` закрепляет команду
  прогона.
- `docs/dsh-install.md` и `docs/reference/contour-components.md`
  описывают единый интерпретатор и команду. Новый
  `tests/test_testpilot_canon.py` проверяет положительные утверждения и
  отсутствие исполнимых обходов/жёсткого venv-пути.
- Правка канона проходит проходы по `docs/TEXT-STYLE.md` против
  первоисточников; формулировки принимает оператор.

## Демо-путь

`python3 tests/test_testpilot_canon.py` зелёный: в навыках и шаблоне
назван `run_e2e.sh` и ключ `1c.testpilot.python`, прямых команд pytest и
жёсткого пути venv нет; `templates/contour.json` содержит ключ; линты
скиллов и KB зелёные; оператор принял формулировки.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К4.1 | Г7 | tickets/worktree-test-python/04-evidence/canon-test.log | probe tickets/worktree-test-python/04-evidence/canon-test.log | `python3 tests/test_testpilot_canon.py` exit 0: `run_e2e.sh` назван единственным прогоном в `skills/1c-test-contour` и `skills/1c-unica-worktree`; ключ `1c.testpilot.python` в JSON-форме и проверка `doctor` есть в `skills/1c-project-bootstrap`; строка `--tc-client-scope=session` про прямой pytest переписана/снята в `skills/1c-testpilot`; правило выбора интерпретатора и один интерпретатор у MCP-записи `1c-testpilot` и pytest описаны в `docs/dsh-install.md` и `docs/reference/contour-components.md`; `templates/contour.json` показывает ключ с пустым значением; `templates/agents-section.md` закрепляет `run_e2e.sh`; в `workflows/1c-e2e-author.dwf.ts` и `workflows/1c-e2e-run.dwf.ts` нет жёсткого venv и предложения прямого pytest; в перечисленных файлах нет исполнимых примеров `python -m pytest`/`python3 -m pytest` и жёсткого пути venv как единственного способа; на базовом коммите тест падает |
| К4.2 | Г7 | tickets/worktree-test-python/04-evidence/canon-lints.log | probe tickets/worktree-test-python/04-evidence/canon-lints.log | Охранник, на базе зелёный (источник инварианта: `AGENTS.md`, разделы «Скиллы — под слоты DSH» и «Проверка перед коммитом»; `docs/ontology.md`, инварианты I1–I6/I8–I10): `python3 scripts/lint_skill_frontmatter.py` exit 0; `python3 scripts/lint_skill_frontmatter.py .agents/skills` exit 0; `python3 .agents/skills/kb-search/gitmark.py lint --strict` — чисто |
| К4.3 | Г7 | tickets/worktree-test-python/04-evidence/operator-acceptance.txt | probe tickets/worktree-test-python/04-evidence/operator-acceptance.txt | Внешний шаг оператора, не проверка нового поведения (источник: `docs/TEXT-STYLE.md`, раздел о правке канона): оператор принял формулировки правок канона после проходов по `docs/TEXT-STYLE.md`; ответ записан в артефакт |

## Носители

`skills/1c-test-contour/SKILL.md`,
`skills/1c-unica-worktree/SKILL.md`,
`skills/1c-project-bootstrap/SKILL.md`,
`skills/1c-testpilot/SKILL.md`,
`workflows/1c-e2e-author.dwf.ts`, `workflows/1c-e2e-run.dwf.ts`,
`templates/agents-section.md`, `templates/contour.json`,
`docs/dsh-install.md`, `docs/reference/contour-components.md`,
`tests/test_testpilot_canon.py` (новый).

## Не входит

Код резолвера и раннера (Т1), MCP-доставка (Т2),
`doctor`/`init_worktree.sh` (Т3), живой 1С-прогон и поставка контура в
проекты парка.

## Панель

Панель: reviewer-spec → minimax-high, high; reviewer-tests → minimax-high,
high; reviewer-code → minimax-high, high; reviewer-kb → minimax-high,
high.

Агрегат прогона 1 — в `04-evidence/panel.md`. Обязательные правки: ложное
«клиент один на сеанс» в навыке testpilot; дубль правила выбора в девяти
носителях; граница видимости `TESTPILOT_PYTHON`; проверка связи
doctor/интерпретатор/run_e2e и связи MCP/pytest в контент-тесте.
Необязательные: `$PY`, грамматика, запрет голого pytest, порядок
источников в документации, базовый прогон линтов. Все исправлены.

## Отчёт прохода

Сделано: правка десяти носителей канона по Г7 — pytest только через
`run_e2e.sh`, интерпретатор по правилу выбора, один интерпретатор у
MCP-записи `1c-testpilot` и pytest, ключ `1c.testpilot.python` в шаблоне
`contour.json`; новый `tests/test_testpilot_canon.py`; доказательства и
приёмка формулировок оператором в `04-evidence/`.

Проверки: `python3 tests/test_testpilot_canon.py` exit 0;
краснота на базе cbce4df — exit 1; `python3 scripts/lint_skill_frontmatter.py`
exit 0; `python3 scripts/lint_skill_frontmatter.py .agents/skills` exit 0;
`python3 .agents/skills/kb-search/gitmark.py lint --strict` exit 0;
`pnpm test` exit 0 (26 файлов, 624 теста); `pnpm typecheck` exit 0; весь
python-набор (все `tests/test_*.py`) exit 0. Проверка имён по
`.forbidden-names.txt` — одно срабатывание
`skills/1c-ibcmd-delivery/SKILL.md:155`, оно есть на базе и файл тикетом
не тронут. Механические гейты паков: паков нет (`.agents/packs`
отсутствует). Проверки prod тикетом 04 не названы.

Панель: один прогон, четыре проверки (соответствие спеке, тесты, код,
документация); обязательных находок 5, необязательных 6 — все исправлены.
Доработок воркера: 1. Запусков ролей: 7 (исполнитель 1, механик 2, ревью 4).
Приёмка формулировок оператором: первичная и повторная после панели —
обе «Принять», записаны в `04-evidence/operator-acceptance.txt`.

Наблюдение: плановых осмотров воркера — 1 (через 5 минут: изменены
целевые файлы, новых коммитов нет, воркер работал); поправок — 0;
перезапусков — не запускались (инструмента прерывания нет, потребность не
возникла); отклонений нет.

Открытая зацепка: [ишью 17](../../issues/17-testpilot-module-list-duplication.md) —
список модулей testpilot продублирован в трёх проверках.

sync: origin настроен; ветка в main не влита и не отправлена — по команде
оператора.

Статус: принят 21.12 (ветка worktree-test-python-01; в main не влит).
