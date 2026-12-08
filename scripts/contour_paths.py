#!/usr/bin/env python3
"""contour_paths.py — раскладка проекта контура, чтение входов, реестр.

Python-сторона таблицы раскладок: порядок каталогов повторяет
`src/paths.ts` — канон `.dsh/1c` и промежуточная `.dsh`; legacy-раскладки
ZCode сняты после перевода парка (Т10). Разбор `db-instances.yaml` живёт
здесь (`parse_instances_at`): модуль самодостаточен (только stdlib),
скрипты контура работают из пакета (`$DSH_1C_ROOT/scripts`), проект их
не вендорит.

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

REGISTRY = "projects.json"
REGISTRY_VERSION = 1
# Реестр владельцев порта: <state>/proxies/<port>.json, пишет стартер.
PROXIES = "proxies"


def state_root():
	"""Корень состояния контура и источник: env, умолчание.

	Порядок повторяет `src/state.ts`: `DSH_1C_STATE_DIR`, затем
	`~/.dsh/state/1c`. Путь переменной уже называет корень контура;
	`DSH_HOME` подменяет профили, не состояние. Legacy-переменная ZCode
	снята после перевода парка (Т10).
	"""
	value = os.environ.get("DSH_1C_STATE_DIR") or ""
	if value:
		return Path(value).expanduser(), "DSH_1C_STATE_DIR"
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

def find_input(root, relative: str):
	"""Первый существующий вход по приоритету раскладок.

	@param root: корень дерева 1С.
	@param relative: путь внутри каталога раскладки.
	@returns `(path, label)` либо `None`; label — «<каталог>/<путь>» для
	         сообщений, чтобы было видно, какая раскладка ответила.
	"""
	root_path = Path(root)
	for name in LAYOUT_DIRS:
		path = root_path / name / relative
		if path.is_file():
			return path, f"{name}/{relative}"
	return None


def read_text(path):
	"""Текст файла либо `None`, когда файла нет или он не читается."""
	try:
		return Path(path).read_text(encoding="utf-8")
	except OSError:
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


def tree_key(root) -> str:
	"""Ключ дерева: sha1(realpath корня), первые 8 знаков.

	Тот же ключ, что `HASH` в start_1c_db.sh: стартер считает его от
	`pwd -P` (realpath корня) и зовёт так pid-файл и лог прокси.
	"""
	return hashlib.sha1(str(Path(root).resolve()).encode("utf-8")).hexdigest()[:8]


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
	base = Path(root).resolve()
	target = Path(path).expanduser()
	if not target.is_absolute():
		target = base / target
	try:
		target.resolve().relative_to(base)
	except (OSError, RuntimeError, ValueError):
		return False
	return True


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
	tree_root = str(Path(root).resolve())
	fact_root = _string(layer, "root")
	owner_root = str(Path(fact_root).resolve()) if fact_root else ""
	if owner_root and owner_root != tree_root:
		return {"kind": "foreign", "owner": owner_root, "desired": desired}
	owner = proxy_owner(_url_port(fact or desired), state_dir)
	if owner is not None:
		port_root = str(Path(owner["root"]).resolve())
		if port_root != tree_root:
			return {"kind": "port-foreign", "owner": port_root,
			        "desired": desired}
	if not fact_root or not fact:
		return {"kind": "no-fact", "desired": desired}
	return {"kind": "own", "url": fact, "desired": desired}


def db_fact_url(fact):
	"""url для монтажа по исходу: own — фактический, остальные — желаемый."""
	return fact["url"] if fact.get("kind") == "own" else fact["desired"]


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


def channel_url(url: str, channel: str) -> str:
	"""url с привязкой MCP-сессии к каналу прокси (?channel=)."""
	sep = "&" if "?" in url else "?"
	return f"{url}{sep}channel={channel}"
