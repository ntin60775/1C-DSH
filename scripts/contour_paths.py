#!/usr/bin/env python3
"""contour_paths.py — раскладка проекта контура, чтение входов, реестр.

Python-сторона таблицы раскладок: порядок каталогов повторяет
`src/paths.ts` — канон `.dsh/1c` и промежуточная `.dsh`; legacy-раскладки
ZCode сняты после перевода парка (Т10). Разбор `db-instances.yaml` живёт
здесь (`parse_instances_at`): модуль самодостаточен (только stdlib),
скрипты контура работают из пакета (`$DSH_1C_ROOT/scripts`), проект их
не вендорит. Правило контура (`contour_of`) берёт строку подключения из
`ib_lock`; импорт локальный, чтобы модуль можно было копировать один
(publish_ib/run_e2e копируют только этот файл).

Корень состояния и реестр проектов — здесь же: их пишут doctor и
оператор, порядок переменных повторяет `src/state.ts`. Запись реестра
атомарна и сериализована flock'ом на отдельном lock-файле (сам реестр
подменяется rename'ом). Рядом — реестр владельцев порта
`proxies/<port>.json`: его пишет стартер, читают доставка и диагностика.
`ib_lock.py` корень состояния считает сам: он живёт рядом со стартером
без этого модуля.

Чтение файлов — явный вызов на входе; побочный эффект — только
`update_registry`.
"""
import fcntl
import hashlib
import json
import os
import re
import urllib.parse
from pathlib import Path

# Порядок приоритета совпадает с `LAYOUT_DIRS` в `src/paths.ts`.
LAYOUT_DIRS = (".dsh/1c", ".dsh")

# Файлы, где legacy-ключ `contour:` читается при отсутствии маркера, и сам
# ключ: зеркало `LEGACY_CONTOUR_FILES` / `CONTOUR_KEY_RE` в src/gates/mcp.ts.
LEGACY_CONTOUR_FILES = ("v8project.local.yaml", "v8project.test.local.yaml",
                        "v8project.yaml")
CONTOUR_KEY_RE = re.compile(r"^\s*contour\s*:\s*['\"]?([A-Za-zА-Яа-я]+)", re.M)

# Все проектные входы контура — состав из Т6 плюс маркер контура (Т8).
# Пути относительны каталогу раскладки, поэтому чтение одно на обе раскладки.
INPUTS = (
	"contour",
	"contour.json",
	"contour.local.json",
	"db-instances.yaml",
	"templates/agents-section.md",
	"unica-gate-escalations.txt",
	"bsl-module-gate-escalations.txt",
	"mcp-write-allow.txt",
	"standards-exceptions.yaml",
	"testpilot/profiles.yaml",
	"skills/1c-bsl-code-style/scripts/bsl_style_check.py",
)

DEFAULT_DB_URL = "http://127.0.0.1:6003/mcp"
DEFAULT_KD_URL = "http://127.0.0.1:8060/mcp"

# Маркеры корня проекта 1С — зеркало `PROJECT_MARKERS` (src/paths.ts).
PROJECT_MARKERS = ("v8project.yaml", "v8project.local.yaml",
                   "v8project.test.local.yaml")

REGISTRY = "projects.json"
REGISTRY_VERSION = 1
# Реестр владельцев порта: <state>/proxies/<port>.json, пишет стартер.
PROXIES = "proxies"


def state_root():
	"""Корень состояния контура и источник: env, умолчание.

	Порядок повторяет `src/state.ts`: `DSH_1C_STATE_DIR`, затем
	`~/.dsh/state/1c`. Путь переменной уже называет корень контура;
	`DSH_HOME` подменяет профили, не состояние. Раскрываются только `~`
	и `~/`; `~user` — литерал. Legacy-переменная ZCode снята после
	перевода парка (Т10).
	"""
	value = os.environ.get("DSH_1C_STATE_DIR") or ""
	if value:
		if value == "~" or value.startswith("~/"):
			return Path(value).expanduser(), "DSH_1C_STATE_DIR"
		return Path(value), "DSH_1C_STATE_DIR"
	return Path.home() / ".dsh" / "state" / "1c", "умолчание"


def update_registry(mutate, state_dir=None):
	"""Обновить реестр проектов под flock; `(ok, ошибка)`.

	`mutate(data)` правит словарь реестра и возвращает False, если запись
	не нужна (тогда файл не пишется). Битый реестр не чинится молча —
	возвращается ошибка, решение за вызывающим. Lock-файл не подменяется,
	flock держится на нём, а не на inode реестра.
	"""
	root = Path(state_dir) if state_dir is not None else state_root()[0]
	path = root / REGISTRY
	try:
		root.mkdir(parents=True, exist_ok=True)
		lock_fd = os.open(str(root / (REGISTRY + ".lock")),
		                  os.O_RDWR | os.O_CREAT, 0o600)
	except OSError as error:
		return False, f"замок реестра не открыт: {error}"
	try:
		fcntl.flock(lock_fd, fcntl.LOCK_EX)
		if path.is_file():
			try:
				data = json.loads(path.read_text(encoding="utf-8"))
			except (OSError, ValueError) as error:
				return False, f"реестр не читается: {error}"
			if not isinstance(data, dict) or not isinstance(data.get("projects"), dict):
				return False, "реестр не объект с projects"
		else:
			data = {"version": REGISTRY_VERSION, "projects": {}}
		if not mutate(data):
			return True, None
		tmp = path.with_name(f"{REGISTRY}.{os.getpid()}.tmp")
		try:
			tmp.write_text(json.dumps(data, ensure_ascii=False, indent="\t",
			                          sort_keys=True) + "\n", encoding="utf-8")
			os.replace(tmp, path)
		except OSError as error:
			return False, f"реестр не записан: {error}"
		return True, None
	finally:
		os.close(lock_fd)

