---
unit: worktree-test-python
gate: consilium
projection: environment
reviewer: projection-environment
date: 2026-12-21
spec: docs/plans/worktree-test-python.md
status: findings
---

# Проекция environment

## Маршрут

lead → projection-environment. Назначен `spawn_role` роль `critic`, слот
`pool`; провайдер, модель и уровень приходят из активной раскладки и в
отчёте не называются.

Прочитано целиком: `.agents/skills/critic/SKILL.md` (разделы «Члены»,
«Семя и фокусы»), `docs/plans/worktree-test-python.md`. Сверено с
репозиторием и хостом: `scripts/contour_paths.py`, `scripts/run_e2e.sh`,
`scripts/doctor.py`, `scripts/init_worktree.sh`,
`scripts/install_testpilot.sh`, `src/delivery/config.ts`,
`src/delivery/index.ts`, `tests/*`, `skills/1c-project-bootstrap`,
`skills/1c-test-contour`, `skills/1c-testpilot`,
`workflows/1c-e2e-*.dwf.ts`, `templates/contour.json`,
`docs/dsh-install.md`, `docs/reference/contour-components.md`,
`issues/03-worktree-test-python.md`, `package.json`, каталоги
`.dsh/1c` проектов парка. Спека и код не правились; отчёты других членов
и сводка председателя не читались.

## Проекция

Фокус: предположения о хосте, версиях, провайдерах, плагинах и путях
названы и проверяемы; чек-лист критика по этой проекции.

Проверено на хосте (2026-12-21, `/home/prog7/home/dev/personal/1C-DSH`,
пользователь `prog7`):

- **Хост и инструменты.** Linux, Node `v24.22.3`, pnpm `11.15.1`,
  системный Python `3.13.5`, git `2.47.3` (`git worktree` работает).
  `pnpm typecheck` — успешно; `pnpm test` — 26 файлов, 573 теста, зелёный;
  `python3 tests/test_contour_paths.py`, `tests/test_run_e2e.py`,
  `tests/test_run_e2e_sessions.py` — зелёные.
- **Интерпретатор.** `~/.local/venvs/1c-testpilot/bin/python` существует,
  это Python 3.13.5; импорты `pytest` 9.1.1, `onec_db`, `testpilot` есть.
  `~/.local/pipx/venvs/1c-testpilot/bin/python` отсутствует — каталога
  `~/.local/pipx` нет, а `scripts/install_testpilot.sh` создаёт только
  `~/.local/venvs/1c-testpilot`. `~/.local/bin/1c-testpilot` — симлинк на
  консольный скрипт venv с шебангом на этот venv. Проверенный механизм
  «выбранный Python + скрипт» работает: `venv/bin/python
  ~/.local/bin/1c-testpilot --help` → rc 0; системный `python3` на этом
  скрипте падает `ModuleNotFoundError: No module named '_cli'` (ожидаемо:
  критерий требует импорт `testpilot`), `onec_db`/`testpilot` в системном
  `python3` отсутствуют.
- **Пути проекта.** В проектах парка (`erp-mini`, `ut-10`, `erp-demo`)
  `.dsh/1c/contour.json` существует и **tracked**; ключ
  `1c.testpilot.python` уже записан абсолютным
  `/home/prog7/.local/venvs/1c-testpilot/bin/python`. `templates/contour.json`
  ключ пока не содержит. У `erp-mini` и `erp-demo` нет git remote; все
  деревья работают под HOME `prog7`.
- **Скрипты.** `scripts/run_e2e.sh`, `doctor.py`, `init_worktree.sh`,
  `install_testpilot.sh`, `contour_paths.py` существуют. Скрипты лежат в
  пакете контура (`$DSH_1C_ROOT/scripts`), проект их не вендорит; тесты
  `tests/test_run_e2e.py` копируют их в `.pkg/scripts` фикстуры.
- **Плагины и доставка.** `src/delivery/config.ts` строит строку
  `1c-testpilot` с `command` — скриптом testpilot; `src/delivery/index.ts`
  передаёт в доставку `home: homedir()` и `env: process.env`, а
  `DSH_1C_ROOT` публикует переменной промпта. Пакет в хосте грузится из
  `lib/` (`package.json:7`); его пересборка — `pnpm build`, правки
  подхватываются перезапуском хоста (`docs/dsh-install.md:37-38,50-51`).
  Upstream-плагин Unica и код testpilot спекой не правятся.
- **Переменные окружения.** `DSH_1C_ROOT` в окружении этой сессии задан.
  `TESTPILOT_PYTHON` и `DSH_1C_TESTPILOT` не заданы.
