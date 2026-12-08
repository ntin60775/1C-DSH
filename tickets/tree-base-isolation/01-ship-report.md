# Т1 «Идентичность факта: root дерева и реестр владельцев порта» — отчёт

- Ветка: `tbi-t1-fact-identity`, база `ecae756`, worktree
  `.agents/worktrees/tbi-t1-fact-identity`.
- Спека: `docs/plans/tree-base-isolation.md`, «Готово» 1.
- Коммиты: `69d7bc1` — первый проход; второй — правки ревью-панели
  (`fix(contour): T1 — правки ревью-панели`).
- Хост не перезапускался, реальные стенды/прокси/клиенты 1С не поднимались:
  все прогоны — на tmp-фикстурах и http-заглушке прокси.

## Что сделано (первый проход)

| Слой | Правка |
|---|---|
| `scripts/start_1c_db.sh` | при подъёме прокси атомарно (temp + `os.replace`) пишет в `contour.local.json` поле `1c_db.root` = realpath корня рядом с `url`/`desired_url`; пишет реестр `${DSH_1C_STATE_DIR:-~/.dsh/state/1c}/proxies/<port>.json` = `{root, treeKey, pid, url}`; снимает запись при остановке прокси |
| `src/tree.ts` (новый) | идентичность дерева: `treeIdentity` = realpath корня + `treeKey` = `sha1(root)` первые 8 + подпись «основное дерево»/«ворктри» через `isWorktree`; чтение реестра `readProxyOwner` |
| `src/delivery/config.ts` | `actualDbUrl` возвращает типизированный исход `own` / `foreign` / `no-fact` / `port-foreign`; `mcpRows` маппит исход в url как раньше |
| `scripts/contour_paths.py` | python-зеркало: `tree_key`, `proxy_owner`, `actual_db_url` с теми же исходами, `db_fact_url` |
| `scripts/db_status.py`, `scripts/run_e2e.sh` | читают верифицированный url (`own` → local, иначе желаемый) |
| `scripts/doctor.py` | только место вызова общего слоя; вердикты Т5 не трогались |
| тесты | `test_start_1c_db.py`, `test_contour_paths.py`, `unit/delivery.spec.ts`, новый `unit/tree.spec.ts`, `test_run_e2e.py` |

## Правки ревью-панели

### P1-1. `--stop` гасил чужой стенд на общем порту

**Что сделано.** В `start_1c_db.sh` добавлено доказательство владения портом
(`port_owned`): запись реестра `proxies/<port>.json` с `root == ROOT` и живым
pid **либо** pid владельца порта совпал с живым pid собственного pidfile.
- `stop_proxy`: владелец порта по `ss` гасится только при доказанном
  владении; иначе отказ «порт $PORT держит чужой стенд (дерево <root из
  реестра>) — не гашу». Посторонний процесс — прежняя ветка «не гашу».
  Свой pidfile по-прежнему гасится (это запись этого дерева), поэтому
  легаси-стенд со своим живым pidfile останавливается.
- Блок «pid в pidfile чиним по факту» (усыновление на старте) проверяет то же
  доказательство; при чужом стенде — `✗ … не переиспользую`, `exit 1` без
  записи чужого pid, local и реестра.
- Чтение конфига: `local` применяется, только если совпали `desired_url`
  **и** `root` = realpath этого дерева (то же правило, что в
  `contour_paths.actual_db_url`). Унаследованный/старый local без root
  порт больше не задаёт.

**Красные тесты до правки** (финальный набор на `69d7bc1`, 5 проверок):

```
 FAIL Т1: local чужого дерева не задаёт порт — желаемый из contour
 FAIL Т1: --stop в дереве B не гасит живой стенд дерева A
 FAIL Т1: отказ называет чужое дерево и не чинит реестр
 FAIL Т1: старт не усыновляет pid чужого стенда в свой pidfile
 FAIL Т1: старт назвал чужое дерево и отказал

  - … --stop в дереве B …: rc=0, out='• клиент 1С остановлен\n• прокси остановлен\n'
  - … не усыновляет pid …: pidfile='3141889\n' (pid чужого стенда)
```

### P1-2. Тесты гарда

Те же сценарии в `tests/test_start_1c_db.py`: стенд дерева A выглядит как
прокси тулкита (путь `onec_mcp_toolkit_proxy` в cmdline, иначе ss-ветка его
не видит); `--stop` дерева B не гасит A и называет его root; старт дерева E
при живом чужом стенде F и своём занятом pidfile не усыновляет pid и
отказывает. Свой стенд гасится штатно — прежние проверки Т6 зелёные.
**После правки:** 93 проверки, «все проверки прошли».

### P2-3. `run_e2e` уходил на url чужого стенда

**Что сделано.** При исходе `foreign`/`port-foreign` — `E2E_DB_FACT_FAIL` и
`exit 2` с причиной и деревом-владельцем; `own`/`no-fact` — как раньше.
Проверка стоит в ветке `--instance` (только там свип получает `--url`; в
моно url не передаётся).