def find_input(root, relative: str, *, existing: bool = False):
	"""Первый существующий вход по приоритету раскладок.

	@param root: корень дерева 1С.
	@param relative: путь внутри каталога раскладки.
	@param existing: считать входом любой существующий путь, а не только
	                 файл (каталог, битая ссылка — нечитаемый вход, он не
	                 уступает следующей раскладке).
	@returns `(path, label)` либо `None`; label — «<каталог>/<путь>» для
	         сообщений, чтобы было видно, какая раскладка ответила.
	"""
	root_path = Path(root)
	for name in LAYOUT_DIRS:
		path = root_path / name / relative
		if path.is_file() or (existing and os.path.lexists(str(path))):
			return path, f"{name}/{relative}"
	return None


def read_text(path):
	"""Текст файла либо `None`, когда файла нет, он не читается или не UTF-8.

	Не-UTF8 вход — нечитаемый: поиск по раскладке останавливается, а не
	падает (fail-closed).
	"""
	try:
		return Path(path).read_text(encoding="utf-8")
	except (OSError, UnicodeError):
		return None


def load_json(path):
	"""JSON-объект файла.

	@returns `(data, error)`: отсутствующий файл — `(None, None)`,
	         нечитаемый или битый — `(None, текст причины)`. Список и
	         скаляр объектом не считаются: вход контура — только словарь.
	"""
	text = read_text(path)
	if text is None:
		return None, None if not Path(path).exists() else \
			f"{Path(path).name}: не читается"
	try:
		data = json.loads(text)
	except json.JSONDecodeError as error:
		return None, f"{Path(path).name}: не разобран ({error.lineno}:{error.colno})"
	if not isinstance(data, dict):
		return None, f"{Path(path).name}: не объект — ожидался словарь"
	return data, None


def _object(source, key):
	value = source.get(key) if isinstance(source, dict) else None
	return value if isinstance(value, dict) else {}


def _string(source, key, default=""):
	value = source.get(key) if isinstance(source, dict) else None
	return value if isinstance(value, str) and value else default


# ── резолвер интерпретатора testpilot ────────────────────────────────────────
# Одно правило выбора для run_e2e.sh, doctor и init_worktree.sh (спека
# worktree-test-python, Г1): ключ 1c.testpilot.python в contour.json по
# раскладке .dsh/1c → .dsh, затем TESTPILOT_PYTHON, затем существующие
# стандартные venv и pipx. Выбор и проверка разделены: возвращаются
# путь-кандидат, источник и причина отказа; явно заданный негодный путь
# не подменяется следующим источником.
TESTPILOT_PYTHON_KEY = "1c.testpilot.python"
TESTPILOT_PYTHON_ENV = "TESTPILOT_PYTHON"
TESTPILOT_PYTHON_UNSET = "не задано"
TESTPILOT_INSTALL_HINT = "scripts/install_testpilot.sh"
# Модули testpilot, импорт которых проверяют doctor, init_worktree.sh и
# run_e2e.sh: перечень один, проверки берут его отсюда.
TESTPILOT_MODULES = ("pytest", "onec_db", "testpilot")
TESTPILOT_SOURCES = (
	("venv", ".local/venvs/1c-testpilot/bin/python"),
	("pipx", ".local/pipx/venvs/1c-testpilot/bin/python"),
)


def _testpilot_standard_path(home, relative):
	return os.path.normpath(str(Path(home) / relative))


def _testpilot_path(value, root, home):
	"""Путь из ключа/переменной: ~ и ~/ раскрываются, относительный — от корня."""
	raw = value.strip()
	if raw == "~" or raw.startswith("~/"):
		raw = str(Path(home)) + raw[1:]
	path = Path(raw)
	if not path.is_absolute():
		path = Path(root) / path
	return os.path.normpath(str(path))


def _testpilot_path_problem(path):
	"""Причина негодности пути (не существует/не исполняется) либо None."""
	try:
		target = Path(path)
		if not target.is_file():
			return "путь не существует"
		if not os.access(str(target), os.X_OK):
			return "файл не исполняется"
	except (OSError, ValueError) as error:
		return f"путь не проверяется: {error}"
	return None


def _testpilot_contour(root):
	"""Первый существующий contour.json по раскладке: (path, label) или None.

	Существующий нечитаемый вход `.dsh/1c` не уступает `.dsh`: путь
	возвращается, а ошибку чтения назовёт разбор.
	"""
	return find_input(root, "contour.json", existing=True)


def _testpilot_contour_key(root):
	"""Значение ключа 1c.testpilot.python: (value, label, error).

	Пустое значение — «не задано» (пустая строка). Битый или нечитаемый
	contour.json и нестроковое значение ключа возвращают ошибку с именем
	файла/ключа и не читают следующую раскладку.
	"""
	hit = _testpilot_contour(root)
	if hit is None:
		return "", None, None
	path, label = hit
	if not path.is_file():
		return "", label, f"{label}: не читается"
	data, error = load_json(path)
	if error:
		prefix = path.name + ": "
		detail = error[len(prefix):] if error.startswith(prefix) else error
		return "", label, f"{label}: {detail}"
	section = _object(_object(data, "1c"), "testpilot")
	if "python" in section and not isinstance(section["python"], str):
		return "", label, (f"{label}: {TESTPILOT_PYTHON_KEY}: "
		                   f"значение не строка")
	value = section.get("python")
	return (value.strip() if isinstance(value, str) else ""), label, None