- **Носители из Г7.** `skills/1c-test-contour`, `skills/1c-unica-worktree`,
  `skills/1c-project-bootstrap`, `skills/1c-testpilot`,
  `workflows/1c-e2e-author.dwf.ts`, `workflows/1c-e2e-run.dwf.ts`,
  `templates/agents-section.md`, `docs/dsh-install.md`,
  `docs/reference/contour-components.md` существуют. `templates/contour.json`
  существует. Тесты `test_testpilot_python.py` ещё нет (новый по спеке),
  остальные названные тесты на месте.
- **Версии.** Минимальная версия Python/пакетов в спеке не названа; новый
  код — stdlib, установка testpilot закреплена в
  `scripts/install_testpilot.sh` (`v1.10.0`, `onec_db` `0.1.7`). На хосте
  условие импортов выполняется в venv.
- **Не проверялось.** Живой старт MCP и живой e2e на 1С-базе — вне юнита
  (по «Рамкам»); `pnpm build` и перезапуск хоста не выполнялись.

### Чек-лист по проекции

- **Покрытость.** Хост, основные пути, плагины и источники интерпретатора
  названы; не названы область действия переменных окружения между
  хост-процессом и оболочкой и допущение «один хост/пользователь» для
  абсолютного пути в коммитимом `contour.json`.
- **Связность.** Все названные в спеке пути существуют, кроме нового
  файла теста `tests/test_testpilot_python.py`; противоречий путей нет.
  `docs/reference/critic-corpus.md` и `docs/reference/method-phases.md` в
  спеке не упомянуты и для этой проекции не нужны.
- **Рёбра.** В проекции окружения блокирующих рёбер нет; порядок
  резолва и отказ проверяемы тестами; зависимость от более позднего
  результата отсутствует.
- **Демо-пути.** Детерминированные тесты на временных деревьях и
  фейковых интерпретаторах; реальные `git worktree` уже используются в
  `tests/test_init_worktree.py`, хост это поддерживает.
- **Честность критериев.** Доказательство Г7 не проверяет часть своего
  критерия; доказательства Г1 и Г2 не называют отдельные ветки (ENV-1,
  ENV-5).
- **Цена доказательства.** Названные команды дешёвые и доступны на хосте;
  сборка `lib/` и перезапуск хоста в доказательство не входят, живая
  проверка — вне рамок юнита.

## Находки

### ENV-1 — P2 — доказательство Г7 не ловит оставшийся жёсткий путь venv

- Проекция: environment
- Приоритет: P2
- Место: `docs/plans/worktree-test-python.md`, Г7 (строки 99–115,
  особенно «Доказательство» 111–115).
- Утверждение: «интерпретатор testpilot не задаётся в примерах как
  единственный стандартный venv, а берётся резолвером»; «`templates/contour.json`
  показывает ключ `1c.testpilot.python` (пусто — авто)».
- Доказательство: в перечисленных файлах сейчас есть вызовы по жёсткому
  пути venv: `skills/1c-test-contour/SKILL.md:70`
  (`~/.local/venvs/1c-testpilot/bin/python -c`),
  `workflows/1c-e2e-author.dwf.ts:71` и `workflows/1c-e2e-run.dwf.ts:115`
  (`$HOME/.local/venvs/1c-testpilot/bin/python`). Заявленный grep по
  `python -m pytest`/`python3 -m pytest` эти строки не находит — критерий
  можно отметить зелёным при оставшихся жёстких путях. `templates/contour.json`
  ключ `1c.testpilot.python` сейчас не содержит, и его наличие в
  доказательстве не проверяется.
- Что править: в доказательство Г7 добавить grep по
  `venvs/1c-testpilot/bin/python` (и `pipx/venvs/1c-testpilot/bin/python`)
  по перечисленным файлам с явным исключением для упоминаний каталога
  установки; добавить проверку ключа `1c.testpilot.python` в
  `templates/contour.json` (тестом или JSON-проверкой) либо перечислить
  разрешённые строки прямо в критерии.

### ENV-2 — P3 — форма печатаемой команды `run_e2e.sh` не названа, а скрипта в дереве нет

- Проекция: environment
- Приоритет: P3
- Место: `docs/plans/worktree-test-python.md`, «Цель» (строки 24–29),
  Г5 (83–91), Г6 (92–98).
- Утверждение: `doctor` и `init_worktree.sh` печатают «готовую команду
  прогона» / «готовую команду `run_e2e.sh`» для проверяемого дерева.
- Доказательство: в дереве проекта нет `scripts/run_e2e.sh` — скрипты
  контура лежат в пакете (`scripts/init_worktree.sh:38-40`:
  «контур живёт в пакете DSH на машине ($DSH_1C_ROOT)»;
  `tests/test_run_e2e.py:68-70` копирует скрипт в `.pkg/scripts`;
  канон вызывает `bash "$DSH_1C_ROOT/scripts/run_e2e.sh"`). Точная форма
  команды в критериях не названа, а `DSH_1C_ROOT` —
  переменная промпта доставки (`src/delivery/index.ts:155-156`), а не
  гарантированная переменная оболочки. Напечатанное `bash scripts/run_e2e.sh`
  из корня дерева не выполнится.
