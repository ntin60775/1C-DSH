# Юнит bsp-api-index — нарезка

Спека: [docs/plans/bsp-api-index.md](../../docs/plans/bsp-api-index.md) (редакция 3).
Гейт проекций: [00-projection-report.md](00-projection-report.md).

## Тикеты

| # | Тикет | Блокер | Демо |
|---|---|---|---|
| 1 | [01-skill.md](01-skill.md) — скилл `1c-bsp-api` на данных Юники | нет | вопрос о сигнатуре в `erp-main` → `public`, в `erp-demo` → `deprecated` |
| 2 | [02-canon-counters.md](02-canon-counters.md) — маршруты, 16-й скилл, doctor | Т1 | БСП-вопрос уходит в новый скилл, doctor без `project.bsp-missing` |
| 3 | [03-park-removal.md](03-park-removal.md) — снятие пака из 8 проектов | Т2 | в `erp-main` нет скилла `bsp`, секция AGENTS.md из шаблона |
| 4 | [04-docs-tail.md](04-docs-tail.md) — доки и хвосты | Т1, Т3 | `continue.md` не велит re-vendor, grep чист |

## Самопроверка нарезки

| Пункт «Готово» спеки | Тикет |
|---|---|
| `unica.view` отдаёт `area`/`signature`, скилл предписывает путь | Т1 |
| Версия БСП из выгрузки проекта | Т1 |
| Без Юники — «фактов нет» | Т1 |
| В каноне нет маршрутов на пак, `base-common.md`, `bsp_api.py` | Т2 |
| 16-й скилл учтён в тестах, doctor и доках | Т2 |
| Doctor без `project.bsp-missing` | Т2 |
| Парк без пака, секция из шаблона, реестр чист | Т3 |
| `continue.md` без re-vendor, архив и карта потерь | Т4 (карта — Т1) |
| Прогоны: `pnpm test`, typecheck, python, линт, forbidden, KB | Т1–Т4 |

Рёбра: Т1 → Т2 → Т3; Т1 и Т3 → Т4. Демо-путь есть у каждого тикета.
Критерии приёмки падают на базовом коммите: скилла нет, маршруты ведут на
пак, doctor знает `bsp-missing`, пак лежит в 8 проектах, `continue.md`
держит re-vendor.

Пробел: живая проба Т1 зависит от профиля Юники 0.17.0 на машине; в среде
без бандла срез доказывается только тестами и grep — это названный предел,
не молчаливый пропуск.
## Ревью-панель (07.12)

Один прогон, четыре роли ядра (`reviewer-spec`, `reviewer-tests`,
`reviewer-code`, `reviewer-kb`) на `qwen-token-plan-max/qwen4-max`, medium;
роли паков не запускались — `.agents/packs/` пуст (паков нет).

Сводка: 4 вердикта «принять с находками», 17 находок, 7 групп дублей
(счёт 16 против Т5, `updated` во фронтматтере, unica-раздел, якорь Т5) —
после дедупа 10 уникальных. P1 нет.

| Находка | Приоритет | Исход |
|---|---|---|
| `src/delivery/index.ts:11` — «15 контурных скиллов» в докстринге | P2 | правка: 16 |
| `skills/1c-project-bootstrap` — unica названа разделом project | P2 | правка: раздел mcp |
| `tests/unit/delivery-corpus.spec.ts:4` — якорь «16» на Т5 | P2 | правка: якорь на bsp-api-index, Т5 процитирован как 15 |
| `tests/test_doctor.py:16` — инвариант без пути к спеке | P2 | правка: инвариант переформулирован |
| `docs/dsh-install.md`, `docs/UNICA.md`, `contour-components.md` — `updated` не поднят | P2 | правка: 2026-12-07 |
| `skills/1c-bsp-api/references/version.md:20` — диапазон `Body#L…` не подтверждён | P2 | правка: пример убран |
| `skills/1c-bsp-api/SKILL.md:93` — «расширения не индексируются» ложно | P2 | правка: правило «проверь наборы расширений»; проба `РХ_Адаптация` |
| `scripts/doctor.py:75` — «16 скиллов Т5» | P2 | правка: источник — bsp-api-index |
| `skills/1c-bsp-api/SKILL.md:26` — `declarationLine`/`buildingIndex` вне проб | P3 | `buildingIndex` убран; `declarationLine` подтверждён пробой |
| `tests/unit/delivery.spec.ts:6` — счёт 16 приписан issue #18 | P3 | правка: отдельная spec-строка |
| `tests/test_doctor.py:681` — избыточное условие | P3 | правка: одно условие |
| `tickets/01-skill.md:86` — «сигнатур нет» без критерия | P3 | правка: grep-критерий добавлен |
| `tickets/02-canon-counters.md:88` — носители grep не перечислены | P3 | правка: список носителей |
| `loss-map.md:34` — сводка потерь без сценариев update.md | P3 | снято: строка `update.md` уже называет «сценарии теряются» |
| `docs/plans/bsp-api-index.md:51` — шкала `area` из четырёх | P3 | правка: «Уточнения по живым пробам» в спеке |
| нет финального перевода строки в файлах скилла | P3 | правка: переводы строк добавлены |
| `tests/test_doctor.py:16` — хроника в инварианте | P3 | правка: инвариант без хроники |

Открытых зацепок нет.
