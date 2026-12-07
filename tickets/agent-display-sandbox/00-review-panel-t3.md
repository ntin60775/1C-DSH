# Ревью-панель T3 — `agent-display-sandbox`

07.12, база `50bdc2b`, изменение — `e60bf65` + правки панели.
Один прогон, четыре роли; все отчёты получены.

| Роль | Маршрут | Уровень | Вердикт |
|---|---|---|---|
| t3-spec | `qwen-token-plan-max/qwen4-max` | medium | вернуть |
| t3-tests | `qwen-token-plan-max/qwen4-max` | medium | вернуть |
| t3-code | `qwen-token-plan-max/qwen4-max` | medium | вернуть |
| t3-kb | `qwen-token-plan-max/qwen4-max` | medium | принять с находками |

## P1 и закрытие

| Находка | Исход |
|---|---|
| Корпус `visible-launch` не подключён к `GateName`/раннеру — векторы не проигрываются, мутация «гейт всегда allow» зелёная | `tests/parity/scenario.ts` знает `visible-launch`, `gates.spec.ts` грузит корпус; 16 кейсов в прогоне, 450 тестов |
| Нет юнит-теста `visibleHit` (AGENTS.md: вектор + юнит) | `tests/unit/visible-launch.spec.ts`, 18 кейсов, включая обходы |
| `designerMention` глушил гейт словом designer в любом месте команды | заменён на `designerHit(command)`: молчит только там, где `no-designer` владеет DESIGNER-запуском; `1cv8c … designer` снова deny |

## P2/P3

- `DISPLAY=:1 1cv8c`, `bash -lc`, `sh -ec`, `sleep 1 & 1cv8`, `bash --restricted -c`
  обходили разбор — присваивания и shell-флаги закрыты в `src/command.ts`,
  длинные флаги не считаются `-c`.
- Счётчики: README, `docs/README.md`, `docs/reference/contour-components.md`,
  `docs/dsh-gates.md` — 13 гейтов; шапка таблицы согласована.
- `reasonIncludes` векторов — маркер отказа и `start_1c_db.sh` вместо дубля кода.
- Добавлены векторы `.exe`, `--headless`, `bash -c`, `--restricted`, `DESIGNER`.
- Канон: attach — `connect` + стартер, без прямого `1cv8c`; «теперь» убрано;
  старый пул 97–99 в комментарии теста заменён арендой 90–189.
- Живая проба критерия 6 приложена артефактами (окно на `:120`, ноль на `:0`).
- Счётчики/даты: `docs/ops/continue.md` updated 2026-12-07.

## Пробелы

- `.forbidden-names.txt` в ворктри нет (gitignored) — проверка имён не
  выполнялась; в основном чекауте файл есть, греп запускается после merge.
- `start_1c_db.sh --visible` открывает окно, но база `erp-demo` не доходит до
  подключения (software GL/вход) — это ограничение базы, не гейта.