- Что править: назвать в Г5/Г6 и в доказательстве точную форму, например
  `cd <корень дерева> && bash "<корень пакета контура>/scripts/run_e2e.sh"
  [профиль]` (doctor и init подставляют свой каталог скриптов) либо
  `bash "$DSH_1C_ROOT/scripts/run_e2e.sh"` с явным требованием, что
  `DSH_1C_ROOT` задан в окружении агента; проверять эту строку в тесте.

### ENV-3 — P3 — переменные окружения видны хост-процессу и оболочке по-разному

- Проекция: environment
- Приоритет: P3
- Место: `docs/plans/worktree-test-python.md`, «Ограничения» (136–147),
  «Модель выбора интерпретатора» (200–213), Г2 (51–63).
- Утверждение: MCP testpilot и pytest используют один интерпретатор;
  источник 2 — `TESTPILOT_PYTHON`.
- Доказательство: доставка читает окружение хост-процесса DSH
  (`src/delivery/index.ts:188`: `env: process.env`), а `run_e2e.sh` —
  окружение своей оболочки (`scripts/run_e2e.sh:61`). Экспорт
  `TESTPILOT_PYTHON` в отдельном вызове агентской оболочки в хост-процесс
  не переносится, поэтому MCP и раннер выберут разные интерпретаторы;
  долговременный общий носитель — ключ `1c.testpilot.python` в
  `contour.json`. То же для `DSH_1C_TESTPILOT` (путь к скрипту testpilot):
  доставка и `doctor` читают его из разных окружений.
- Что править: назвать в «Ограничениях» область действия env: для
  MCP/доставки — окружение хост-процесса DSH (задаётся до запуска хоста),
  для `run_e2e.sh`/`doctor` — окружение их процесса; гарантия «один
  интерпретатор» держится на ключе `1c.testpilot.python`. Либо записать,
  что host-level значение env — обязательное условие гарантии.

### ENV-4 — P3 — допущение «один хост/пользователь» для абсолютного пути в коммитимом `contour.json` не названо

- Проекция: environment
- Приоритет: P3
- Место: `docs/plans/worktree-test-python.md`, «Ограничения» (136–140),
  Г1/Г4, Г7 (шаблон).
- Утверждение: `1c.testpilot.python` — путь к интерпретатору в коммитимом
  `contour.json`; ключ старше `TESTPILOT_PYTHON`; явно заданный
  несуществующий путь — отказ без перехода к следующему источнику.
- Доказательство: в `erp-mini` (а также `ut-10`, `erp-demo`)
  `1c.testpilot.python` записан абсолютным
  `/home/prog7/.local/venvs/1c-testpilot/bin/python`; файл tracked
  (`git ls-files .dsh/1c/contour.json`), в `.gitignore` проекта контурные
  строки — `contour.local.json`, `.dsh/1c/contour` и временный файл
  `contour.local.json.tmp`; сам `contour.json` не игнорируется. Remote
  у `erp-mini`/`erp-demo` нет, сессия идёт под HOME `/home/prog7`. В другом
  HOME/под другим пользователем резолвер откажет (громко, по спеке), а
  переопределить путь через `TESTPILOT_PYTHON` нельзя, пока ключ задан.
  Сейчас допущение выполнено, но в спеке не сформулировано.
- Что править: назвать в «Ограничениях», что абсолютный путь в коммитимом
  `contour.json` рассчитан на этот хост/пользователя и на другой машине
  правится в `contour.json`; либо в шаблоне и примерах писать `~/...` или
  относительный от корня путь.

### ENV-5 — P3 — доказательства Г1/Г2 не называют отдельные заявленные ветки

- Проекция: environment
- Приоритет: P3
- Место: `docs/plans/worktree-test-python.md`, Г1 (33–50, доказательство
  47–50), Г2 (51–63, доказательство 60–63).
- Утверждение: Г1 — явный путь «несуществующий/**неисполняемый**» даёт
  отказ; Г2 — при отсутствии всех источников строка `1c-testpilot`
  получает первый стандартный путь и не исчезает.
- Доказательство: в доказательстве Г1 перечислен «несуществующий явный
  путь», но не случай существующего файла без права исполнения; в
  доказательстве Г2 нет ветки «ни один источник не найден» — названы
  только приоритет ключа, env при отсутствии ключа, невалидный явный путь
  и форма команды «Python + скрипт». Эти ветки критериев остаются без
  названного теста.
- Что править: добавить в доказательства Г1 и Г2 случаи: явный путь
  существует, но не исполняется → отказ; ключа, env и обоих стандартных
  venv нет → строка `1c-testpilot` присутствует, `command` равен
  `$HOME/.local/venvs/1c-testpilot/bin/python`, `args` — путь к скрипту
  testpilot.