**Красные тесты до правки** (2 проверки): «чужой root в local — exit 2, свип
не стартовал», «порт факта занят чужим деревом — exit 2, свип не стартовал»
— свип запускался и писал url. **После:** 18 проверок, зелёные.

### P2-4. Реестр без flock

**Что сделано.** Запись и снятие записи сериализованы `flock` на
`proxies/<port>.lock` (канон `update_registry` в `contour_paths.py`, режим
0600). Оба python-блока стартера (запись при подъёме, снятие в
`release_proxy_record`). Отдельного красного теста нет: это правило
сериализации, проверено полным прогоном стартера (93) и гонкой Т6
(«ровно один прокси, оба старта на нём»).

### P2-5. `release_proxy_record` глотал ошибки

**Что сделано.** Нечитаемый/битый файл — `WARN: <path>: не прочитан
(<причина>) — запись не снята`, файл не чинится; `unlink` обёрнут от
`OSError` с WARN; отсутствующий каталог реестра — штатный выход без WARN.
Traceback под `set -e` больше не валит `--stop`.

### P3-6…P3-11

| # | Правка |
|---|---|
| 6 | финальный newline в `src/tree.ts` и `tests/unit/tree.spec.ts` |
| 7 | `ownerAlive`: пустой stat — не жив (как python `_owner_alive`) |
| 8 | эффективный порт url: TS — 80/443 по протоколу, python `_url_port` — те же 80/443 (см. «Расхождения») |
| 9 | ярлыки `spec:`/`invariant:` с путём спеки и секцией — в `unit/delivery.spec.ts`, `unit/tree.spec.ts`, секциях Т1 `test_contour_paths.py` и `test_start_1c_db.py` |
| 10 | в `test_start_1c_db.py` перед `--stop` добавлена проверка «запись реестра своего порта существует» (removal больше не проходит вакуумно) |
| 11 | `~user` в `DSH_1C_STATE_DIR` не правился — граница в разделе «Границы» |

**Красные тесты P3-8:** TS `× actualDbUrl: … неявный порт url — эффективный
80` (1 failed до правки); python-зеркало `FAIL actual_db_url: неявный порт
url — эффективный 80` — красное на `69d7bc1` из-за отсутствия эффективного
порта в `_url_port`. **После:** оба зелёные (25 TS-тестов в двух файлах,
33 проверки зеркала).

## Красные прогоны ДО реализации (первый проход)

Тесты написаны первыми и прогнаны на базовом коде; финальный набор
дополнительно прогнан на `ecae756` в отдельном worktree.

### TS

```bash
pnpm vitest run tests/unit/delivery.spec.ts tests/unit/tree.spec.ts
```

```
FAIL tests/unit/tree.spec.ts [ tests/unit/tree.spec.ts ]
Error: Cannot find module '../../src/tree.js' imported from '.../tests/unit/tree.spec.ts'
AssertionError: expected 'http://127.0.0.1:6101/mcp' to match object { kind: 'own', …(2) }
Test Files  2 failed (2)
Tests  8 failed | 11 passed (19)
```

### Python-зеркало

```bash
python3 tests/test_contour_paths.py      # на ecae756
```

```
AttributeError: module 'contour_paths' has no attribute 'tree_key'
```

### Стартер

```bash
python3 tests/test_start_1c_db.py        # на ecae756
```

```
 FAIL Т1: local несёт root — realpath корня дерева
 FAIL Т1: реестр владельцев: root, treeKey, живой pid, url
 FAIL Т1: запись с мёртвым pid владельцем не считается
 FAIL Т1: старт дерева перезаписал владельца своего порта
провалено проверок: 4
  - …: root=None
  - …: реестр={}
  - …: owner='proxy_owner нет'
```

## Зелёные прогоны после (итог)

```bash
pnpm test            # Test Files 25 passed (25); Tests 462 passed (462)
pnpm typecheck       # rc=0

python3 tests/test_start_1c_db.py     # 93 проверки, зелёные
python3 tests/test_contour_paths.py   # 33 проверки, зелёные
python3 tests/test_run_e2e.py         # 18 проверок, зелёные
```

Полный python-набор: все файлы rc=0, кроме четырёх —
`test_fast_restart.py` (11), `test_multistand.py` (7),
`test_stale_lock_orphans.py` (3), `test_zombie_proxy.py` (6). У всех одна
причина: на хосте заняты все дисплеи 90–189 (100 чужих X-сокетов от
параллельной сессии), стартер отказывает «аренда дисплеев 90–189
исчерпана» — падает запуск клиента, а не проверяемая логика. Все четыре
красные и на базе `ecae756` (проверено прогоном каждого на базовом
worktree, счётчики выше).

### Прочитанные артефакты (конкретные значения)

Демо на tmp-фикстуре (`--proxy-only`, http-заглушка):

