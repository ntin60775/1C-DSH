# Тикет 3 — Диагностика стенда и doctor

Срез: Г4 и Г5 спеки «Адрес 1c-db в ворктри» — `db_status.py` (и
`start_1c_db.sh --status`) и `doctor.py` отказывают по правилу адреса, не
пробуя чужой прокси.

Блокеры: 1.

## Демо-путь

Ворктри без действительного факта и без годного `db-share`:
`start_1c_db.sh --status` — exit 2 с причиной, корнем и исполнимой
командой подъёма; `doctor.py` — FAIL, `dbUrl: null` в `--json`, ни одной
пробы `1c-db`; основное дерево без факта — без нового FAIL; годный
`db-share` — адрес владельца.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К3.1 | Г4 | tickets/worktree-db-url/03-evidence/db-status.log | probe tickets/worktree-db-url/03-evidence/db-status.log | `python3 tests/test_db_status.py` и `python3 tests/test_start_1c_db.py` exit 0; сценарии: ворктри без действительного факта и без годного `db-share` — exit 2 с причиной, `realpath` корня и исполнимой командой подъёма; фейковый прокси со счётчиком запросов равен нулю; заглушка `ss`/пробы `/1c/status` в `PATH` не вызвана; явный чужой адрес (включая чужой канал) отвергнут; нечитаемый вход — отказ или недействительность без права на чужой адрес; основное дерево без факта, свой факт и годный `db-share` снимают диагностику как прежде; сценарий «проект без контура с `ONEC_DB_URL`» переработан под правило (контур под явный адрес либо отказ). На базовом коммите критерий красный |
| К3.2 | Г5 | tickets/worktree-db-url/03-evidence/doctor.log | probe tickets/worktree-db-url/03-evidence/doctor.log | `python3 tests/test_doctor.py` exit 0; FAIL с корнем и исполнимой командой подъёма в тексте и `dbUrl: null` по типизированному исходу резолвера для: ворктри без действительного факта и без годного `db-share` (в том числе без `contour.local.json` и с local без `root`), устаревшего `desired_url`, local без `url`, нечитаемого local, чужого `root`, битого или нерезолвящегося `db-share`, владельца-ворктри без факта; при `dbUrl: null` записи и пробы `1c-db*` в `mcp.records`/`servers` не строятся, `/1c/status` и `http_alive` по ним не вызываются, `--json` корректен; годный `db-share` — без FAIL, эффективный адрес владельца; основное дерево без факта — без нового FAIL; `--fix` удаляет унаследованный local в ворктри; `db-instances.yaml` в ворктри без стенда — URL не строится, проб нет. На базовом коммите критерий красный |

## Носители

`scripts/contour_paths.py` (функция Г1), `scripts/db_status.py`,
`scripts/doctor.py`, `tests/test_db_status.py`, `tests/test_start_1c_db.py`,
`tests/test_doctor.py`.

## Не входит

`run_e2e.sh` и `e2e_sweep.py` (Т2), шаблон (Т4), канон и init (Т5), живая
приёмка (Т6).
