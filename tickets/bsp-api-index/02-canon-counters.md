# Т2 «Канон, счётчики, doctor»

Оценка: ~2–3 ч. Блокер: Т1.

## Зачем

Новый скилл бесполезен, пока канон отправляет к выведенному паку:
`1c-contour`, `1c-bsl-review-standards` и секция AGENTS.md зовут «скилл
`bsp` (БСП 3.1.11)» и `base-common.md`. Плюс 16-й скилл ломает жёсткие
счётчики 15 и doctor-код `project.bsp-missing`.

## Что делается

- `skills/1c-contour/SKILL.md`: строка маршрутизации БСП → `1c-bsp-api`
  (сигнатура/`area`/версия через `view`), ветка «ошибка у поля с `Отказ`» →
  рецепт скилла; ссылки на `bsp_api.py` и `base-common.md` убраны.
- `skills/1c-bsl-review-standards/SKILL.md`: раздел «Границы» → новый скилл.
- `templates/agents-section.md`: строка про БСП → `1c-bsp-api`.
- `src/delivery/config.ts`: комментарий «проектные паки (стиль, bsp)» →
  только стиль.
- `scripts/doctor.py`: `CONTOUR_SKILLS` += `1c-bsp-api`; проверка
  `check_bsp`/`project.bsp-missing` снимается; докстринг «15 контурных
  скиллов» → 16.
- `tests/unit/delivery-corpus.spec.ts`, `tests/test_doctor.py`: счёт 16,
  проверка отсутствия `project.bsp-missing`.
- `docs/dsh-install.md`, `docs/UNICA.md`, `commands/1c-doctor.md`,
  `README.md`, `docs/reference/contour-components.md`: счётчики и таблица
  скриптов без `bsp`-пака.
- Grep-критерий: паттерны `скилл bsp`, `БСП 3\.1\.11`, `base-common`,
  `bsp_api\.py`; белый список — `kd2-rules-build/references/bsp-versions.md`;
  исключения — архивные `OPEN-GAPS.md`, `migration-map.md`, `plans/`.

## Демо-путь

В сессии `erp-main` вопрос о сигнатуре метода БСП → маршрут канона ведёт в
`1c-bsp-api`; `python3 scripts/doctor.py . --json` показывает 16 скиллов,
без `project.bsp-missing`.

## Критерии приёмки (падают на базовом коммите)

1. `scripts/doctor.py --json` в проекте: `skills.found == 16`, кода
   `project.bsp-missing` нет; на базе — 15 и код есть.
2. `pnpm test` и `python3 tests/test_doctor.py`: зелёные; на базе тест
   счётчика 16 падает.
3. `grep -rnE "скилл \`bsp\`|БСП 3\.1\.11|base-common|bsp_api\.py"`
   по списку носителей — только белый список; на базе — маршруты живы.
4. `pnpm typecheck` — зелёный.

## Границы

- Скилл — Т1; парк — Т3; доки-хвосты и `continue.md` — Т4.
- Текст `1c-contour-deploy` (соседний репо) не правится.

## Блокеры

Т1.
## Отчёт

### Что сделано

- Маршруты БСП переведены на `1c-bsp-api`: `1c-contour`,
  `1c-bsl-review-standards`, `templates/agents-section.md`.
- `1c-project-bootstrap`: раздел «Вендоренные паки (стиль и БСП)» →
  «Вендоренный пак стиля»; вендоринг пака БСП и `bsp_api.py` убраны, doctor
  проверяет канал Юники.
- `src/delivery/config.ts`: комментарий про паки — только стиль.
- `scripts/doctor.py`: `CONTOUR_SKILLS` + `1c-bsp-api` (16), `check_bsp` и
  код `project.bsp-missing` удалены, докстринги 15 → 16.
- `tests/unit/delivery-corpus.spec.ts` — 16; `tests/unit/delivery.spec.ts` и
  `no-agents-packs.spec.ts` — комментарии; `tests/test_doctor.py` — счёт 16,
  заглушка скилла bsp убрана, вместо проверки `project.bsp-missing` —
  инвариант «кода нет».
- Счётчики и упоминания: `docs/dsh-install.md`, `docs/UNICA.md`,
  `commands/1c-doctor.md`, `README.md`, `docs/reference/contour-components.md`
  (таблица скиллов, строка пака — архивная).

### Критерии приёмки

1. `scripts/doctor.py --json` в проекте (фикстура `tests/test_doctor.py`,
   пакет — этот репозиторий): `skills.found == 16`,
   `skills.expected == 16`; кода `project.bsp-missing` нет —
   `OK  --json: скиллов 16 из 16`, `OK  doctor не знает project.bsp-missing`.
   На живой установке профиля счёт станет 16 после мержа и обновления
   бандла: сейчас `~/.dsh/profiles/web/node_modules/dsh-1c-contour` —
   ссылка на основной чекаут.
2. `pnpm test` — 24 файла, 450 тестов, все зелёные; `python3
   tests/test_doctor.py` — «все проверки прошли».
3. `grep -rnE "скилл \`bsp\`|БСП 3\.1\.11|base-common|bsp_api\.py"` по
   носителям — `skills commands templates src tests docs scripts workflows
   README.md AGENTS.md locale package.json` (исключения — `docs/plans/`,
   архивные `ops/`-снимки) — пусто, кроме строки карты потерь
   `skills/1c-bsp-api/references/loss-map.md` (архивный перечень выведенных
   референсов; маршрута нет). Белый список `kd2-rules-build/references/bsp-versions.md`
   не понадобился — совпадений нет.
4. `pnpm typecheck` — зелёный.

### Проверки dev/prod

- dev: `pnpm test`, `pnpm typecheck`, весь python-набор `tests/test_*.py` —
  зелёные (лог: 34 файла).
- prod: не применимо — изменение поставляемого слоя, живой контур проверяется
  доставкой после мержа; проверка `doctor` на проекте — после обновления
  бандла.

### Отклонения

- Критерий 3 против карты потерь — то же расхождение, что в Т1: карта
  обязана перечислить выведенные референсы, поэтому единственное совпадение
  `base-common.md` живёт в `loss-map.md` и помечено как выведенный.