def resolve_testpilot_python(root, env=None, home=None):
	"""Правило выбора интерпретатора testpilot (Г1 спеки).

	Порядок источников: 1c.testpilot.python из contour.json (раскладка
	.dsh/1c → .dsh), затем TESTPILOT_PYTHON, затем существующие
	$HOME/.local/venvs/1c-testpilot/bin/python и
	$HOME/.local/pipx/venvs/1c-testpilot/bin/python. Поиска по PATH нет.
	Путь из ключа или переменной может быть абсолютным, относительным от
	корня дерева или с ~ / ~/; пустое значение — «не задано».

	@returns `{python, source, ok, reason}`: python — всегда путь-кандидат
	         (и при отказе), source — откуда взят кандидат либо «не задано»,
	         ok — выбор годен, reason — причина отказа либо None. Явно
	         заданный негодный путь остаётся кандидатом и к следующему
	         источнику не ведёт. Битый или нечитаемый contour.json —
	         отказ с именем файла, кандидат — по оставшимся источникам;
	         исчерпание источников — отказ с подсказкой
	         scripts/install_testpilot.sh и кандидатом стандартного venv.
	"""
	environment = os.environ if env is None else env
	home_path = home if home is not None \
		else (environment.get("HOME") or str(Path.home()))
	standards = [(label, _testpilot_standard_path(home_path, relative))
	             for label, relative in TESTPILOT_SOURCES]
	default_python = standards[0][1]

	key_value, label, contour_error = _testpilot_contour_key(root)
	if contour_error is None and key_value:
		source = f"{label}: {TESTPILOT_PYTHON_KEY}"
		candidate = _testpilot_path(key_value, root, home_path)
		problem = _testpilot_path_problem(candidate)
		if problem is None:
			return {"python": candidate, "source": source, "ok": True,
			        "reason": None}
		return {"python": candidate, "source": source, "ok": False,
		        "reason": f"{TESTPILOT_PYTHON_KEY}: {problem}: {candidate}"}

	env_raw = environment.get(TESTPILOT_PYTHON_ENV)
	env_value = env_raw.strip() if isinstance(env_raw, str) else ""
	if env_value:
		candidate = _testpilot_path(env_value, root, home_path)
		problem = _testpilot_path_problem(candidate)
		reason = contour_error
		if problem is not None:
			env_reason = f"{TESTPILOT_PYTHON_ENV}: {problem}: {candidate}"
			reason = f"{reason}; {env_reason}" if reason else env_reason
		if reason is not None:
			return {"python": candidate, "source": TESTPILOT_PYTHON_ENV,
			        "ok": False, "reason": reason}
		return {"python": candidate, "source": TESTPILOT_PYTHON_ENV,
		        "ok": True, "reason": None}

	for source, candidate in standards:
		if _testpilot_path_problem(candidate) is not None:
			continue
		if contour_error:
			return {"python": candidate, "source": source, "ok": False,
			        "reason": contour_error}
		return {"python": candidate, "source": source, "ok": True,
		        "reason": None}

	reason = (f"интерпретатор testpilot не найден — поставь: "
	          f"{TESTPILOT_INSTALL_HINT}")
	if contour_error:
		reason = f"{contour_error}; {reason}"
	return {"python": default_python, "source": TESTPILOT_PYTHON_UNSET,
	        "ok": False, "reason": reason}


def tree_key(root) -> str:
	"""Ключ дерева: sha1(realpath корня), первые 8 знаков.

	Тот же ключ, что `HASH` в start_1c_db.sh: стартер считает его от
	`pwd -P` (realpath корня) и зовёт так pid-файл и лог прокси.
	"""
	return hashlib.sha1(str(Path(root).resolve()).encode("utf-8")).hexdigest()[:8]


def is_worktree(root) -> bool:
	"""Дерево — git-ворктри: `.git` является файлом, а не каталогом.

	Зеркало `isWorktree` (src/contour.ts): подпись дерева для диагностики
	и `--fix`, который трогает унаследованный факт только в ворктри.
	"""
	try:
		return (Path(root) / ".git").is_file()
	except OSError:
		return False


def is_project_root(root) -> bool:
	"""Корень — сам проект 1С, а не каталог внутри чужого (resolveProject).

	Зеркало `resolveProject` (src/paths.ts) и `_is_project_root` (doctor.py):
	канон `.dsh/1c/contour.json`, маркер `v8project*` либо пара `.dsh` +
	`src`. Шаринг на каталог внутри проекта недействителен: владельцем
	объявляется корень дерева.
	"""
	root_path = Path(root)
	if (root_path / LAYOUT_DIRS[0] / "contour.json").is_file():
		return True
	if any((root_path / marker).is_file() for marker in PROJECT_MARKERS):
		return True
	return (root_path / ".dsh").is_dir() and (root_path / "src").is_dir()


def local_fact(root, local, present=True) -> dict:
	"""Факт `contour.local.json` по идентичности дерева.

	@param root: realpath корня дерева.
	@param local: разобранный `contour.local.json` (словарь).
	@param present: файл существует и прочитан.

	Возвращает `{kind, root, verified}`: `absent` — файла нет; `no-root` —
	файл есть, `1c_db.root` не записан (унаследованная копия либо факт до
	перезапуска стенда); `own` — root совпал с realpath дерева; `foreign` —
	root чужой. `verified` истинно только у `own`.
	"""
	if not present:
		return {"kind": "absent", "root": None, "verified": False}
	raw = _string(_object(local, "1c_db"), "root")
	if not raw:
		return {"kind": "no-root", "root": None, "verified": False}
	owner = _absolute(raw)
	tree = _absolute(root)
	return {"kind": "own" if owner == tree else "foreign",
	        "root": owner, "verified": owner == tree}


def _owner_alive(pid) -> bool:
	"""Живость владельца порта — канон `ib_lock._stand_owner_alive`.

	Нет /proc/<pid>/stat — мёртв; зомби (Z) порт не держит; нечитаемый
	/proc (не Linux, hidepid) — жив: смерть живого стенда не угадывается.
	"""
	try:
		number = int(pid)
	except (TypeError, ValueError):
		return False
	try:
		stat = Path(f"/proc/{number}/stat").read_text(encoding="utf-8")
	except FileNotFoundError:
		return False
	except OSError:
		return True
	fields = stat.rsplit(")", 1)[-1].split()
	return bool(fields) and fields[0] != "Z"


