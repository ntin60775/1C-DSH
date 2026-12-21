# Панель ревью тикета 02

Прогон 1, 2026-12-21, Europe/Kaliningrad. База: `9779ca3`; голова ветки:
`1b4ef85`.

Панель: reviewer-spec → minimax-high, high; reviewer-tests → minimax-high,
high; reviewer-code → minimax-high, high; reviewer-kb — пропуск:
KB-документы не менялись.

Вердикты: reviewer-spec — вернуть; reviewer-tests — вернуть;
reviewer-code — вернуть.

Агрегат:

```
P1 scripts/e2e_sweep.py:266 — --instance url отвергается: канал инстанса ≠ канала дерева
P2 scripts/e2e_sweep.py:270 — явный --url без query теряет эффективный канал дерева
P2 scripts/run_e2e.sh:236 — дублирует channel= в url при наличии query-канала
P2 tickets/worktree-db-url/02-e2e-run-sweep.md:1 — нет разбора расхождений или строки «не было»
P3 tests/test_e2e_sweep.py:248 — нет кейса явного адреса без ?channel при непустом канале
P3 tests/test_run_e2e.py:237 — канал ворктри равен владельцу, источник канала не различается
P3 tests/test_e2e_sweep.py:442 — канал шаринга равен владельцу, источник канала не различается
P3 scripts/e2e_sweep.py:270 — дубль правила канала, чужой `_query_channel`
P3 scripts/e2e_sweep.py:35 — --json-перечень ошибок без address-not-allowed
P3 scripts/e2e_sweep.py:341 — путь корня не экранирован в команде подъёма
```

Триаж: P1/P2 — доработка воркера в этом проходе; все P3 — правка в этом
проходе (в срезе с расширением по решению оператора).

Решение оператора (21.12): каналы, объявленные в `db-instances.yaml`
дерева, допустимы для этого дерева. Явный адрес с таким каналом
принимается, если схема, хост, порт и путь совпадают с разрешённым
адресом; нечитаемый контейнер инстансов прав на чужой канал не даёт.
Правило Г1, его матрица, тесты и спека приводятся к этой норме в рамках
тикета 02 (расширение носителей: `scripts/contour_paths.py`,
`tests/test_contour_paths.py`, `docs/plans/worktree-db-url.md`).
