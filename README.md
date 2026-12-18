# 1C-DSH

Контур 1С-разработки в DeepSeek Harness (DSH): нативный Host-плагин
`dsh-1c-contour` — гейты правки исходников и доставка контура (скиллы,
команды, MCP) в сессии 1С-проекта поверх любого пресета. Репозиторий создан копией `1c-zcode` с историей; ZCode-слой
снят юнитом `dsh-contour` (спека —
[docs/plans/dsh-contour.md](docs/plans/dsh-contour.md)).

Контур работает вместе с Unica 0.15+ (мягкая зависимость: каналы и
переключение — [docs/UNICA.md](docs/UNICA.md)) и тест-контуром
1c-testpilot + 1c-mcp-toolkit (объявляются на уровне проекта).

## Установка с нуля

Подробная процедура — [docs/dsh-install.md](docs/dsh-install.md). Коротко:

1. **Требования.** DSH 0.3.0-rc.2+, Node.js и pnpm, python3 (stdlib),
   Unica — бандлом upstream-плагина в профиль DSH (версии —
   `unica.yaml`, [docs/UNICA.md](docs/UNICA.md)).
   Тест-контур: `scripts/install_testpilot.sh` и
   `scripts/install_1c_mcp_proxy.sh`; HTML-поля testpilot требуют
   `Testpilot.epf` из релиза testpilot и `TC1C_CODE_EPF` в окружении
   запуска DSH — [docs/dsh-install.md](docs/dsh-install.md).
2. **Сборка.** `pnpm install && pnpm build` — TypeScript собирается в
   `lib/`; в поставку идут `lib/`, скиллы, команды, патч, локаль и иконка.
3. **Bundle.** Плагин-менеджер DSH ставит пакет `dsh-1c-contour` в профиль:
   локальным path из этого репо или `git+https`. Патч бандла
   (`cordis.patch.yml`) добавляет одну хост-строку `1c-contour`: гейты и
   доставка одним плагином. Отдельного пресета контура нет, умолчание
   профиля не меняется.
4. **Доставка.** Включается сама, когда каталог сессии резолвится в проект
   1С, поверх любого пресета (standard, ролевой, любой). Вне 1С-проекта
   гейты молчат, скиллов и MCP контура нет.
5. **Проект.** Новый проект оснастить `/1c-bootstrap` (профили,
   contour.json, секция AGENTS.md). Проверить установку:
   `python3 scripts/doctor.py <проект>` — семь разделов, `--json` для
   машинной проверки. Парк переведён на `.dsh/1c` (Т10); состояние
   каждого проекта — в реестре `projects.json` корня состояния.
6. **Перезапуск хоста.** «Остановка» → «Запуск»: плагин подхватывается
   новым поколением модулей. Сессии, записанные под снятым пресетом `1c`,
   переводит `scripts/migrate_preset_sessions.py` (при остановленном хосте).

После установки в сессии 1С-проекта: 13 гейтов, 16 скиллов контура,
3 команды (`/1c-doctor`, `/1c-test`, `/1c-bootstrap`)
и MCP `1c-testpilot`, `1c-db` (+ инстансы), `1c-kd`. Инструменты Unica и
её 50 скиллов поднимает upstream-плагин в профиле DSH (docs/UNICA.md).

## Состав