def proxy_owner(port, state_dir=None):
	"""Владелец порта по реестру: `{root, treeKey, pid, url}` либо None.

	Запись с мёртвым pid владельцем не считается; битый или неполный файл
	тоже: порт свободен либо принадлежит другому живому дереву — это решает
	вызывающий.
	"""
	if port is None:
		return None
	root = Path(state_dir) if state_dir is not None else state_root()[0]
	data, _ = load_json(root / PROXIES / f"{port}.json")
	if not isinstance(data, dict):
		return None
	owner_root = _string(data, "root")
	key = _string(data, "treeKey")
	url = _string(data, "url")
	pid = data.get("pid")
	if not owner_root or not key or not url or not isinstance(pid, int) \
			or isinstance(pid, bool) or pid <= 0:
		return None
	if not _owner_alive(pid):
		return None
	return {"root": owner_root, "treeKey": key, "pid": pid, "url": url}


def _url_port(url):
	"""Порт из url: явный либо эффективный по схеме (80/443).

	None — url не разобран или схема без порта по умолчанию. Та же
	семантика в `urlPort` (`src/delivery/config.ts`): реестр читается по
	одному и тому же порту с обеих сторон.
	"""
	try:
		split = urllib.parse.urlsplit(url)
		if split.port is not None:
			return split.port
	except ValueError:
		return None
	return {"http": 80, "https": 443}.get(split.scheme)


def connection_is_local_file(connection, root) -> bool:
	"""Файловая база внутри дерева: `File=` под корнем.

	Единственное правило локальности базы: относительный `File=` от корня
	или абсолютный под корнем — своя база дерева (`test`); `Srvr=` и
	файловая вне дерева — не локальные (`prod`, fail-closed). На нём стоит
	автомаркер `init_worktree.sh` и полное правило контура (Т4).

	Раскрываются только `~` и `~/` (текущий дом); `~user` не локальная.
	Цикл символических ссылок и ошибки resolve — не локальная (fail-closed),
	а не падение doctor.
	"""
	text = (connection or "").strip()
	if not text.lower().startswith("file="):
		return False
	rest = text[len("file="):]
	if rest[:1] in ("'", '"'):
		quote = rest[:1]
		end = rest.find(quote, 1)
		path = rest[1:end] if end >= 0 else rest[1:]
	else:
		path = rest.split(";", 1)[0]
	path = path.strip()
	if not path:
		return False
	if path.startswith("~"):
		try:
			home = Path.home()
		except (OSError, RuntimeError):
			return False
		if path == "~":
			path = str(home)
		elif path.startswith("~/"):
			path = str(home / path[2:])
		else:
			return False
	try:
		base = Path(root).resolve()
		target = Path(path)
		if not target.is_absolute():
			target = base / target
		# Цикл ссылок (и битая ссылка) не разрешается: lexists есть, exists нет.
		if os.path.lexists(str(target)) and not target.exists():
			return False
		target.resolve().relative_to(base)
	except (OSError, RuntimeError, ValueError):
		return False
	return True


def _absolute(path) -> str:
	"""Абсолютный путь без падения: цикл ссылок/NUL — лексический абсолют.

	Ошибка разрешения (цикл, NUL в строке) не роняет диагностику: путь
	остаётся строкой для сравнения, факт по нему недействителен
	(fail-closed), а не traceback.
	"""
	try:
		return str(Path(path).resolve())
	except (OSError, RuntimeError, ValueError):
		return os.path.abspath(str(path))


def _contour_marker(root):
	"""Файл-маркер контура по приоритету раскладок: `(path, label, text)`.

	`text=None` — маркер существует, но не читается (каталог, права):
	это не «маркера нет», вызывающий обязан взять prod (fail-closed).
	"""
	for name in LAYOUT_DIRS:
		path = Path(root) / name / "contour"
		if path.is_file():
			return path, f"{name}/contour", read_text(path)
		if path.exists():
			return path, f"{name}/contour", None
	return None


def db_share_of(root) -> dict:
	"""Объявленный шаринг `.dsh/1c/db-share` с причиной негодности.

	Разбор один на диагностику и правило контура (`_db_share_owner` зовёт
	эту функцию): своего второго парсера у doctor нет. `kind`: `absent` —
	файла нет; `owner` — одна абсолютная строка, `root` — realpath
	владельца, `line` — строка как записана (симлинк снимается только в
	`root`); `broken` — пустой/многострочный/относительный файл, цикл
	ссылок или ошибка чтения (включая не-UTF8), `reason` — текст для
	оператора. Битый share контур не понижает: правило остаётся своим (Т4).
	"""
	path = Path(root) / LAYOUT_DIRS[0] / "db-share"
	info = {"kind": "absent", "root": None, "line": None,
	        "reason": None, "path": str(path)}
	try:
		text = path.read_text(encoding="utf-8")
	except FileNotFoundError:
		return info
	except (OSError, UnicodeError) as error:
		info.update({"kind": "broken",
		             "reason": f"не читается: {getattr(error, 'strerror', None) or error}"})
		return info
	lines = [line.strip() for line in text.splitlines() if line.strip()]
	if not lines:
		info.update({"kind": "broken",
		             "reason": "пустой файл — ожидалась одна строка realpath"})
		return info
	if len(lines) != 1:
		info.update({"kind": "broken",
		             "reason": f"ожидалась одна строка realpath, строк: {len(lines)}"})
		return info
	line = lines[0]
	info["line"] = line
	if not Path(line).is_absolute():
		info.update({"kind": "broken",
		             "reason": f"ожидалась абсолютная строка realpath: {line}"})
		return info
	owner_path = Path(line)
	try:
		# Цикл ссылок (и битая ссылка) в пути владельца — битый share.
		if os.path.lexists(str(owner_path)) and not owner_path.exists():
			info.update({"kind": "broken",
			             "reason": f"путь владельца не разрешается (цикл или "
			                       f"битая ссылка): {line}"})
			return info
		info.update({"kind": "owner", "root": str(owner_path.resolve())})
	except (OSError, RuntimeError) as error:
		info.update({"kind": "broken",
		             "reason": f"путь владельца не разрешается: {error}"})
	return info


