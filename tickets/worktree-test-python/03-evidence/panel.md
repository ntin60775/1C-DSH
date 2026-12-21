# Панель тикета 03

Прогон 1: reviewer-spec → minimax-high, high; reviewer-tests →
minimax-high, high; reviewer-code → minimax-high, high.
reviewer-kb — пропуск: KB-документы не менялись. Паков стандартов нет.

Вердикты: принять (reviewer-spec), принять с находками (reviewer-tests,
reviewer-code).

## Находки

- P2 scripts/doctor.py:1211 — при FAIL импорта/скрипта state сервера
  остаётся ok (reviewer-code).
- P2 scripts/init_worktree.sh:598 — stderr импорта проглочен; любая
  ошибка = «нет модулей» (reviewer-code).
- P3 scripts/init_worktree.sh:607 — подсказка установки дублируется после
  reason резолвера (reviewer-code).
- P3 scripts/doctor.py:1085 — список модулей продублирован: doctor,
  init_worktree.sh, run_e2e.sh (reviewer-code).
- P2 tests/test_init_worktree.py:263 — негативом проверен только onec_db,
  pytest/testpilot нет (reviewer-tests).
- P3 tests/test_doctor.py:750 — нет теста таймаута пробного `--help`
  (reviewer-tests).
- P3 tests/test_init_worktree.py:215 — трассировка без spec-пути, только
  «Т3 (Г6)» (reviewer-tests).

## Триаж

P2 исправлены доработкой 1: state сервера на FAIL, различение причины
импорта в init_worktree, тесты отсутствия всех трёх модулей. P3
исправлены в том же проходе: дубль подсказки снят, тест таймаута и
spec-трассировка добавлены. Список модулей вынести в общий слой — правка
захватывает `scripts/run_e2e.sh` (носитель Т1) и выходит за рамки Т3;
заведён ишью 17.
