# Юнит «Unica 0.17 — upstream-плагин единственный владелец»

Спека и приёмка — issue #18 (`ntin60775/1C-DSH`): цель, работы 1–6,
критерии. Здесь — запись прохода ship.

## Демо-путь

`python3 scripts/unica_ping.py --profile <профиль> --json` поднимает
bootstrap бандла, отдаёт 11 глаголов и версию из `unica.yaml`; доставка
больше не несёт `mcp-unica`, скиллов Юники с машины нет — 50 скиллов едут
из бандла профиля.

## Что делается

- `unica.yaml` — пины 0.17.0/0.4.7/0.19.2; установщики сняты;
- доставка: без строки `mcp-unica`, без `ZCODE_PROJECT_DIR` и кэша Юники,
  без корня `~/.local/share/unica/skills`; `1c-testpilot`/`1c-db`/`1c-kd`
  на месте;
- `scripts/unica_bundle.py` — раскладка бандла профиля;
- `scripts/unica_ping.py` — bootstrap бандла, 11 глаголов, `--profile`;
- `scripts/doctor.py` — манифест бандла ↔ `unica.yaml`, скиллы бандла,
  кэш `$DSH_HOME/unica/runtimes`, без проверок лаунчера и старой установки;
- канон: `docs/UNICA.md`, `docs/dsh-install.md`, `docs/reference/
  contour-components.md`, `README.md`, `AGENTS.md`, `docs/ops/unica-watch.md`;
- скиллы: `1c-unica-artifacts`, `1c-unica-worktree`, `1c-project-bootstrap`;
- тесты: юниты доставки, python-набор (ping, doctor, versions), векторы.

## Критерии (из #18)

Зелёные `pnpm test`, `pnpm typecheck`, python-набор; doctor на пилоте
exit 0; в сессии 11 инструментов `mcp__unica__*` и один процесс; старых
путей и установщиков нет; grep снятых токенов по поставляемому слою пуст.

## Границы

- Живая установка бандла в профиль и смоук в сессии требуют рестарта
  DSH — вне автоматического прохода; проверка `doctor --profile` и
  `unica_ping` идёт по установленному бандлу.
- Парк профилей — отдельная задача.

## Пробел входа

Гейт проекций для юнита не проводился: спека — issue #18 (внешний
трекер), запись проекционной валидации в этой папке отсутствует. Названо
пробелом, а не пропущено молча.
## Доказательства прохода

- Краснота на базе 95dce68: новые TS-тесты доставки — 10 из 28 красные по
  правильной причине (`unica` вместо `1c-testpilot`, 4 MCP вместо 3, лишний
  корень скиллов); python-тесты падают `ModuleNotFoundError: unica_bundle`
  (модуль — часть юнита). Мутации фикстур (argv bootstrap, платформа)
  проверены отдельно: юнит-набор их ловит после усиления фикстур.
- `pnpm test` — 387/387, 23 файла; `pnpm typecheck` — чисто.
- python-набор `tests/test_*.py` — все зелёные (doctor, ping, versions,
  скиллы, KB-линт).
- Живая проба на изолированном `DSH_HOME=/tmp/dsh-probe-18` с реальным
  бандлом `@ingvarconsulting/unica` 0.17.0: `unica_ping.py --profile web`
  → `{"code":0,"version":"0.17.0","verbs":[11]}`; bootstrap скачал
  рантаймы в `$DSH_HOME/unica/runtimes` (59 МБ); `doctor.py --profile web`
  по разделу mcp: «скиллы Unica в бандле: 50», «кэш рантаймов»,
  «MCP unica жив: unica 0.17.0 жив: 11 глаголов».
- `gitmark lint --strict` — 0 ERR; `lint_skill_frontmatter.py` — 18 без
  замечаний; запрещённые имена — чисто.
- Снятые токены (`install_unica_*`, `~/.local/share/unica`,
  `~/.local/bin/unica`, `UNICA_LAUNCHER`, `ZCODE_PROJECT_DIR`) по
  поставляемому слою — grep пуст.

## Смоук после рестарта (30.11)

- Сессия в `erp-demo`: 11 инструментов `mcp__unica__*`, `unica.view {}`
  отдал 5 source-set'ов без ошибки; `workspaceRoot` — корень проекта,
  `workspaceRootOrigin` — канал `requestMetadata`/`pro.ingvar/
  unica-dsh-workspace` (per-call мета плагина).
- Скиллы: `1c-contour` из пакета контура и `unica-dev` из бандла плагина
  видны в одной сессии.
- Процессы: демон 0.17 и его дочерний MCP-сервер, оба из
  `$DSH_HOME/unica/runtimes`; из `~/.local/share/unica` — ничего.
- Глобальная установка снята: `~/.local/bin/unica` и
  `~/.local/share/unica` (224 МБ) удалены после смоука, старый демон 0.16
  остановлен.
- `/1c-doctor` на `erp-demo`: Unica зелёная (бандл, 50 скиллов, кэш,
  ping 11 глаголов); единственный WARN — `mcp.db-down` (стенд не поднят).

## Пробелы

- Отказ `right.add` на перечислении живьём не проверялся: нужен проект с
  расширением и правами перечисления; фикс #3399 в теге подтверждён
  предковостью merge-коммита.
- Панель живых гейтов в смоуке не дёргалась (сессия читала проект);
  гейты не менялись, их векторы зелёные.