def _db_share_owner(root):
	"""Владелец из `.dsh/1c/db-share`: `(kind, root)` для правила контура."""
	info = db_share_of(root)
	if info["kind"] == "absent":
		return "absent", None
	if info["kind"] == "broken":
		return "broken", None
	return "owner", info["root"]


def _base_contour(root):
	"""Контур без db-share: маркер, legacy-ключ, локальность.

	Зеркало `baseContour` в src/gates/mcp.ts: явный маркер сильнее всего;
	нечитаемый/пустой/неизвестный маркер — prod без fallback; legacy-ключ
	читается только при отсутствии маркера; иначе локальность базы.
	"""
	# Импорт локальный: publish_ib/run_e2e копируют только этот модуль
	# (разбор инстансов и профилей), и импорт на уровне модуля ломал бы их.
	# Правило контура без ib_lock не считается — вызывающий получает
	# ImportError, а не догадку о базе.
	from ib_lock import resolve_infobase_connection
	try:
		connection = resolve_infobase_connection(str(root))
	except (OSError, UnicodeError, ValueError):
		# Нечитаемый вход привязки (не-UTF8 yaml) — не падение правила:
		# подключение не объявлено, контур дальше считается fail-closed.
		connection = None
	marker = _contour_marker(root)
	if marker is not None:
		_, label, text = marker
		value = (text or "").strip().lower()
		return {"kind": "test" if value == "test" else "prod",
		        "source": "marker", "connection": connection,
		        "root": _absolute(root), "detail": label}
	for name in LEGACY_CONTOUR_FILES:
		text = read_text(Path(root) / name)
		if text is None:
			continue
		match = CONTOUR_KEY_RE.search(text)
		if match is None:
			continue
		value = match.group(1).lower()
		if value.startswith("test"):
			return {"kind": "test", "source": "legacy",
			        "connection": connection, "root": _absolute(root),
			        "detail": name}
		if value.startswith("prod"):
			return {"kind": "prod", "source": "legacy",
			        "connection": connection, "root": _absolute(root),
			        "detail": name}
	return {
		"kind": "test" if connection_is_local_file(connection, root) else "prod",
		"source": "locality", "connection": connection,
		"root": _absolute(root), "detail": None}


def contour_of(root):
	"""Контур проекта: `{kind, source, connection, detail}` (зеркало TS-правила).

	Приоритет источников: маркер `.dsh/1c/contour`; legacy-ключ `contour:`
	в `v8project*.yaml` только без маркера; локальность объявленной базы.
	Объявленный `db-share` даёт строжайший контур из своего и владельца;
	контур владельца считается тем же правилом без его собственного share
	(цепочек нет), битый share оставляет свой контур.
	"""
	own = _base_contour(root)
	kind, owner = _db_share_owner(root)
	if kind != "owner" or owner == _absolute(root):
		return own
	owner_info = _base_contour(owner)
	return {
		"kind": "test" if own["kind"] == "test"
		        and owner_info["kind"] == "test" else "prod",
		"source": "share", "connection": owner_info["connection"],
		"root": owner_info["root"], "detail": owner}


def actual_db_url(contour, local, root, state_dir=None):
	"""Верифицированный адрес 1c-db: типизированный исход (Т1).

	Факт — `contour.local.json` с `desired_url`, совпавшим с желаемым, —
	живёт в дереве и на порту: `root` обязан совпасть с realpath корня,
	а реестр `proxies/<port>.json` не должен называть живое чужое дерево.
	Исходы: `own` (свой факт, `url` — фактический), `foreign` (чужой root),
	`no-fact` (local нет, в нём нет root либо факт устарел), `port-foreign`
	(порт занят живым чужим деревом). У не-own `desired` — желаемый url из
	contour.json; монтаж и пропуск строк — за доставкой (Т3).
	"""
	desired = _string(_object(contour, "1c_db"), "url", DEFAULT_DB_URL)
	layer = _object(local, "1c_db")
	url = _string(layer, "url")
	fact = url if url and _string(layer, "desired_url") == desired else ""
	tree_root = _absolute(root)
	fact_root = _string(layer, "root")
	# Битая строка root (NUL, цикл) — недействительный факт, а не падение:
	# _absolute отдаёт лексический путь, сравнение с деревом даёт foreign.
	owner_root = _absolute(fact_root) if fact_root else ""
	if owner_root and owner_root != tree_root:
		return {"kind": "foreign", "owner": owner_root, "desired": desired}
	owner = proxy_owner(_url_port(fact or desired), state_dir)
	if owner is not None:
		port_root = _absolute(owner["root"])
		if port_root != tree_root:
			return {"kind": "port-foreign", "owner": port_root,
			        "desired": desired}
	if not fact_root or not fact:
		return {"kind": "no-fact", "desired": desired}
	return {"kind": "own", "url": fact, "desired": desired}


def _db_input(root, relative):
	"""JSON-вход дерева: `(data, error)`; отсутствующий файл — `({}, None)`."""
	hit = find_input(root, relative)
	if hit is None:
		return {}, None
	data, error = load_json(hit[0])
	if error:
		# load_json уже называет файл; подпись раскладки его заменяет,
		# а не дублирует.
		prefix = f"{Path(hit[0]).name}: "
		if error.startswith(prefix):
			error = error[len(prefix):]
		return None, f"{hit[1]}: {error}"
	return data or {}, None


def _live_port_owner(url, state_dir):
	"""Живой владелец порта url по реестру (realpath корня) либо None."""
	owner = proxy_owner(_url_port(url), state_dir)
	return _absolute(owner["root"]) if owner is not None else None


def _db_channel(contour):
	"""Эффективный канал дерева: `1c_db.channel`, иначе `default`."""
	return _string(_object(contour, "1c_db"), "channel", "default")


def _query_channel(url):
	"""Канал из query адреса либо пустая строка (правило `main_channel`)."""
	try:
		values = urllib.parse.parse_qs(
			urllib.parse.urlsplit(url).query).get("channel") or []
	except ValueError:
		return ""
	return values[0] if values else ""


