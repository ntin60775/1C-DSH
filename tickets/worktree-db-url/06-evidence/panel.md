# Панель ревью тикета 06

Прогон 1, 2026-12-21, Europe/Kaliningrad. База: `94da95e`; голова ветки:
`b8d0071`.

Панель: reviewer-spec → minimax-high, high; reviewer-tests → minimax-high,
high; reviewer-code → minimax-high, high; reviewer-kb — пропуск:
KB-документы не менялись.

Вердикты: reviewer-spec — принять с находками; reviewer-tests — вернуть;
reviewer-code — вернуть.

Агрегат:

```
P2 tickets/worktree-db-url/06-live-acceptance.md:1 — нет разбора расхождений или строки «не было»
P2 tickets/worktree-db-url/06-evidence/before-stand.log:4 — К6.1: краснота на базовом коммите не показана
P2 tests/test_e2e_baseline.py:285 — новая охрана и метаданные без трассировки к решению
P2 tests/test_project_layout.py:302 — новая охрана без трассировки к решению
P2 tickets/worktree-db-url/04-e2e-baseline-template.md:138 — разбор дефекта без target-теста и красноты на базе
P2 skills/1c-project-layout/templates/e2e/test_contour_basics.py:175 — csv не понимает TOON-экранирование, строка теряется молча
P2 skills/1c-project-layout/templates/e2e/test_contour_basics.py:192 — JSON-строка фолбэка уходит в TOON-парсер и теряется
P2 skills/1c-project-layout/templates/e2e/test_contour_basics.py:218 — has_more с плохим next_offset молча обрывает список каталогов
P2 skills/1c-project-layout/templates/e2e/test_contour_basics.py:237 — ошибка разбора маскируется отказом «нет справочников»
P3 skills/1c-project-layout/templates/e2e/test_contour_basics.py:190 — лишняя JSON-ветка без требования и теста
P3 skills/1c-project-layout/templates/e2e/test_contour_basics.py:334 — проверка токена тавтологична, повторяет отбор discovery
P3 tests/test_e2e_baseline.py:200 — отказ discovery без подходящего объекта не проверяется
P3 skills/1c-project-layout/templates/e2e/test_contour_basics.py:203 — ветка dict без section недостижима
P3 skills/1c-project-layout/templates/e2e/test_contour_basics.py:243 — первые пять без отбора пустых дают ложный отказ
P3 skills/1c-project-layout/templates/e2e/test_contour_basics.py:239 — перебор всех справочников без предела и прогресса
```

Триаж: P2 — доработка воркера в этом проходе; P3 — правка в этом проходе
(все в срезе). Дополнительное решение оператора 21.12: исправить
`tests/test_run_e2e_sessions.py` на динамический свободный порт и изоляцию
состояния, чтобы тест не зависел от занятого 6003 (живой стенд erp-mini).