```
start rc = 0
local.1c_db = {"url": "http://127.0.0.1:54189/mcp",
               "desired_url": "http://127.0.0.1:54189/mcp",
               "root": "/tmp/t1-demo-7ocnrzlf/tree"}
registry = {"root": "/tmp/t1-demo-7ocnrzlf/tree",
            "treeKey": "e5913ef5", "pid": 3142580,
            "url": "http://127.0.0.1:54189/mcp"}
expected root = /tmp/t1-demo-7ocnrzlf/tree
expected treeKey = sha1(realpath)[:8] = e5913ef5
root matches: True | treeKey matches: True | pid alive: True
stop-proxy rc = 0 | registry exists: False | local kept: True
```

Четыре исхода зеркала на tmp-фикстуре:

```
own           → {"kind": "own", "url": "http://127.0.0.1:6101/mcp", "desired": "http://127.0.0.1:6100/mcp"}
foreign       → {"kind": "foreign", "owner": "/tmp/…/other", "desired": "http://127.0.0.1:6100/mcp"}
no-fact       → {"kind": "no-fact", "desired": "http://127.0.0.1:6100/mcp"}
port-foreign  → {"kind": "port-foreign", "owner": "/tmp/…/other", "desired": "http://127.0.0.1:6100/mcp"}
dead owner    → {"kind": "own", "url": "http://127.0.0.1:6101/mcp", "desired": "…"}
treeKey(tree) = 465750e6 | sha1(realpath)[:8] = 465750e6
```

## Расхождения ожидание/факт

- **`HASH` стартера уже realpath.** `ROOT` приводится через
  `cd "$ROOT" && pwd -P`, `HASH` = `sha1($ROOT)[:8]`; `treeKey` пишется тем
  же `$HASH`, что и pid-файл прокси.
- **Порядок исходов.** Чужой `root` факта проверяется раньше владельца
  порта: иначе копия local в ворктри при живом стенде основного дерева
  дала бы `port-foreign`, а демо-путь тикета ждёт `foreign`. `port-foreign`
  проверяет порт факта, при отсутствии факта — желаемый порт.
- **Устаревший факт.** local с нашим root, но разошедшимся `desired_url` —
  `no-fact` (факт недействителен, монтаж по желаемому).
- **Отказ старта при чужом стенде.** Усыновление не просто пропускается:
  старт завершается `exit 1` до записи local/реестра — иначе он записал бы
  чужой порт как своё владение. Это шире буквы «не усыновляй» и уже
  «отказа», названного в ревью.
- **Эффективный порт.** Ревью предполагало, что `urlsplit(...).port` в
  python отдаёт 80; фактически он отдаёт `None`. Чтобы реестр читался
  одинаково, эффективные 80/443 добавлены **в обе стороны**: TS `urlPort`
  и python `_url_port`.
- **`run_e2e`.** Отказ `foreign`/`port-foreign` стоит только в ветке
  `--instance`: в моно-режиме свип не получает `--url` и монтировать
  чужой стенд нечему. Для инстансов отказ до прогона.
- **`doctor.py`.** Тронуто только место вызова (`db_fact_url` +
  обязательный `root`), вердикты Т5 не добавлялись; `test_doctor.py` зелёный.
- **flock.** Файл `<port>.lock` остаётся после снятия записи — как
  `projects.json.lock` у канона; сам реестр подменяется rename'ом.

## Границы и пробелы

- **`~user` в `DSH_1C_STATE_DIR`.** Bash-стартер и `state.ts` раскрывают
  только `~`/`~/…`; python `state_root` использует `expanduser()` и
  понимает `~user`. Расхождение существовало до тикета, здесь не правилось
  (решение оркестратора — отдельная ишью). Практический путь — `DSH_1C_STATE_DIR`
  без `~user`.
- Реестр и `root` пишутся только в proxy-режиме (Linux); embedded
  (macOS/Windows) — поведение прежнее. Чтение реестра в TS опирается на
  `/proc/<pid>/stat`; вне Linux запись не создаётся.
- Владение портом — по pid из pid-файла/реестра. Переиспользование pid
  после перезагрузки машины теоретически может выдать мёртвое дерево за
  живое; в юните не решается.
- `--stop` факт в `contour.local.json` не стирает; проверка «порт свободен»
  остаётся на доставке (Т3).
- Живая приёмка на двух деревьях (п. 8 спеки) не проводилась: хост не
  перезапускался, реальные стенды не поднимались.
- Четыре python-файла красные из-за исчерпания дисплеев 90–189 параллельной
  сессией (проверено: красные и на базе `ecae756`); к диффу не относятся.
- `init_worktree.sh` (Т2), правило контура (Т4), вердикты doctor (Т5),
  скиллы/доки канона (Т6) не трогались.

## Проверки перед коммитом

- `pnpm install` — выполнен в worktree.
- `pnpm test`, `pnpm typecheck` — зелёные (462 теста, 25 файлов).
- python-набор — см. выше; 4 файла красные и на базе (окружение дисплеев).
- `python3 scripts/lint_skill_frontmatter.py` — 19 скиллов/команд без
  замечаний; `.agents/skills` — 11 без замечаний.
- Hygiene-греп по AGENTS.md с PAT из
  `/home/prog7/home/dev/personal/1C-DSH/.forbidden-names.txt` — чисто.
- `python3 .agents/skills/kb-search/gitmark.py lint --strict` — чисто
  (232 файла).