def _url_identity(url):
	"""Схема, хост, эффективный порт и путь адреса; None — не разобран."""
	try:
		split = urllib.parse.urlsplit(url)
		if not split.scheme or not split.hostname:
			return None
		port = split.port
		if port is None:
			port = {"http": 80, "https": 443}.get(split.scheme.lower())
		return (split.scheme.lower(), split.hostname.lower(), port, split.path)
	except ValueError:
		return None


def _db_resolved(kind, url, desired, channel, owner=None):
	"""Разрешённый адрес: own, share либо desired."""
	result = {"kind": kind, "url": url, "desired": desired,
	          "channel": channel}
	if owner is not None:
		result["owner"] = owner
	return result


def _db_skip(cause, url, desired, channel, reason, owner, state_dir):
	"""Отказ адреса: причина, ожидаемый адрес, порт и его живой владелец."""
	port = _url_port(url)
	return {
		"kind": "skip",
		"cause": cause,
		"url": url or "",
		"desired": desired,
		"channel": channel,
		"port": port,
		"port_owner": _live_port_owner(url, state_dir),
		"owner": owner,
		"reason": reason,
	}


def _declared_channels(root):
	"""Каналы инстансов, объявленные в `db-instances.yaml` дерева.

	Нечитаемый или битый контейнер прав не даёт: пустое множество —
	явный адрес с таким каналом отвергнется как неизвестный.
	"""
	hit = find_input(root, "db-instances.yaml")
	if hit is None:
		return set()
	try:
		records = parse_instances_at(hit[0])
	except (OSError, UnicodeError, ValueError):
		return set()
	return {rec["channel"] or rec["name"] for rec in records}


def _resolve_db_share(tree_root, own_desired, channel, share_root,
                      state_dir):
	"""Адрес по годному `db-share`: факт или желание владельца.

	Владелец обязан быть проектом 1С и самим корнем дерева. Годен только
	владелец-основное дерево (факт либо его желаемый адрес при свободном
	или своём порте) либо дерево с действительным фактом; владелец-ворктри
	без действительного факта и цепочки `db-share` не годятся.
	"""
	if share_root == tree_root:
		return _db_skip(
			"share-broken", own_desired or "", own_desired, channel,
			"db-share указывает на само дерево", share_root, state_dir)
	if not Path(share_root).is_dir():
		return _db_skip(
			"share-broken", own_desired or "", own_desired, channel,
			f"db-share: владелец {share_root} не существует",
			share_root, state_dir)
	if not is_project_root(share_root):
		return _db_skip(
			"share-broken", own_desired or "", own_desired, channel,
			f"db-share: {share_root} не проект 1С", share_root, state_dir)
	owner_contour, owner_contour_error = _db_input(share_root, "contour.json")
	if owner_contour is None:
		return _db_skip(
			"share-broken", own_desired or "", own_desired, channel,
			f"db-share: входы владельца {share_root} не читаются: "
			f"{owner_contour_error}", share_root, state_dir)
	owner_local, owner_local_error = _db_input(
		share_root, "contour.local.json")
	local_note = f"; {owner_local_error}" if owner_local_error else ""
	fact = actual_db_url(owner_contour, owner_local, share_root, state_dir)
	owner_channel = _db_channel(owner_contour)
	if fact["kind"] == "own":
		return _db_resolved(
			"share", fact["url"], own_desired,
			_query_channel(fact["url"]) or owner_channel, share_root)
	if fact["kind"] == "no-fact":
		if is_worktree(share_root):
			return _db_skip(
				"share-broken", fact["desired"], own_desired, channel,
				f"db-share: владелец-ворктри {share_root} без "
				f"действительного факта{local_note}", share_root,
				state_dir)
		return _db_resolved(
			"share", fact["desired"], own_desired,
			_query_channel(fact["desired"]) or owner_channel, share_root)
	if fact["kind"] == "foreign":
		return _db_skip(
			"share-broken", fact["desired"], own_desired, channel,
			f"db-share: local владельца {share_root} принадлежит дереву "
			f"{fact['owner']}", fact["owner"], state_dir)
	layer = _object(owner_local, "1c_db") if owner_local is not None else {}
	fact_url = _string(layer, "url")
	checked = fact_url if _string(layer, "desired_url") == fact["desired"] \
		else fact["desired"]
	return _db_skip(
		"share-broken", checked, own_desired, channel,
		f"db-share: порт владельца {share_root} занят живым стендом "
		f"дерева {fact['owner']}{local_note}", fact["owner"], state_dir)


def resolve_db_share(root, state_dir=None):
	"""Типизированный исход объявленного `db-share` дерева.

	`absent` — файла нет; `share` — годный владелец (url, канал, owner);
	`skip` с cause `share-broken` — битый или нерезолвящийся шаринг.
	Годность владельца считает то же правило `_resolve_db_share`, что и
	`resolve_db`: второго разбора у диагностики нет.
	"""
	tree_root = _absolute(root)
	contour, _ = _db_input(root, "contour.json")
	if contour is None:
		desired = None
		channel = "default"
	else:
		desired = _string(_object(contour, "1c_db"), "url", DEFAULT_DB_URL)
		channel = _db_channel(contour)
	share = db_share_of(root)
	if share["kind"] == "absent":
		return {"kind": "absent"}
	if share["kind"] == "broken":
		return _db_skip(
			"share-broken", desired or "", desired, channel,
			f"db-share: {share['reason']}",
			share.get("root") or share.get("line"), state_dir)
	return _resolve_db_share(
		tree_root, desired, channel, share["root"], state_dir)


