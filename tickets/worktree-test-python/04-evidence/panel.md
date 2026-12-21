# Панель тикета 04

Прогон 1: reviewer-spec → minimax-high, high; reviewer-tests →
minimax-high, high; reviewer-code → minimax-high, high; reviewer-kb →
minimax-high, high. Паков стандартов нет.

Вердикты: принять с находками (reviewer-spec, reviewer-tests,
reviewer-code), принять (reviewer-kb).

## Находки

- P2 skills/1c-testpilot/SKILL.md:218 — `run_e2e.sh` не передаёт
  `--tc-client-scope=session`, «клиент один на сеанс» неверно
  (reviewer-spec).
- P2 skills/1c-testpilot/SKILL.md:38 — правило выбора продублировано в
  девяти носителях (reviewer-code).
- P2 docs/dsh-install.md:103 — «один интерпретатор» без границы
  `TESTPILOT_PYTHON` между процессами (reviewer-code).
- P3 skills/1c-test-contour/SKILL.md:72 — `$PY` в примере не определён
  (reviewer-code).
- P3 docs/dsh-install.md:104 — потеряно «передаётся» (reviewer-code).
- P3 tests/test_testpilot_canon.py:49 — ловит только `python -m pytest`,
  не голый `pytest` (reviewer-code).
- P2 tests/test_testpilot_canon.py:96 — подстроки порознь, связь
  doctor/интерпретатор/run_e2e не проверена (reviewer-tests).
- P2 tests/test_testpilot_canon.py:119 — «один интерпретатор» даёт
  заголовок, не связь MCP/pytest (reviewer-tests).
- P3 tests/test_testpilot_canon.py:68 — `only_runner` принимает «не
  единственный» (reviewer-tests).
- P3 tests/test_testpilot_canon.py:112 — docs: имя ключа/env без порядка и
  стандартных путей (reviewer-tests).
- P3 tickets/worktree-test-python/04-evidence/canon-lints.log:1 — нет
  прогона линтов на базе cbce4df (reviewer-tests).

## Триаж

Все P2 исправлены доработкой 1: ложное утверждение о клиенте снято,
полное правило оставлено в двух документах и в остальных носителях
заменено короткой отсылкой, граница видимости переменных добавлена,
связи в контент-тесте усилены. P3 исправлены в том же проходе: `$PY` из
`doctor --json`, грамматика, запрет голого pytest, порядок источников в
документации, базовый прогон линтов. Снятых как не-проблема нет.