| Путь | Что |
|---|---|
| `src/` | нативный плагин на TypeScript: адаптер событий (`index.ts`), контракт гейта (`contract.ts`), 13 гейтов (`gates/`), доставка (`delivery/`), раскладка (`paths.ts`), замки (`lock.ts`), состояние (`state.ts`, `session.ts`); сборка `tsc` → `lib/` |
| `skills/` | 16 скиллов контура: `1c-contour` (карта контура, приоритеты качества), `1c-bsp-api` (API БСП из индекса Unica), `1c-bsl-review-standards`, `1c-test-contour`, `1c-testpilot`, `1c-db-data`, `1c-ibsrv-publish`, `1c-ibcmd-delivery`, `1c-kd-rules` + `kd2-rules-build` / `kd2-exchange-pitfalls` / `kd3-rules` (правила обмена КД — [docs/KD-RULES.md](docs/KD-RULES.md)), `1c-unica-worktree` / `1c-unica-artifacts`, `1c-project-bootstrap`, `1c-project-layout` |
| `commands/` | `/1c-doctor`, `/1c-test`, `/1c-bootstrap` |
| `workflows/` | `1c-e2e-author` (агент пишет e2e-тест), `1c-e2e-run` (прогон pytest без модели + ЖР-сверка и приёмка-кодом) |
| `scripts/` | `doctor.py` (проверка установки и проекта), `unica_bundle.py` (раскладка бандла Unica), `contour_paths.py` (таблица раскладок, разбор инстансов, реестр), `ib_lock.py` (замки python/bash-скриптов), `db_status.py` (сборка состояния стенда 1c-db: процессы с базой, владелец порта, лок `1Cv8.1CL`, stand-замок — зовут `start_1c_db.sh --status` и плагин `onec_db` при таймауте канала), `lint_skill_frontmatter.py`, стартеры стенда и публикация (`start_1c_db.sh`, `publish_ib.sh`, `run_e2e.sh`, `e2e_sweep.py`), `bsl_review_join.py`, `install_kd_rules.sh` + `start_kd_rules.sh` (станция `1c-kd`), `kd_register_project.py`, `unica_ping.py` |
| `tests/` | vitest: юниты (`unit/`), паритет по векторам (`parity/`, `vectors/` — 13 гейтов, оракул без python); python-набор скриптов (`test_*.py`) |
| `vendor/` | `kd-rules-mcp` — вендор-копия апстрима (MIT), источник станции `1c-kd`; правки запрещены, синк по [UPSTREAM.md](vendor/kd-rules-mcp/UPSTREAM.md) |
| `templates/` | contour.json, profiles.example.yaml, db-instances.example.yaml, agents-section.md (секция AGENTS.md проекта) |
| `docs/` | KB контура: [индекс](docs/README.md), установка, гейты, каноны текстов |
| `.agents/skills/` | процессные скиллы OntoShip (ship, critic, grilling, kb-*, to-tickets, init, testing, onto-doc, pack, deliver) и реестр ролей `.agents/config.toml` |

## Гейты

Тринадцать гейтов живут на событиях DSH `agent/created`,
`tools/pre-execute`, `tools/post-execute`, `tools/result`; решение — чистая
функция над вызовом инструмента, регрессия — машиночитаемые векторы
`tests/vectors/`. Состав, решения и входы — [docs/dsh-gates.md](docs/dsh-gates.md).

## Проверить без 1С

Гейты и скрипты проверяются без платформы и базы:

```bash
pnpm install
pnpm test        # vitest: юниты + паритет по векторам
pnpm typecheck
for t in tests/test_*.py; do python3 "$t"; done   # скрипты контура
python3 scripts/lint_skill_frontmatter.py         # скиллы под слоты DSH
python3 .agents/skills/kb-search/gitmark.py lint --strict   # KB
```

## Раскладка и состояние

Канон раскладки — `.dsh/1c/` для всех входов гейтов; плагин читает
`.dsh/1c`, затем промежуточную `.dsh/` (одна таблица `LAYOUT_DIRS`).
Состояние — `${DSH_1C_STATE_DIR:-~/.dsh/state/1c}`; реестр проектов
парка — `projects.json` в корне состояния (путь, раскладка, версия
контура на момент перевода, дата, результат doctor). Legacy-раскладки
ZCode и переменная состояния сняты в Т10 после перевода парка;
мигратор и команда `/1c-migrate` удалены вместе с ними. Omp-наследие
переводится вручную по канону `1c-test-contour`.

## Соседи

- `1c-omp` — донор исходного порта (история переноса —
  [docs/migration-map.md](docs/migration-map.md)); в DSH-контуре не участвует.
- `1c-bsl-code-style` — пак стиля BSL (приоритет 1 над стандартами и
  стат-анализом), отдельный репо, вендорится в проект.
- `1c-ssl-skills` (зеркало `brake71/1c-ssl-skills`, MIT) — архивный скилл
  `bsp` с публичным API БСП; выведен из контура, снимок — тег `v0.18.1`,
  путь `~/home/dev/personal/1c-ssl-skills`. Факты API БСП дают индекс Unica
  и скилл `1c-bsp-api`.
- `kd-rules-mcp` ([egordoronchenko/kd-rules-mcp](https://github.com/egordoronchenko/kd-rules-mcp),
  MIT) — вендорится в `vendor/`, ставится станцией на машину (MCP `1c-kd`,
  [docs/KD-RULES.md](docs/KD-RULES.md)).
- Unica — внешний плагин `@ingvarconsulting/unica`: бандл в профиль DSH
  держит инструменты, 50 скиллов и рантайм ([docs/UNICA.md](docs/UNICA.md)).

## Лицензия

MIT — см. [LICENSE](LICENSE).