def resolve_db(root, state_dir=None, explicit=None):
	"""Правило адреса 1c-db по дереву и его входам (зеркало `resolveDb`).

	Порядок исходов: действительный факт своего дерева (`own`) — сильнее
	`db-share`; битый или нечитаемый `db-share` — отказ; годный `db-share`
	— адрес владельца (`share`); порт живого чужого дерева — отказ; ворктри
	без действительного факта и без годного `db-share` — отказ; основное
	дерево без факта — желаемый адрес (`desired`). Чужой `root` в local —
	недействительный факт (основное дерево идёт желаемым, ворктри с годным
	`db-share` — адресом владельца). Нечитаемые `contour.json` и
	`contour.local.json` не дают права на чужой адрес: без разрешённого
	адреса — отказ, молчаливого адреса по умолчанию нет.

	Явный адрес (`--url`, `ONEC_DB_URL`) сужает выбор, но не расширяет его:
	принимается только при совпадении схемы, хоста, порта, пути и
	эффективного канала с разрешённым адресом дерева. Каналы, объявленные
	в `db-instances.yaml` дерева, допустимы для этого дерева: явный адрес
	с таким каналом принимается при совпадении схемы, хоста, порта и пути;
	нечитаемый контейнер инстансов прав на чужой канал не даёт, неизвестный
	канал — отказ. Эффективный канал адреса возвращается в `url` (явный
	адрес без query получает канал дерева).

	@returns типизированный исход: `own`/`share`/`desired` либо `skip` с
	         `cause`, `url`, `port`, `port_owner`, `owner`, `reason`.
	"""
	tree_root = _absolute(root)
	contour, contour_error = _db_input(root, "contour.json")
	if contour is None:
		contour_data = {}
		desired = None
		channel = "default"
	else:
		contour_data = contour
		desired = _string(_object(contour_data, "1c_db"), "url",
		                  DEFAULT_DB_URL)
		channel = _db_channel(contour_data)
	local, local_error = _db_input(root, "contour.local.json")
	fact = actual_db_url(contour_data, local, root, state_dir) \
		if contour is not None else None

	if fact is not None and fact["kind"] == "own":
		decision = _db_resolved("own", fact["url"], desired, channel)
	else:
		decision = None
	if decision is None:
		share_decision = resolve_db_share(root, state_dir)
		if share_decision["kind"] != "absent":
			decision = share_decision
	if decision is None and fact is not None \
			and fact["kind"] == "port-foreign":
		layer = _object(local, "1c_db") if local is not None else {}
		fact_url = _string(layer, "url")
		checked = fact_url if desired is not None \
			and _string(layer, "desired_url") == desired else desired
		decision = _db_skip(
			"port-foreign", checked or "", desired, channel,
			f"порт {_url_port(checked or '') or '?'} занят живым стендом "
			f"дерева {fact['owner']}", fact["owner"], state_dir)
	if decision is None and is_worktree(root):
		if fact is not None and fact["kind"] == "foreign":
			decision = _db_skip(
				"foreign-local", desired or "", desired, channel,
				f"local принадлежит дереву {fact['owner']}, а не этому",
				fact["owner"], state_dir)
		elif contour is None:
			decision = _db_skip(
				"input-unreadable", desired or "", desired, channel,
				f"нечитаемый вход: {contour_error}", None, state_dir)
		else:
			reason = "ворктри без своего стенда и без db-share"
			if local_error is not None:
				reason += f"; {local_error}"
			decision = _db_skip(
				"no-stand", desired or "", desired, channel, reason, None,
				state_dir)
	if decision is None:
		if fact is not None and fact["kind"] == "foreign":
			port_owner = _live_port_owner(desired or "", state_dir)
			if port_owner is not None and port_owner != tree_root:
				decision = _db_skip(
					"port-foreign", desired or "", desired, channel,
					f"порт {_url_port(desired or '') or '?'} занят живым "
					f"стендом дерева {port_owner}", port_owner, state_dir)
		if decision is None and contour is None:
			decision = _db_skip(
				"input-unreadable", desired or "", desired, channel,
				f"нечитаемый вход: {contour_error}", None, state_dir)
		if decision is None:
			decision = _db_resolved("desired", desired, desired, channel)

	if explicit is None or decision["kind"] == "skip":
		return decision
	allowed = decision["url"]
	explicit_identity = _url_identity(explicit)
	allowed_identity = _url_identity(allowed)
	if explicit_identity is None or allowed_identity is None \
			or explicit_identity != allowed_identity:
		return _db_skip(
			"explicit-url", allowed, desired, channel,
			f"явный адрес {explicit} не совпадает с разрешённым {allowed}",
			None, state_dir)
	explicit_channel = _query_channel(explicit) or channel
	allowed_channel = _query_channel(allowed) or decision.get("channel") \
		or channel
	declared = _declared_channels(root)
	if explicit_channel != allowed_channel \
			and explicit_channel not in declared:
		return _db_skip(
			"explicit-channel", allowed, desired, channel,
			f"явный адрес {explicit} несёт канал {explicit_channel}, "
			f"а разрешённый {allowed} — {allowed_channel}; канал не "
			f"совпал и не объявлен в db-instances.yaml дерева",
			None, state_dir)
	accepted = dict(decision)
	accepted["url"] = channel_url(explicit, explicit_channel)
	accepted["channel"] = explicit_channel
	return accepted


def kd_url(contour):
	"""Адрес станции правил обмена из `contour.json`."""
	return _string(_object(contour, "1c_kd"), "url", DEFAULT_KD_URL)


# ── инстансы мультистенда: разбор db-instances.yaml ──────────────────────────
# Имя инстанса обязано попадать в matcher mcp-гейта
# (^mcp__1c-db(-[a-z0-9_-]+)?__.*): сервер вне matcher — тихий обход
# прод-блокировки. Канал валидирует start_1c_db.sh ([A-Za-z0-9_-]{1,64}):
# вне набора тулкит молча уводит канал в default, инстансы схлопываются.

INSTANCE_NAME_RE = re.compile(r"^[a-z0-9_-]{1,64}$")
CHANNEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _yaml_scalar(raw: str) -> str:
	"""Скаляр db-instances.yaml: inline-комментарий снимается только вне
	кавычек, пара кавычек снимается (семантика yaml_val start_1c_db.sh:
	`password: ''   # комментарий` не должен давать мусор)."""
	raw = raw.strip()
	if not raw:
		return ""
	if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
		return raw[1:-1]
	in_s = in_d = False
	for i, ch in enumerate(raw):
		if ch == "'" and not in_d:
			in_s = not in_s
		elif ch == '"' and not in_s:
			in_d = not in_d
		elif ch == "#" and not in_s and not in_d and i and raw[i - 1] in " \t":
			raw = raw[:i].strip()
			break
	if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
		raw = raw[1:-1]
	return raw


def parse_instances_at(path: Path) -> list:
	"""Разбор db-instances.yaml (минимальный строгий поднабор YAML).

	@param path: сам файл: раскладку выбирает вызывающий (`find_input`).

	Возвращает записи {name, channel, display, publish_port, connection,
	user, password, _seen} в порядке объявления — полный состав, чтобы
	doctor и рантайм сверяли одни и те же записи; _seen — множество
	присутствующих ключей (пустой password валиден, отсутствие ключа —
	нет). Табуляция, неразбираемая строка, имя вне [a-z0-9_-]{1,64} или
	канал вне [A-Za-z0-9_-]{1,64} — ValueError с текстом для оператора
	(fail-loud, тихий фолбэк запрещён).
	"""
	instances: list = []
	in_block = False
	current = None
	for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
		if "\t" in line:
			raise ValueError(f"{path}:{n}: табуляция в YAML — отбивай пробелами")
		if not line.strip() or line.lstrip().startswith("#"):
			continue
		indent = len(line) - len(line.lstrip(" "))
		text = line.strip()
		if indent == 0:
			if text == "instances:":
				in_block = True
			elif in_block:
				break  # следующий верхнеуровневый ключ — блок кончился
			continue
		if not in_block:
			continue
		if indent <= 2 and text.endswith(":"):
			current = {"name": text.rstrip(":").strip(), "channel": "",
			           "display": "", "publish_port": "", "connection": "",
			           "user": "", "password": "", "_seen": set()}
			instances.append(current)
			continue
		if current is not None and ":" in text:
			key, _, raw = text.partition(":")
			key = key.strip()
			if key in current:
				current[key] = _yaml_scalar(raw)
				current["_seen"].add(key)
			continue
		raise ValueError(f"{path}:{n}: не разобрал строку — {text!r}")
	for it in instances:
		if not INSTANCE_NAME_RE.match(it["name"]):
			raise ValueError(
				f"{path}: имя инстанса {it['name']!r} вне [a-z0-9_-]{{1,64}} — "
				"сервер 1c-db-<имя> не попал бы в matcher mcp-гейта (тихий "
				"обход прод-блокировки); переименуй нижним регистром")
		channel = it["channel"] or it["name"]
		if not CHANNEL_RE.match(channel):
			raise ValueError(
				f"{path}: канал {channel!r} инстанса {it['name']} вне "
				"[A-Za-z0-9_-]{1,64} — тулкит молча уводит его в default, "
				"инстансы схлопываются")
	return instances


def parse_profiles(text: str) -> list:
	"""Профили testpilot из profiles.yaml (минимальный YAML, stdlib).

	Формат: `profiles:` → имя профиля → `base`/`server`/`desktop`.
	Возвращает {name, base, server, desktop, _base_line} в порядке
	объявления; desktop пустое, когда ключа нет (дефолт testpilot —
	`default`), `_base_line` — номер строки base (1-based) для правки
	файла на месте (None — ключа нет). Скаляр читается `_yaml_scalar`:
	кавычки и inline-комментарий вне кавычек снимаются.
	"""
	entries, in_profiles, current = [], False, None
	for number, raw in enumerate(text.splitlines(), 1):
		line = raw.rstrip()
		if not line.strip() or line.lstrip().startswith("#"):
			continue
		indent = len(line) - len(line.lstrip(" "))
		key, sep, value = line.strip().partition(":")
		if not sep:
			continue
		value = _yaml_scalar(value)
		if indent == 0:
			in_profiles = key.strip() == "profiles"
			current = None
			continue
		if not in_profiles:
			continue
		if indent == 2:
			current = {"name": _yaml_scalar(key), "base": "",
			           "server": False, "desktop": "", "_base_line": None}
			entries.append(current)
		elif indent == 4 and current is not None:
			field = key.strip()
			if field == "base":
				current["base"] = value
				current["_base_line"] = number
			elif field == "server":
				current["server"] = value.lower() in ("true", "yes", "on", "1")
			elif field == "desktop":
				current["desktop"] = value
	return entries


def profile_at(path: Path, name: str):
	"""Запись профиля по имени; None — профиля нет. Ошибки чтения — наружу."""
	text = Path(path).read_text(encoding="utf-8")
	for item in parse_profiles(text):
		if item["name"] == name:
			return item
	return None


def db_effective_channel(decision):
	"""Эффективный канал разрешённого адреса: query url, иначе channel."""
	return _query_channel(decision.get("url", "")) \
		or decision.get("channel") or "default"


def db_effective_url(decision):
	"""Адрес запроса с эффективным каналом (явный query не теряется)."""
	url = decision["url"]
	if _query_channel(url):
		return url
	return channel_url(url, db_effective_channel(decision))


def channel_url(url: str, channel: str) -> str:
	"""url с привязкой MCP-сессии к каналу прокси (?channel=).

	Существующий параметр `channel` заменяется, а не дублируется; прочие
	параметры query сохраняются.
	"""
	split = urllib.parse.urlsplit(url)
	pairs = [(key, value) for key, value in
	         urllib.parse.parse_qsl(split.query, keep_blank_values=True)
	         if key != "channel"]
	pairs.append(("channel", channel))
	query = urllib.parse.urlencode(pairs)
	return urllib.parse.urlunsplit(
		(split.scheme, split.netloc, split.path, query, split.fragment))
