#!/usr/bin/env python3
"""Тесты doctor.py: проверка установки контура на DSH и проекта.

Цели (правило качества — .agents/skills/testing/references/quality-rule.md):
  spec: tickets/dsh-contour/T7-doctor.md, «Критерии приёмки» — exit 0 на
        проекте с bundle и хост-доставкой, три фикстуры поломки с разными
        причинами, `--json` с полями bundle/delivery/skills/mcp/layout/project,
        тест зелёный без deploy_recon;
  spec: tickets/dsh-contour/T8-pilot.md — запись в реестре проектов есть и
        совпадает с фактом; doctor сверяет её и дописывает свой вердикт
        (спека, «Готово» 9);
  invariant: `--json` печатает ровно JSON; doctor не зависит от живой машины
        (HOME, DSH_HOME и PATH указывают во временные каталоги, живой MCP не
        поднимается — `--no-ping`); неизвестный флаг не глотается;
  invariant: вендоренный пак стиля учтён в разделе project: наличие ok,
        отсутствие WARN с лечением, не FAIL; скилл bsp проектом не
        вендорится, кода `project.bsp-missing` нет;
  spec: tickets/dsh-contour/T12-testpilot-profile-check.md — сверка `base`
        профилей testpilot: битый — FAIL `mcp.testpilot-base` с резолвом,
        серверные и профили без base — не FAIL, нечитаемый файл — WARN;
  target: bundle.rows не считает вложенные `- id:` внутри `config:`
        пресета-копии — реальный дефект разбора патча (тикет, «Границы и
        расхождения»: 34 строки вместо двух);
  invariant: host-delivery — пресета-копии `preset-1c` в патче нет (FAIL
        delivery.preset-copy), умолчание `1c` — миграционный хвост
        (WARN delivery.stale-default), здоровая установка — одна хост-строка.
  spec: решение оператора «doctor --fix» — механическая конвергенция к эталону
        чистой установки: недостающие пины ibcmd дописываются, повтор идемпотентен,
        чужой провайдер не перетирается (конфликт), без --fix файлы не меняются,
        просроченный замок ИБ убран / живой остался; отбор DESIGNER-процессов —
        чистая функция (чужой путь и ENTERPRISE не отбираются);
  invariant: пин платформы (`tools.platform.path`) называется версией —
        каталог установки вида 8.3.27.1859 или его `bin`; другой каталог
        (шим, `platform-bin`) — FAIL `project.platform-pin-shape`, потому что
        с ним молча ломаются `unica.docs` и v8-runner; объявленная версия
        обязана совпадать с каталогом, а с `path` без `strict` версия
        раннером игнорируется (WARN `project.platform-pin-strict`);
  spec: юнит Unica 0.17 — doctor читает бандл `@ingvarconsulting/unica` из
        профиля DSH: бандла нет — FAIL `mcp.unica-plugin-missing`, манифест
        расходится с unica.yaml — FAIL `mcp.unica-version`, скиллов не 50 —
        WARN `mcp.unica-skills`, живой ping сверяет версию ядра с unica.yaml,
        `--no-ping` не запускает bootstrap.
  spec: tickets/unica-018-dsh-030/02-unica-018-catalog.md — каталог 12
        инструментов (9 базовых, включая `dependencies.install`, и 3
        `task.*`); doctor проверяет тот же набор через ping;
  spec: tickets/1c-db-tools-recovery/02-doctor-channel.md — проба канала
        `GET /1c/status`: 200 с `last_seen_at: null` → WARN `mcp.db-no-client`
        с именем канала, свежий — без WARN, не прокси тулкита (404) — пропуск
        без смены вердикта liveness; инстансы `db-instances.yaml` — по каждому
        каналу; `mcp.db-down` говорит о бюджете реконнекта, а не об отказавших
        инструментах;
  spec: tickets/tree-base-isolation/05-diagnostics-migration.md — критерий 1
        (четыре состояния local: чужой root — FAIL, ворктри без root — FAIL,
        основное без root — WARN, свой — ok; `--fix` удаляет унаследованный
        local только в ворктри и пишет строку отчёта), критерий 2
        (`db-share`: валидный — ok, владелец не проект — FAIL, путь через
        симлинк — realpath, не в git-ignore — WARN с готовой строкой, битый —
        FAIL), критерий 3 (`--json` несёт `project.local` и `contour`);
  spec: docs/plans/worktree-db-url.md, «Г5»; tickets/worktree-db-url/
        03-diagnostics.md, К3.2 — FAIL и `dbUrl: null` по типизированному
        исходу правила адреса (ворктри без факта/годного share, устаревший
        local, local без url, нечитаемый local, чужой root, битый или
        нерезолвящийся share, владелец-ворктри без факта); при `dbUrl: null`
        записи и пробы `1c-db*` не строятся; годный share даёт эффективный
        адрес владельца; основное дерево без факта — без нового FAIL;
  target: e6caa67 — doctor не даёт FAIL ворктри без local, устаревший
        `desired_url` при своём root считает фактом ok, `dbUrl` — желаемый
        адрес основного дерева;
  invariant: T5 — `--fix` в основном дереве local не удаляет (легитимный факт
        до перезапуска стенда); doctor не падает на не-UTF8 и каталоге вместо
        `db-share`; миграционная строка считает local без root;
  invariant: T5 ревью — `--fix` не удаляет local за симлинком раскладки
        наружу; нечитаемый вход владельца share и NUL в `local.root` дают
        вердикт, а не traceback; миграция считает и называет нечитаемый
        local парка.
  spec: docs/plans/worktree-test-python.md#Г5 — doctor проверяет
        интерпретатор testpilot резолвером, импорты pytest/onec_db/testpilot,
        скрипт testpilot пробным `--help` с таймаутом и отдаёт
        python/pythonSource в `--json`; FAIL импорта/скрипта отражается в
        состоянии записи сервера.
  spec: issues/02-unica-bsl-analyzer-doctor.md — doctor сверяет кэш рантаймов
        с манифестом бандла по каждому из трёх артефактов: каталог
        `<version>--<assetSha256>/<target>`, файлы `files[]` и поля
        `.ready.json` (`version`/`target`/`assetSha256`), а не только наличие
        каталога кэша;
  target: issues/02 — кэш с каталогом прежней версии `bsl-analyzer` и пустым
        каталогом `runtimes` проходил ok по существованию папки кэша.

Сеть: фикстуры без стаба пробуют только заведомо закрытый 127.0.0.1:1
(проба `1c-db` даёт WARN, а не FAIL); проба канала — локальный стаб на
127.0.0.1 и свободном порту. Запуск: python3 tests/test_doctor.py
"""
import hashlib
import json
import os
from collections import defaultdict
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import time as time_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import unica_bundle  # noqa: E402
from unica_versions import load as load_unica_versions  # noqa: E402
import doctor as doctor_module  # noqa: E402

DOCTOR = REPO / "scripts" / "doctor.py"
BUNDLE = "dsh-1c-contour"
UNICA = unica_bundle.BUNDLE

PRESET_ROW = """    - id: preset-1c
      name: '@deepseek-ai/dsh-agent-preset'
      config:
        id: 1c
        name: 'Контур 1С'
        order: 10
        plugins:
          - id: persona
            name: '@deepseek-ai/dsh-persona'
"""


class Fixture:
	"""Временная машина: HOME, DSH_HOME, PATH и проект в одном каталоге."""

	def __init__(self, base: Path):
		self.base = base
		self.home = base / "home"
		self.dsh = base / "dsh"
		self.project = base / "project"
		self.bin = base / "bin"
		self.bin.mkdir(parents=True)
		self.project.mkdir(parents=True)

	def env(self, extra=None) -> dict:
		env = dict(os.environ)
		for name in ("DSH_1C_STATE_DIR", "DSH_PROFILE", "DSH_1C_TESTPILOT",
		             "TESTPILOT_PYTHON",
		             "KD_RULES_STATION", "1C_STYLE_ENGINE",
		             "UNICA_RUNTIME_CACHE_DIR"):
			env.pop(name, None)
		env["HOME"] = str(self.home)
		env["DSH_HOME"] = str(self.dsh)
		# Только временный каталог: ни testpilot, ни стиль-движка с машины
		# тест не видит; бандл Unica живёт в профиле фикстуры.
		env["PATH"] = str(self.bin)
		env.update(extra or {})
		return env

	def run(self, *flags, extra_env=None):
		return self.run_argv(str(self.project), "--no-ping", *flags, extra_env=extra_env)

	def run_argv(self, *argv, extra_env=None):
		return subprocess.run(
			[sys.executable, str(DOCTOR), *argv],
			capture_output=True, text=True, env=self.env(extra_env), timeout=120)

	def report(self, *flags, extra_env=None) -> dict:
		"""Прогон с --json; неразобранный вывод — пустой отчёт (провал
		показывают проверки, а не трейсбек теста)."""
		result = self.run("--json", *flags, extra_env=extra_env)
		try:
			data = json.loads(result.stdout)
		except json.JSONDecodeError:
			data = {}
		data = data if isinstance(data, dict) else {}
		# Раздела или поля нет в отчёте (старый doctor) — пустое значение,
		# чтобы провал показывали проверки, а не KeyError теста.
		data = defaultdict(lambda: defaultdict(lambda: None), data)
		return {"result": result, "data": data}


def make_python(fx: Fixture, *, fail_modules=(), fail_help=False) -> Path:
	"""Фейковый интерпретатор стандартного venv testpilot.

	Отвечает на проверки doctor: `-c "import MODULE"` (ненулевой код для
	`fail_modules`), `<скрипт> --help` (ненулевой код для `fail_help`).
	"""
	path = fx.home / ".local" / "venvs" / "1c-testpilot" / "bin" / "python"
	path.parent.mkdir(parents=True, exist_ok=True)
	lines = ["#!/bin/sh"]
	if fail_modules:
		lines += ['if [ "$1" = "-c" ]; then', '  case "$2" in']
		for module in fail_modules:
			lines.append(f'    "import {module}") echo "No module named '
			             f"'{module}'" + '" >&2; exit 1;;')
		lines += ["  esac", "fi"]
	if fail_help:
		lines += ['if [ "$2" = "--help" ]; then echo "probe failed" >&2; exit 1; fi']
	lines.append("exit 0")
	path.write_text("\n".join(lines) + "\n", encoding="utf-8")
	path.chmod(0o755)
	return path


def make_testpilot(fx: Fixture, **kwargs) -> Path:
	# Каноническое место установки (scripts/install_testpilot.sh):
	# ~/.local/bin, не PATH — PATH хоста может быть без него. Выбранный
	# интерпретатор — стандартный venv testpilot, тот же, что у резолвера.
	make_python(fx, **kwargs)
	path = fx.home / ".local" / "bin" / "1c-testpilot"
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
	path.chmod(0o755)
	return path


def python_of(fx: Fixture) -> Path:
	return fx.home / ".local" / "venvs" / "1c-testpilot" / "bin" / "python"


def set_python_key(root: Path, value) -> None:
	"""Записать `1c.testpilot.python` в contour.json дерева, сохранив прочее."""
	path = root / ".dsh" / "1c" / "contour.json"
	data = json.loads(path.read_text(encoding="utf-8"))
	section = data.setdefault("1c", {})
	section.setdefault("testpilot", {})["python"] = value
	path.write_text(json.dumps(data), encoding="utf-8")


def make_package(base: Path, *, legacy_preset: bool = False, skills: bool = True) -> Path:
	"""Пакет контура: патч, сборка и корпус скиллов.

	Корпус скиллов и команд — ссылки на настоящий репозиторий: тест
	проверяет счёт настоящего состава, а не придуманного. `lib/` — заглушки,
	чтобы тест не зависел от шага сборки.
	"""
	package = base / "pkg"
	(package / "lib" / "delivery").mkdir(parents=True)
	(package / "lib" / "index.js").write_text("// stub\n", encoding="utf-8")
	(package / "lib" / "delivery" / "index.js").write_text("// stub\n", encoding="utf-8")
	(package / "package.json").write_text(json.dumps({
		"name": BUNDLE,
		"version": "9.9.9",
		"dsh": {"bundle": {"patch": "./cordis.patch.yml"}},
	}), encoding="utf-8")
	rows = "- insert:\n    - id: 1c-contour\n      name: 'dsh-1c-contour'\n"
	if legacy_preset:
		rows += PRESET_ROW
	(package / "cordis.patch.yml").write_text(rows, encoding="utf-8")
	if skills:
		os.symlink(REPO / "skills", package / "skills")
		os.symlink(REPO / "commands", package / "commands")
	else:
		(package / "skills").mkdir()
		(package / "commands").mkdir()
	return package


def write_unica(fx: Fixture, *, skills: int = 50, versions=None,
                bootstrap: str = "#!/bin/sh\nexit 0\n") -> Path:
	"""Бандл `@ingvarconsulting/unica` в профиле: манифест, bootstrap, скиллы.

	Версии — из unica.yaml (единственный носитель поставки); расхождение
	задаётся явно через `versions`.
	"""
	values = load_unica_versions()
	values.update(versions or {})
	plugin = fx.dsh / "profiles" / "web" / "node_modules" / UNICA
	plugin.mkdir(parents=True)
	(plugin / "package.json").write_text(json.dumps(
		{"name": UNICA, "version": values["unica"]}), encoding="utf-8")
	artifacts = {}
	for name in ("unica", "bsl-analyzer", "v8-runner"):
		targets = {}
		for tname in ("linux-x64", "darwin-arm64", "win-x64"):
			asset_sha = hashlib.sha256(
				f"{name}:{values[name]}:{tname}:asset".encode()).hexdigest()
			paths = ([f"bin/{tname}/unica", "third-party/manifest.json"]
			         if name == "unica"
			         else ([f"{name}-bin", "LICENSE"] if name == "v8-runner"
			               else [name]))
			targets[tname] = {
				"asset": {"sha256": asset_sha},
				"files": [{"path": p, "executable": p == paths[0]}
				          for p in paths],
			}
		artifacts[name] = {"version": values[name], "targets": targets}
	(plugin / "runtime-manifest.json").write_text(json.dumps({
		"schemaVersion": 2,
		"release": {"tag": values["tag"]},
		"artifacts": artifacts,
	}, ensure_ascii=False), encoding="utf-8")
	name = "unica-bootstrap.exe" if sys.platform.startswith("win") else "unica-bootstrap"
	platform_dir = {"linux": "linux-x64", "darwin": "darwin-arm64",
	                "win32": "win-x64"}[sys.platform]
	entry = plugin / "bootstrap" / "bin" / platform_dir / name
	entry.parent.mkdir(parents=True)
	entry.write_text(bootstrap, encoding="utf-8")
	entry.chmod(0o755)
	skills_dir = plugin / "skills"
	skills_dir.mkdir()
	for index in range(skills):
		skill = skills_dir / f"skill-{index:02d}" / "SKILL.md"
		skill.parent.mkdir()
		skill.write_text(f"---\nname: skill-{index:02d}\n---\n", encoding="utf-8")
	return plugin


def runtime_target() -> str:
	return {"linux": "linux-x64", "darwin": "darwin-arm64",
	        "win32": "win-x64"}[sys.platform]


def write_runtime_cache(fx: Fixture) -> Path:
	"""Раскладывает в кэш фикстуры все файлы и `.ready.json` из её манифеста."""
	plugin = fx.dsh / "profiles" / "web" / "node_modules" / UNICA
	manifest = json.loads((plugin / "runtime-manifest.json").read_text(encoding="utf-8"))
	cache = fx.dsh / "unica" / "runtimes"
	tname = runtime_target()
	for name, spec in manifest["artifacts"].items():
		tspec = spec["targets"][tname]
		asset_sha = tspec["asset"]["sha256"]
		folder = cache / name / f"{spec['version']}--{asset_sha}" / tname
		for entry in tspec["files"]:
			target_file = folder / entry["path"]
			target_file.parent.mkdir(parents=True, exist_ok=True)
			target_file.write_text(f"stub {name}\n", encoding="utf-8")
		(folder / ".ready.json").write_text(json.dumps({
			"artifact": name,
			"version": spec["version"],
			"target": tname,
			"assetSha256": asset_sha,
		}, ensure_ascii=False), encoding="utf-8")
	return cache


UNICA_VERBS = ("view", "apply", "resolve", "search", "check", "diff", "run",
               "docs", "dependencies.install", "task.get", "task.result",
               "task.cancel")


def handshake(fx: Fixture, version: str, marker: str = "",
              verbs=UNICA_VERBS) -> str:
	"""Bootstrap бандла, отвечающий на MCP-handshake названной версией."""
	tools = ",".join(json.dumps({"name": f"unica.{verb}"}) for verb in verbs)
	line1 = ('{"jsonrpc":"2.0","id":1,"result":{"serverInfo":{"version":"'
	         + version + '"}}}')
	line2 = f'{{"jsonrpc":"2.0","id":2,"result":{{"tools":[{tools}]}}}}'
	touch = f'printf run > "$HOME/{marker}"\n' if marker else ""
	return f"#!/bin/sh\n{touch}printf '%s\\n' '{line1}' '{line2}'\n"


def write_install(fx: Fixture, package: Path, *, selected: str = "standard",
                  bundle: bool = True, unica: bool = True,
                  unica_skills: int = 50, unica_versions=None,
                  unica_bootstrap=None, cache: bool = True) -> None:
	profile = fx.dsh / "profiles" / "web"
	(profile / "node_modules").mkdir(parents=True, exist_ok=True)
	dependencies = {BUNDLE: f"link:{package}"}
	bundles = ["@deepseek-ai/dsh-base"] + ([BUNDLE] if bundle else [])
	if unica:
		dependencies[UNICA] = load_unica_versions()["unica"]
		bundles.append(UNICA)
	(profile / "package.json").write_text(json.dumps({
		"name": "dsh-profile-web",
		"private": True,
		"dependencies": dependencies,
		"dsh": {"profile": {"bundles": bundles}},
	}), encoding="utf-8")
	if bundle:
		os.symlink(package, profile / "node_modules" / BUNDLE)
	patch = ""
	if selected:
		patch = ("- id: agent-preset-registry\n"
		         "  name: '@deepseek-ai/dsh-agent-preset-registry'\n"
		         "  config:\n"
		         f"    selectedDefault: '{selected}'\n")
	(profile / "cordis.patch.yml").write_text(patch, encoding="utf-8")
	if unica:
		write_unica(fx, skills=unica_skills, versions=unica_versions,
		            bootstrap=unica_bootstrap or "#!/bin/sh\nexit 0\n")
		if cache:
			write_runtime_cache(fx)


V8PROJECT = "workPath: build\nformat: DESIGNER\nsource-set:\n  - name: main\n    type: CONFIGURATION\n    path: src/cf\n"
V8LOCAL = ("infobases:\n  origin:\n    connection: 'File=build/ib'\n"
           "providers:\n"
           "  push: ibcmd\n"
           "  pull: ibcmd\n"
           "  download: ibcmd\n"
           "  make: ibcmd\n"
           "  infobase.create: ibcmd\n"
           "  infobase.dump: ibcmd\n"
           "  infobase.restore: ibcmd\n"
           "  extensions: ibcmd\n")


def local_with_platform(path: str, *, version: str = "8.3.27.1859",
                        strict: bool = True) -> str:
	"""Local-слой с пином `tools.platform`: так пин объявляет проект."""
	lines = [V8LOCAL.rstrip("\n"), "tools:", "  platform:",
	         f'    version: "{version}"']
	if strict:
		lines.append("    strict: true")
	lines.append(f'    path: "{path}"')
	return "\n".join(lines) + "\n"


def write_project(fx: Fixture, *, contour=None,
                  local=None, topology: bool = True, v8local=None,
                  db_url: str = "http://127.0.0.1:1/mcp",
                  db_channel: str = "") -> Path:
	root = fx.project
	data = root / ".dsh/1c"
	(data / "testpilot").mkdir(parents=True, exist_ok=True)
	(data / "contour").write_text("test\n", encoding="utf-8")
	# Стиль-движок и платформа — заглушки: раздел project чист до проверки
	# реестра, иначе ранние WARN перехватывают код раздела.
	style = data / "skills" / "1c-bsl-code-style" / "scripts" / "bsl_style_check.py"
	style.parent.mkdir(parents=True, exist_ok=True)
	style.write_text("# stub\n", encoding="utf-8")
	platform = root / "tools" / "1cv8"
	platform.parent.mkdir(parents=True, exist_ok=True)
	platform.write_text("", encoding="utf-8")
	(data / "contour.json").write_text(json.dumps(
		contour if contour is not None else {
			"1c_db": ({"url": db_url, "channel": db_channel} if db_channel
			          else {"url": db_url}),
			"1c": {"platform": {"path": str(platform)}}}),
		encoding="utf-8")
	if local is not None:
		(data / "contour.local.json").write_text(json.dumps(local), encoding="utf-8")
	(data / "testpilot" / "profiles.yaml").write_text("profiles: {}\n", encoding="utf-8")
	(root / "v8project.yaml").write_text(V8PROJECT, encoding="utf-8")
	(root / "v8project.local.yaml").write_text(
		v8local if v8local is not None else V8LOCAL, encoding="utf-8")
	if topology:
		for relative in ("src/cf", "src/cfe", "src/epf", "src/erf", "tools", "vendor",
		                 "tests/e2e"):
			(root / relative).mkdir(parents=True, exist_ok=True)
		for relative in ("packagedef", "AGENTS.md", ".gitignore", ".gitattributes"):
			(root / relative).write_text("", encoding="utf-8")
	return root


STUB_SOURCE = '''"""Стаб прокси тулкита: `/mcp` жив, `/1c/status` отвечает по режиму."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

MODE = os.environ.get("STUB_MODE", "channels")
NO_CLIENT = {item for item in os.environ.get("STUB_NO_CLIENT", "").split(",") if item}
FRESH = "2026-01-01T00:00:00+00:00"


class Handler(BaseHTTPRequestHandler):
    def _reply(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        split = urlsplit(self.path)
        log = os.environ.get("STUB_LOG", "")
        if log:
            with open(log, "a", encoding="utf-8") as handle:
                handle.write(self.path + "\\n")
        if split.path == "/1c/status":
            if MODE == "missing":
                self._reply(404, {})
                return
            channel = (parse_qs(split.query).get("channel") or ["default"])[0]
            last_seen = None if channel in NO_CLIENT else FRESH
            self._reply(200, {"version": 1, "channel": channel,
                              "last_seen_at": last_seen,
                              "last_seen_seconds_ago": None if last_seen is None else 5})
            return
        self._reply(200, {})

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("127.0.0.1", int(os.environ["PORT"])), Handler).serve_forever()
'''


def free_port() -> int:
	"""Свободный порт 127.0.0.1: стаб не зависит от занятости портов машины."""
	with socket.socket() as probe:
		probe.bind(("127.0.0.1", 0))
		return probe.getsockname()[1]


class ProxyStub:
	"""Прокси тулкита на 127.0.0.1: `/mcp` жив, `/1c/status` — по режиму.

	Приём — как в tests/test_start_1c_db.py: отдельный python-сервер на
	свободном порту, порт и режим — переменными окружения. `no_client` —
	каналы, которые не опрашиваются (`last_seen_at: null`), `mode=missing`
	— эндпоинт не прокси тулкита (404).
	"""

	def __init__(self, script: Path, mode: str = "channels", no_client=(),
	             log=None):
		self.port = free_port()
		self.log = log
		self.proc = subprocess.Popen(
			[sys.executable, str(script)],
			env=dict(os.environ, PORT=str(self.port), STUB_MODE=mode,
			         STUB_NO_CLIENT=",".join(no_client),
			         STUB_LOG=str(log) if log else ""),
			stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
		deadline = time.monotonic() + 10
		while time.monotonic() < deadline:
			with socket.socket() as probe:
				if probe.connect_ex(("127.0.0.1", self.port)) == 0:
					return
			time.sleep(0.05)
		self.close()
		raise RuntimeError(f"стаб не поднялся на порту {self.port}")

	def url(self, channel: str = "") -> str:
		url = f"http://127.0.0.1:{self.port}/mcp"
		return f"{url}?channel={channel}" if channel else url

	def close(self) -> None:
		self.proc.terminate()
		try:
			self.proc.wait(timeout=10)
		except subprocess.TimeoutExpired:
			self.proc.kill()


def failing(report: dict) -> list:
	"""Разделы в FAIL и их коды."""
	return sorted((name, report[name]["code"]) for name in
	              ("bundle", "delivery", "skills", "mcp", "layout", "project", "state")
	              if report[name]["status"] == "fail")


def server_of(report: dict, name: str) -> dict:
	"""Запись сервера в `--json` по имени; пустой словарь — записи нет."""
	for item in report["mcp"]["servers"] or []:
		if isinstance(item, dict) and item.get("name") == name:
			return item
	return {}


def write_registry(fx: Fixture, entry=None, raw=None) -> Path:
	"""Реестр проектов в корне состояния фикстуры (умолчание HOME)."""
	path = fx.home / ".dsh" / "state" / "1c" / "projects.json"
	path.parent.mkdir(parents=True, exist_ok=True)
	if raw is not None:
		path.write_text(raw, encoding="utf-8")
		return path
	if entry is None:
		entry = {"path": str(fx.project), "layout": "dsh",
		         "contour_version": "9.9.9", "migrated_at": "2026-11-12"}
	path.write_text(json.dumps({"version": 1,
	                            "projects": {str(fx.project): entry}},
	                           ensure_ascii=False), encoding="utf-8")
	return path


def t5_fixture(tmp: Path, name: str) -> Fixture:
	"""Фикстура Т5: установка контура, проект и маркер test как у здоровой."""
	fx = Fixture(tmp / name)
	make_testpilot(fx)
	write_install(fx, make_package(tmp / name / "pkgsrc"))
	write_project(fx)
	return fx


def t3_fixture(tmp: Path, name: str, **testpilot_kwargs) -> Fixture:
	"""Фикстура Т3: установка, проект и тестовое окружение testpilot."""
	fx = Fixture(tmp / name)
	make_testpilot(fx, **testpilot_kwargs)
	write_install(fx, make_package(tmp / name / "pkgsrc"))
	write_project(fx)
	return fx


def make_worktree(root: Path) -> None:
	"""Подпись git-ворктри: `.git` — файл (канон isWorktree)."""
	(root / ".git").write_text(f"gitdir: {root}.git\n", encoding="utf-8")


def write_local(fx: Fixture, *, root=None, url="http://127.0.0.1:1/mcp"):
	"""Факт url в contour.local.json; `root=None` — унаследованная копия."""
	layer = {"url": url, "desired_url": url}
	if root is not None:
		layer["root"] = str(Path(root).resolve())
	(fx.project / ".dsh" / "1c" / "contour.local.json").write_text(
		json.dumps({"1c_db": layer}), encoding="utf-8")


def make_owner(base: Path, name: str = "owner",
               url="http://127.0.0.1:2/mcp", channel=None) -> Path:
	"""Проект-владелец шаринга: входы контура и v8project.yaml."""
	owner = (base / name).resolve()
	(owner / ".dsh" / "1c").mkdir(parents=True)
	layer = {"url": url}
	if channel:
		layer["channel"] = channel
	(owner / ".dsh" / "1c" / "contour.json").write_text(
		json.dumps({"1c_db": layer}), encoding="utf-8")
	(owner / "v8project.yaml").write_text(
		"workPath: build\nformat: DESIGNER\n", encoding="utf-8")
	return owner


def git_init(root: Path) -> None:
	result = subprocess.run(["git", "init", "-q", "-b", "main", str(root)],
	                        capture_output=True, text=True)
	if result.returncode != 0:
		raise RuntimeError(result.stderr)


def env_with_git(fx: Fixture) -> dict:
	"""PATH с git: фикстура иначе видит только свой bin."""
	git_bin = shutil.which("git")
	if git_bin is None:
		return {"PATH": str(fx.bin)}
	return {"PATH": f"{Path(git_bin).parent}:{fx.bin}"}


def write_registry_roots(fx: Fixture, roots) -> Path:
	"""Реестр парка: запись на каждый корень (миграционная сводка doctor)."""
	path = fx.home / ".dsh" / "state" / "1c" / "projects.json"
	path.parent.mkdir(parents=True, exist_ok=True)
	projects = {
		str(root): {"path": str(root), "layout": "dsh",
		            "contour_version": "9.9.9", "migrated_at": "2026-11-12"}
		for root in roots
	}
	path.write_text(json.dumps({"version": 1, "projects": projects},
	                           ensure_ascii=False), encoding="utf-8")
	return path


def main() -> int:
	with tempfile.TemporaryDirectory() as tmp:
		# ── 1. Здоровая установка: exit 0, --json с шестью полями ──
		fx = Fixture(Path(tmp) / "healthy")
		make_testpilot(fx)
		write_install(fx, make_package(Path(tmp) / "healthy" / "pkgsrc"),
		              unica_bootstrap=handshake(fx, load_unica_versions()["unica"],
		                                        "ping-ran"))
		write_project(fx)
		registry = write_registry(fx)
		health = fx.report()
		data = health["data"]
		r = health["result"]
		check("здоровая установка — exit 0", r.returncode == 0, r.stdout[-600:])
		check("--json валиден и без человеческих строк",
		      r.stdout.lstrip().startswith("{") and isinstance(data, dict), r.stdout[:200])
		for field in ("bundle", "delivery", "skills", "mcp", "layout", "project"):
			check(f"--json содержит поле {field}", field in data, sorted(data))
		check("--json: bundle ok с профилем и одной хост-строкой",
		      data["bundle"]["status"] == "ok" and data["bundle"]["profile"] == "web"
		      and data["bundle"]["rows"] == ["1c-contour"], json.dumps(data["bundle"]))
		check("--json: доставка хостом, умолчание standard не требуется",
		      data["delivery"]["status"] == "ok"
		      and data["delivery"]["row"] == "1c-contour"
		      and data["delivery"]["default"] == "standard", json.dumps(data["delivery"]))
		check("--json: скиллов 16 из 16", data["skills"]["found"] == 16
		      and data["skills"]["expected"] == 16, json.dumps(data["skills"]))
		check("--json: бандл Unica — манифест по yaml и 50 скиллов",
		      data["mcp"]["unicaSkills"] == 50
		      and any("скиллы Unica в бандле: 50" in item
		              for item in data["mcp"]["messages"] or []),
		      json.dumps(data["mcp"], ensure_ascii=False)[:600])
		check("--no-ping не запускает bootstrap бандла",
		      not (fx.home / "ping-ran").exists(), "bootstrap запускался")
		# spec: 02-doctor-channel.md, критерий 4 — mcp.db-down не обещает
		# «инструменты недоступны», а называет бюджет реконнекта HTTP-строк.
		down = [item for item in (data["mcp"]["messages"] or [])
		        if "1c-db не отвечает" in item]
		check("mcp.db-down называет бюджет реконнекта, ложного обещания нет",
		      len(down) == 1 and "≈57 мин" in down[0]
		      and "в сессии недоступны" not in down[0],
		      json.dumps(down, ensure_ascii=False)[:600])
		check("--json: раскладка .dsh/1c", data["layout"]["dir"] == ".dsh/1c",
		      json.dumps(data["layout"]))
		check("здоровая установка — ни одного FAIL", not failing(data), failing(data))
		check("реестр: запись совпадает с фактом — project ok",
		      data["project"]["status"] == "ok"
		      and data["project"]["registry"] == "ok",
		      json.dumps(data["project"])[:400])
		recorded = json.loads(registry.read_text(encoding="utf-8"))
		doctor_field = recorded["projects"][str(fx.project)].get("doctor", {})
		check("реестр: doctor дописал свой вердикт",
		      doctor_field.get("status") == data["status"]
		      and isinstance(doctor_field.get("checked_at"), str),
		      str(doctor_field))
		human = fx.run()
		check("здоровая установка — человеческий вывод без FAIL",
		      "FAIL" not in human.stdout and "итог: зелёный" in human.stdout,
		      human.stdout[-800:])

		# ── 1a0. Т3: doctor проверяет окружение testpilot резолвером ──
		# spec: docs/plans/worktree-test-python.md#Г5 — OK с путём,
		# источником, импортами и командой; --json несёт
		# python/pythonSource у сервера 1c-testpilot.
		tp_server = server_of(data, "1c-testpilot")
		expected_python = str(python_of(fx))
		expected_command = (f'cd "{fx.project}" && bash '
		                    f'"{REPO / "scripts" / "run_e2e.sh"}" '
		                    f'[профиль] [TESTS…]')
		ready_lines = [item for item in (data["mcp"]["messages"] or [])
		               if "импорт pytest, onec_db, testpilot" in item]
		check("Т3: готовое окружение — OK с путём, источником, импортами и командой",
		      len(ready_lines) == 1
		      and expected_python in ready_lines[0]
		      and "(venv)" in ready_lines[0]
		      and expected_command in ready_lines[0]
		      and str(fx.home / ".local" / "bin" / "1c-testpilot")
		      in ready_lines[0],
		      json.dumps(ready_lines, ensure_ascii=False)[:800])
		check("Т3: --json у 1c-testpilot поля python/pythonSource",
		      tp_server.get("python") == expected_python
		      and tp_server.get("pythonSource") == "venv"
		      and tp_server.get("state") == "ok",
		      json.dumps(tp_server, ensure_ascii=False))
		check("Т3: человеческий вывод называет интерпретатор и команду",
		      expected_python in human.stdout
		      and expected_command in human.stdout,
		      human.stdout[-1200:])

		# Отсутствующий интерпретатор: источников нет — отказ с путём,
		# источником «не задано» и подсказкой установки.
		fx_no_py = t3_fixture(Path(tmp), "t3-no-python")
		python_of(fx_no_py).unlink()
		missing_python = str(python_of(fx_no_py))
		no_py = fx_no_py.report()
		no_py_mcp = no_py["data"]["mcp"]
		check("Т3: отсутствующий интерпретатор — FAIL с путём и источником",
		      no_py["result"].returncode == 1
		      and ("mcp", "mcp.testpilot-python") in failing(no_py["data"])
		      and missing_python in (no_py_mcp["message"] or "")
		      and "не задано" in (no_py_mcp["message"] or "")
		      and "scripts/install_testpilot.sh" in (no_py_mcp["message"] or ""),
		      json.dumps(no_py_mcp, ensure_ascii=False)[:900])

		# Неисполняемый интерпретатор в ключе при живом стандартном venv:
		# отказ без подмены, python/pythonSource в JSON — негодный кандидат.
		fx_bad_python = t3_fixture(Path(tmp), "t3-bad-python")
		bad_python = Path(tmp) / "t3-bad-python" / "pythons" / "bad-python"
		bad_python.parent.mkdir(parents=True, exist_ok=True)
		bad_python.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
		bad_python.chmod(0o644)
		set_python_key(fx_bad_python.project, str(bad_python))
		bad_py = fx_bad_python.report()
		bad_py_mcp = bad_py["data"]["mcp"]
		bad_py_server = server_of(bad_py["data"], "1c-testpilot")
		check("Т3: неисполняемый путь ключа — FAIL с путём и источником",
		      bad_py["result"].returncode == 1
		      and ("mcp", "mcp.testpilot-python") in failing(bad_py["data"])
		      and str(bad_python) in (bad_py_mcp["message"] or "")
		      and ".dsh/1c/contour.json: 1c.testpilot.python"
		      in (bad_py_mcp["message"] or "")
		      and "не исполняется" in (bad_py_mcp["message"] or ""),
		      json.dumps(bad_py_mcp, ensure_ascii=False)[:900])
		check("Т3: явно невалидный путь при живом venv не подменён",
		      bad_py_server.get("python") == str(bad_python)
		      and bad_py_server.get("pythonSource")
		      == ".dsh/1c/contour.json: 1c.testpilot.python"
		      and str(python_of(fx_bad_python)) != bad_py_server.get("python"),
		      json.dumps(bad_py_server, ensure_ascii=False))

		# Отсутствие каждого из модулей pytest, onec_db, testpilot — свой
		# FAIL с именем модуля и подсказкой установки.
		for index, module in enumerate(("pytest", "onec_db", "testpilot")):
			fx_module = t3_fixture(Path(tmp), f"t3-no-{module}",
			                       fail_modules=(module,))
			module_rep = fx_module.report()
			module_mcp = module_rep["data"]["mcp"]
			check(f"Т3: нет модуля {module} — FAIL с модулем и подсказкой",
			      module_rep["result"].returncode == 1
			      and ("mcp", "mcp.testpilot-python-imports")
			      in failing(module_rep["data"])
			      and f"нет модулей: {module}" in (module_mcp["message"] or "")
			      and "scripts/install_testpilot.sh"
			      in (module_mcp["message"] or "")
			      and str(python_of(fx_module))
			      in (module_mcp["message"] or ""),
			      json.dumps(module_mcp, ensure_ascii=False)[:900])
			module_server = server_of(module_rep["data"], "1c-testpilot")
			check(f"Т3: нет модуля {module} — JSON несёт кандидата",
			      module_server.get("python") == str(python_of(fx_module))
			      and module_server.get("pythonSource") == "venv"
			      and module_server.get("state") == "missing",
			      json.dumps(module_server, ensure_ascii=False))

		# Скрипт testpilot отсутствует или не читается — FAIL с путём и
		# источником, без трейсбека.
		fx_no_script = t3_fixture(Path(tmp), "t3-no-script")
		script_path = fx_no_script.home / ".local" / "bin" / "1c-testpilot"
		script_path.unlink()
		no_script = fx_no_script.report()
		no_script_mcp = no_script["data"]["mcp"]
		check("Т3: скрипт testpilot отсутствует — FAIL с путём и источником",
		      no_script["result"].returncode == 1
		      and ("mcp", "mcp.testpilot-missing") in failing(no_script["data"])
		      and str(script_path) in (no_script_mcp["message"] or "")
		      and "~/.local/bin/1c-testpilot" in (no_script_mcp["message"] or ""),
		      json.dumps(no_script_mcp, ensure_ascii=False)[:900])

		fx_raw_script = t3_fixture(Path(tmp), "t3-raw-script")
		raw_script = fx_raw_script.home / ".local" / "bin" / "1c-testpilot"
		raw_script.chmod(0o000)
		try:
			raw_rep = fx_raw_script.report()
		finally:
			raw_script.chmod(0o755)
		raw_mcp = raw_rep["data"]["mcp"]
		check("Т3: скрипт testpilot не читается — FAIL с путём и источником",
		      raw_rep["result"].returncode == 1
		      and ("mcp", "mcp.testpilot-script-unreadable")
		      in failing(raw_rep["data"])
		      and str(raw_script) in (raw_mcp["message"] or "")
		      and "~/.local/bin/1c-testpilot" in (raw_mcp["message"] or ""),
		      json.dumps(raw_mcp, ensure_ascii=False)[:900])

		# Пробный `--help` выбранным Python с ненулевым кодом — FAIL с путём
		# скрипта, его источником и интерпретатором.
		fx_probe = t3_fixture(Path(tmp), "t3-probe")
		probe_script = make_testpilot(fx_probe, fail_help=True)
		probe_rep = fx_probe.report(
			extra_env={"DSH_1C_TESTPILOT": str(probe_script)})
		probe_mcp = probe_rep["data"]["mcp"]
		probe_server = server_of(probe_rep["data"], "1c-testpilot")
		check("Т3: пробный --help с ненулевым кодом — FAIL",
		      probe_rep["result"].returncode == 1
		      and ("mcp", "mcp.testpilot-script") in failing(probe_rep["data"])
		      and str(probe_script) in (probe_mcp["message"] or "")
		      and "DSH_1C_TESTPILOT" in (probe_mcp["message"] or "")
		      and str(python_of(fx_probe)) in (probe_mcp["message"] or "")
		      and "--help" in (probe_mcp["message"] or ""),
		      json.dumps(probe_mcp, ensure_ascii=False)[:1000])
		check("Т3: FAIL пробного скрипта — state сервера не ok",
		      probe_server.get("state") == "down",
		      json.dumps(probe_server, ensure_ascii=False))

		# Пробный --help не завершается — таймаут даёт причину отказа
		# (таймаут doctor для теста короткий: подменяем константу).
		hang_dir = Path(tmp) / "t3-timeout"
		hang_dir.mkdir(parents=True)
		hang_python = hang_dir / "python"
		hang_python.write_text(
			"#!/bin/sh\nif [ \"$2\" = \"--help\" ]; then sleep 5; fi\nexit 0\n",
			encoding="utf-8")
		hang_python.chmod(0o755)
		hang_script = hang_dir / "1c-testpilot"
		hang_script.write_text("# testpilot\n", encoding="utf-8")
		probe_helper = getattr(
			doctor_module, "_testpilot_script_problem", None)
		if probe_helper is None \
				or not hasattr(doctor_module, "TESTPILOT_PROBE_TIMEOUT"):
			check("Т3: пробный --help с таймаутом — FAIL по таймауту",
			      False, "в doctor нет проверки скрипта testpilot с таймаутом")
		else:
			saved_timeout = doctor_module.TESTPILOT_PROBE_TIMEOUT
			doctor_module.TESTPILOT_PROBE_TIMEOUT = 0.2
			try:
				started = time_module.monotonic()
				timeout_problem = probe_helper(
					str(hang_python), hang_script)
				elapsed = time_module.monotonic() - started
			finally:
				doctor_module.TESTPILOT_PROBE_TIMEOUT = saved_timeout
			check("Т3: пробный --help с таймаутом — FAIL по таймауту",
			      isinstance(timeout_problem, str)
			      and "не уложился" in timeout_problem
			      and "0.2" in timeout_problem
			      and elapsed < 3,
			      f"problem={timeout_problem!r}, elapsed={elapsed:.2f}")

		# Битый contour.json — FAIL с именем файла (отказ резолвера).
		fx_broken_contour = t3_fixture(Path(tmp), "t3-broken-contour")
		(fx_broken_contour.project / ".dsh/1c/contour.json").write_text(
			"{not json\n", encoding="utf-8")
		broken_contour = fx_broken_contour.report()
		broken_messages = broken_contour["data"]["mcp"]["messages"] or []
		check("Т3: битый contour.json — FAIL с именем файла",
		      broken_contour["result"].returncode == 1
		      and any("интерпретатор testpilot" in item
		              and ".dsh/1c/contour.json" in item
		              and "не разобран" in item for item in broken_messages),
		      json.dumps(broken_messages, ensure_ascii=False)[:1000])

		# ── 1a. Команда testpilot только в PATH — диагностическая ветка резолва ──
		fx_pathbin = Fixture(Path(tmp) / "pathbin")
		make_python(fx_pathbin)
		pathbin = fx_pathbin.bin / "1c-testpilot"
		pathbin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
		pathbin.chmod(0o755)
		write_install(fx_pathbin, make_package(Path(tmp) / "pathbin" / "pkgsrc"))
		write_project(fx_pathbin)
		pathbin_human = fx_pathbin.run()
		check("testpilot только в PATH — резолвится, без FAIL mcp",
		      f"1c-testpilot: {pathbin}" in pathbin_human.stdout
		      and "FAIL mcp:" not in pathbin_human.stdout,
		      pathbin_human.stdout[-500:])
		guard = DOCTOR.read_text(encoding="utf-8")

		# ── 1b. Профили testpilot: base резолвится от каталога файла ──
		# spec: tickets/dsh-contour/T12-testpilot-profile-check.md — критерий 1
		# invariant: T12 — критерий 2 (серверные и профили без base не FAIL)
		profile_cases = (
			("битый относительный",
			 "profiles:\n  main:\n    base: ../../build/ib\n    desktop: isolated\n",
			 "fail", ".dsh/build/ib"),
			("битый с inline-комментарием",
			 "profiles:\n  main:\n    base: ../../build/ib  # от каталога файла\n"
			 "    desktop: isolated\n", "fail", ".dsh/build/ib"),
			("два битых профиля",
			 "profiles:\n  main:\n    base: ../../build/ib\n    desktop: isolated\n"
			 "  visible:\n    base: ../../../missing\n    desktop: isolated\n",
			 "fail", "missing"),
			("правильный относительный",
			 "profiles:\n  main:\n    base: ../../../build/ib\n    desktop: isolated\n",
			 "ok", ""),
			("правильный абсолютный", "profiles:\n  main:\n    base: __ABS__\n"
			 "    desktop: isolated\n", "ok", ""),
			("server: true",
			 "profiles:\n  main:\n    base: my_ib\n    server: true\n", "ok", ""),
			("серверная строка",
			 "profiles:\n  main:\n    base: v56\\\\base\n", "ok", ""),
			("без base", "profiles:\n  main:\n    user: Тестировщик\n", "ok", ""),
		)
		for index, (label, text, expect, suffix) in enumerate(profile_cases):
			fx_prof = Fixture(Path(tmp) / f"profile-base-{index}")
			make_testpilot(fx_prof)
			write_install(fx_prof, make_package(Path(tmp) / f"profile-base-{index}" / "pkgsrc"))
			write_project(fx_prof)
			(fx_prof.project / "build" / "ib").mkdir(parents=True, exist_ok=True)
			if "__ABS__" in text:
				text = text.replace("__ABS__",
				                    str(fx_prof.project / "build" / "ib"))
			profiles = fx_prof.project / ".dsh/1c/testpilot/profiles.yaml"
			profiles.write_text(text, encoding="utf-8")
			rep = fx_prof.report()
			mcp = rep["data"]["mcp"]
			if expect == "fail":
				check(f"профиль testpilot — {label}: FAIL mcp.testpilot-base",
				      rep["result"].returncode == 1
				      and ("mcp", "mcp.testpilot-base") in failing(rep["data"]),
				      rep["result"].stdout[-500:])
				listed = mcp["profiles"] or []
				check(f"профиль testpilot — {label}: поля профиля согласованы",
				      isinstance(listed, list) and len(listed) >= 1
				      and all({"profile", "base", "resolved"} <= set(item) for item in listed)
				      and str(listed[-1]["resolved"]).endswith(suffix),
				      json.dumps(mcp, ensure_ascii=False)[:600])
				check(f"профиль testpilot — {label}: имя и сырой base в тексте",
				      all(item["profile"] in (mcp["message"] or "")
				          and item["base"] in (mcp["message"] or "") for item in listed),
				      (mcp["message"] or "")[:500])
			else:
				check(f"профиль testpilot — {label}: rc 0 и не FAIL",
				      rep["result"].returncode == 0 and mcp["status"] != "fail",
				      json.dumps(mcp, ensure_ascii=False)[:500])

		# spec: agent-display-sandbox T2 — критерий 2 (doctor desktop)
		# ── 1b2. T2: desktop профиля с файловой базой ──
		desktop_cases = (
			("нет ключа", "    base: ../../../build/ib\n", "fail"),
			("desktop: default", "    base: ../../../build/ib\n"
			 "    desktop: default\n", "fail"),
			("desktop: isolated", "    base: ../../../build/ib\n"
			 "    desktop: isolated\n", "ok"),
			("server без ключа", "    base: my_ib\n    server: true\n", "ok"),
		)
		for index, (label, body, expect) in enumerate(desktop_cases):
			fx_d = Fixture(Path(tmp) / f"profile-desktop-{index}")
			make_testpilot(fx_d)
			write_install(fx_d, make_package(Path(tmp) / f"profile-desktop-{index}" / "pkgsrc"))
			write_project(fx_d)
			(fx_d.project / "build" / "ib").mkdir(parents=True, exist_ok=True)
			(fx_d.project / ".dsh/1c/testpilot/profiles.yaml").write_text(
				"profiles:\n  main:\n" + body, encoding="utf-8")
			rep = fx_d.report()
			if expect == "fail":
				check(f"T2 desktop — {label}: FAIL mcp.testpilot-desktop",
				      rep["result"].returncode == 1
				      and ("mcp", "mcp.testpilot-desktop") in failing(rep["data"])
				      and "«main»" in (rep["data"]["mcp"]["message"] or "")
				      and "desktop: isolated" in (rep["data"]["mcp"]["message"] or ""),
				      rep["result"].stdout[-500:])
			else:
				check(f"T2 desktop — {label}: не FAIL",
				      rep["result"].returncode == 0
				      and ("mcp", "mcp.testpilot-desktop") not in failing(rep["data"]),
				      json.dumps(rep["data"]["mcp"], ensure_ascii=False)[:500])

		# spec: agent-display-sandbox T2 — критерий 4 (живость адреса)
		# ── 1b3. T2: живость 1c.display.visible ──
		fx_vis = Fixture(Path(tmp) / "visible-dead")
		make_testpilot(fx_vis)
		write_install(fx_vis, make_package(Path(tmp) / "visible-dead" / "pkgsrc"))
		write_project(fx_vis)
		(fx_vis.project / ".dsh/1c/contour.local.json").write_text(
			'{"1c": {"display": {"visible": ":999"}}}', encoding="utf-8")
		vis = fx_vis.report()
		check("T2 display — мёртвый адрес: FAIL mcp.display-visible с адресом",
		      vis["result"].returncode == 1
		      and ("mcp", "mcp.display-visible") in failing(vis["data"])
		      and ":999" in (vis["data"]["mcp"]["message"] or "")
		      and isinstance(vis["data"]["mcp"].get("live"), list),
		      vis["result"].stdout[-600:])

		fx_none = Fixture(Path(tmp) / "visible-absent")
		make_testpilot(fx_none)
		write_install(fx_none, make_package(Path(tmp) / "visible-absent" / "pkgsrc"))
		write_project(fx_none)
		none = fx_none.report()
		check("T2 display — ключа нет: WARN, не FAIL",
		      none["result"].returncode == 0
		      and any("1c.display.visible не задан" in item
		              for item in (none["data"]["mcp"]["messages"] or [])),
		      json.dumps(none["data"]["mcp"], ensure_ascii=False)[:500])

		# ── 1b4. T2: legacy/битый/нечитаемый видимый адрес ──
		fx_legacy = Fixture(Path(tmp) / "visible-legacy")
		make_testpilot(fx_legacy)
		write_install(fx_legacy, make_package(Path(tmp) / "visible-legacy" / "pkgsrc"))
		write_project(fx_legacy)
		(fx_legacy.project / ".dsh/1c/contour.json").write_text(
			'{"1c": {"display": {"visible": ":999"}}}', encoding="utf-8")
		legacy = fx_legacy.report()
		check("T2 display — ключ в contour.json: WARN о переносе и FAIL мёртвого",
		      legacy["result"].returncode == 1
		      and ("mcp", "mcp.display-visible") in failing(legacy["data"])
		      and any("перенеси в contour.local.json" in item
		              for item in (legacy["data"]["mcp"]["messages"] or [])),
		      legacy["result"].stdout[-600:])

		fx_unread = Fixture(Path(tmp) / "visible-unreadable")
		make_testpilot(fx_unread)
		write_install(fx_unread, make_package(Path(tmp) / "visible-unreadable" / "pkgsrc"))
		write_project(fx_unread)
		(fx_unread.project / ".dsh/1c/contour.local.json").write_text(
			"{not json", encoding="utf-8")
		unread = fx_unread.report()
		check("T2 display — нечитаемый local: fail-closed mcp.records, не трейсбек",
		      unread["result"].returncode == 1
		      and ("mcp", "mcp.records") in failing(unread["data"])
		      and "не разобран" in (unread["data"]["mcp"]["message"] or ""),
		      json.dumps(unread["data"]["mcp"], ensure_ascii=False)[:800])

		fx_bad = Fixture(Path(tmp) / "visible-bad")
		make_testpilot(fx_bad)
		write_install(fx_bad, make_package(Path(tmp) / "visible-bad" / "pkgsrc"))
		write_project(fx_bad)
		(fx_bad.project / ".dsh/1c/contour.local.json").write_text(
			'{"1c": {"display": {"visible": ":x"}}}', encoding="utf-8")
		bad = fx_bad.report()
		check("T2 display — адрес не :N: FAIL mcp.display-visible",
		      bad["result"].returncode == 1
		      and ("mcp", "mcp.display-visible") in failing(bad["data"])
		      and "адрес вида" in (bad["data"]["mcp"]["message"] or ""),
		      bad["result"].stdout[-500:])

		# spec: T12 — критерий 1: нечитаемый профиль не роняет doctor
		fx_raw = Fixture(Path(tmp) / "profile-base-raw")
		make_testpilot(fx_raw)
		write_install(fx_raw, make_package(Path(tmp) / "profile-base-raw" / "pkgsrc"))
		write_project(fx_raw)
		(fx_raw.project / ".dsh/1c/testpilot/profiles.yaml").write_bytes(
			b"profiles:\n  main:\n    base: \xff\n")
		raw = fx_raw.report()
		raw_mcp = raw["data"]["mcp"]
		check("профиль testpilot — нечитаемый файл: WARN, не трейсбек",
		      raw["result"].returncode == 0 and raw_mcp["status"] != "fail"
		      and any("не прочитан" in item
		              for item in (raw_mcp["messages"] or [])),
		      raw["result"].stdout[-800:])

		check("doctor не импортирует deploy_recon (критерий приёмки)",
		      "import deploy_recon" not in guard and "from deploy_recon" not in guard,
		      "импорт нашёлся")

		# ── 1c. Скилл bsp выведен: кода project.bsp-missing больше нет ──
		check("doctor не знает project.bsp-missing (пак выведен)",
		      "bsp-missing" not in guard, "остаток выведенной проверки")

		# ── 2. Фикстура «пресет-копия в патче»: свой код и своя причина ──
		fx_preset = Fixture(Path(tmp) / "preset-copy")
		make_testpilot(fx_preset)
		write_install(fx_preset, make_package(Path(tmp) / "preset-copy" / "pkgsrc",
		                                      legacy_preset=True))
		write_project(fx_preset)
		broken_preset = fx_preset.report()
		check("пресет-копия — exit 1", broken_preset["result"].returncode == 1,
		      broken_preset["result"].stdout[-400:])
		check("пресет-копия — код delivery.preset-copy",
		      broken_preset["data"]["delivery"]["code"] == "delivery.preset-copy",
		      json.dumps(broken_preset["data"]["delivery"]))
		check("пресет-копия — FAIL только в разделе delivery",
		      [name for name, _ in failing(broken_preset["data"])] == ["delivery"],
		      failing(broken_preset["data"]))
		check("пресет-копия — bundle.rows не считает вложенные id конфига",
		      broken_preset["data"]["bundle"]["rows"] == ["1c-contour", "preset-1c"],
		      json.dumps(broken_preset["data"]["bundle"]))
		human = fx_preset.run()
		check("пресет-копия — причина в человеческом выводе",
		      "FAIL delivery:" in human.stdout and "preset-1c" in human.stdout,
		      human.stdout[-500:])

		# ── 3. Фикстура «MCP не поднялся»: нет команды 1c-testpilot ──
		fx_mcp = Fixture(Path(tmp) / "no-mcp")
		write_install(fx_mcp, make_package(Path(tmp) / "no-mcp" / "pkgsrc"))
		write_project(fx_mcp)
		broken_mcp = fx_mcp.report()
		check("MCP не поднялся — exit 1", broken_mcp["result"].returncode == 1,
		      broken_mcp["result"].stdout[-400:])
		check("MCP не поднялся — код mcp.testpilot-missing",
		      broken_mcp["data"]["mcp"]["code"] == "mcp.testpilot-missing",
		      json.dumps(broken_mcp["data"]["mcp"])[:600])
		check("MCP не поднялся — FAIL только в разделе mcp",
		      [name for name, _ in failing(broken_mcp["data"])] == ["mcp"],
		      failing(broken_mcp["data"]))
		mcp_human = fx_mcp.run()
		check("MCP не поднялся — причина в человеческом выводе",
		      "FAIL mcp:" in mcp_human.stdout and "1c-testpilot" in mcp_human.stdout,
		      mcp_human.stdout[-500:])
		check("MCP не поднялся — message раздела соответствует коду",
		      "1c-testpilot" in (broken_mcp["data"]["mcp"]["message"] or ""),
		      str(broken_mcp["data"]["mcp"]["message"]))

		# ── 4. Фикстура «скиллов ноль»: свой код и своя причина ──
		fx_skills = Fixture(Path(tmp) / "no-skills")
		make_testpilot(fx_skills)
		write_install(fx_skills, make_package(Path(tmp) / "no-skills" / "pkgsrc",
		                                      skills=False))
		write_project(fx_skills)
		broken_skills = fx_skills.report()
		check("скиллов ноль — exit 1", broken_skills["result"].returncode == 1,
		      broken_skills["result"].stdout[-400:])
		check("скиллов ноль — код skills.none",
		      broken_skills["data"]["skills"]["code"] == "skills.none",
		      json.dumps(broken_skills["data"]["skills"]))
		check("скиллов ноль — FAIL только в разделе skills",
		      [name for name, _ in failing(broken_skills["data"])] == ["skills"],
		      failing(broken_skills["data"]))
		skills_human = fx_skills.run()
		check("скиллов ноль — причина в человеческом выводе",
		      "FAIL skills:" in skills_human.stdout
		      and "контурных скиллов нет" in skills_human.stdout,
		      skills_human.stdout[-500:])

		codes = {broken_preset["data"]["delivery"]["code"],
		         broken_mcp["data"]["mcp"]["code"],
		         broken_skills["data"]["skills"]["code"]}
		check("три фикстуры — три разных кода причин", len(codes) == 3, sorted(codes))

		# ── 5. Умолчание 1c — миграционный хвост: WARN, exit 0 ──
		fx_default = Fixture(Path(tmp) / "stale-default")
		make_testpilot(fx_default)
		write_install(fx_default, make_package(Path(tmp) / "stale-default" / "pkgsrc"),
		              selected="1c")
		write_project(fx_default)
		other = fx_default.report()
		check("умолчание 1c — exit 0 (WARN, не FAIL)",
		      other["result"].returncode == 0, other["result"].stdout[-400:])
		check("умолчание 1c — код delivery.stale-default",
		      other["data"]["delivery"]["status"] == "warn"
		      and other["data"]["delivery"]["code"] == "delivery.stale-default",
		      json.dumps(other["data"]["delivery"]))

		# ── 5b. Порядок слоёв selectedDefault: home применяется последним ──
		# умолчание читается из patch-документа профиля и home-слоя;
		# DSH применяет home последним; для delivery это только WARN-хвост.
		fx_layers = Fixture(Path(tmp) / "layers")
		make_testpilot(fx_layers)
		write_install(fx_layers, make_package(Path(tmp) / "layers" / "pkgsrc"),
		              selected="standard")
		write_project(fx_layers)
		(fx_layers.dsh / "cordis.patch.yml").write_text(
			"- id: agent-preset-registry\n  config:\n    selectedDefault: '1c'\n",
			encoding="utf-8")
		home_wins = fx_layers.report()
		check("home-слой перекрывает профиль: selectedDefault 1c",
		      home_wins["data"]["delivery"]["status"] == "warn"
		      and home_wins["data"]["delivery"]["default"] == "1c",
		      json.dumps(home_wins["data"]["delivery"])[:400])
		(fx_layers.dsh / "cordis.patch.yml").write_text(
			"- id: agent-preset-registry\n  config:\n    selectedDefault: 'standard'\n",
			encoding="utf-8")
		(fx_layers.dsh / "profiles" / "web" / "cordis.patch.yml").write_text(
			"- id: agent-preset-registry\n  config:\n    selectedDefault: '1c'\n",
			encoding="utf-8")
		profile_loses = fx_layers.report()
		check("профильный слой не перебивает home: ok, default standard",
		      profile_loses["data"]["delivery"]["status"] == "ok"
		      and profile_loses["data"]["delivery"]["default"] == "standard",
		      json.dumps(profile_loses["data"]["delivery"])[:400])

		# ── 5c. CLI: пробельная форма --profile, чужой флаг — exit 2 ──
		# invariant: незнакомый флаг не глотается.
		space_form = fx_layers.run("--profile", "web")
		check("--profile с пробелом применяется, exit 0",
		      space_form.returncode == 0 and "профиль web" in space_form.stdout,
		      space_form.stdout[-400:])
		typo = fx_layers.run_argv("--nope", str(fx_layers.project))
		check("неизвестный флаг — exit 2 и причина в stderr",
		      typo.returncode == 2 and "--nope" in typo.stderr, typo.stderr[:300])

		# ── 6. Раскладка: входы не найдены — WARN layout.missing ──
		# spec: docs/plans/dsh-contour.md, «Готово» 9 — раскладка одна, DSH;
		# проект без входов контура не развёрнут (bootstrap — команда оператора).
		fx_empty = Fixture(Path(tmp) / "no-layout")
		make_testpilot(fx_empty)
		write_install(fx_empty, make_package(Path(tmp) / "no-layout" / "pkgsrc"))
		write_project(fx_empty)
		(fx_empty.project / ".dsh" / "1c" / "contour.json").unlink()
		empty = fx_empty.report()
		check("входы контура не найдены — WARN layout.missing, exit 0",
		      empty["result"].returncode == 0
		      and empty["data"]["layout"]["code"] == "layout.missing",
		      json.dumps(empty["data"]["layout"])[:400])

		# ── T4: doctor читает правило контура тем же зеркалом (смоук) ──
		# spec: docs/plans/tree-base-isolation.md, «Контур» — локальная
		# файловая база дерева без маркера даёт test, а не prod.
		fx_local = Fixture(Path(tmp) / "local-contour")
		make_testpilot(fx_local)
		write_install(fx_local, make_package(Path(tmp) / "local-contour" / "pkgsrc"))
		write_project(
			fx_local,
			v8local="infobases:\n  origin:\n    connection: File=build/ib\n")
		(fx_local.project / ".dsh" / "1c" / "contour").unlink()
		local_contour = fx_local.report()
		contour_info = local_contour["data"]["project"].get("contour") or {}
		check("T4: локальная база без маркера — контур test (locality), не prod",
		      contour_info.get("kind") == "test"
		      and contour_info.get("source") == "locality",
		      json.dumps(contour_info, ensure_ascii=False)[:400])

		# ── T4 P1: креды из строки подключения не печатаются в --json ──
		fx_mask = Fixture(Path(tmp) / "contour-mask")
		make_testpilot(fx_mask)
		write_install(fx_mask, make_package(Path(tmp) / "contour-mask" / "pkgsrc"))
		write_project(
			fx_mask,
			v8local='infobases:\n  origin:\n    connection: '
			        'File=build/ib;Usr="bot";Pwd="p1;p2"\n')
		masked = fx_mask.report()
		masked_info = masked["data"]["project"].get("contour") or {}
		masked_out = masked["result"].stdout
		check("T4 P1: doctor маскирует Usr/Pwd в контуре",
		      masked_info.get("connection") == "File=build/ib"
		      and "p1" not in masked_out and "p2" not in masked_out
		      and "bot" not in masked_out,
		      f"connection={masked_info.get('connection')!r}, "
		      f"out_has_p1={'p1' in masked_out}, out_has_bot={'bot' in masked_out}")

		# ── T4 P2.4: не-UTF8 маркер — prod, doctor не валится ──
		fx_utf = Fixture(Path(tmp) / "contour-non-utf8")
		make_testpilot(fx_utf)
		write_install(fx_utf, make_package(Path(tmp) / "contour-non-utf8" / "pkgsrc"))
		write_project(fx_utf)
		(fx_utf.project / ".dsh" / "1c" / "contour").write_bytes(b"test\xff\n")
		utf = fx_utf.report()
		utf_info = utf["data"]["project"].get("contour") or {}
		check("T4 P2.4: не-UTF8 маркер — prod/marker, exit 0",
		      utf["result"].returncode == 0
		      and utf_info.get("kind") == "prod"
		      and utf_info.get("source") == "marker",
		      f"rc={utf['result'].returncode}, contour={utf_info!r}, "
		      f"stderr={utf['result'].stderr[-200:]!r}")

		# ── T4 P3.8: цикл ссылок в File= — prod, doctor жив ──
		fx_loop = Fixture(Path(tmp) / "contour-loop")
		make_testpilot(fx_loop)
		write_install(fx_loop, make_package(Path(tmp) / "contour-loop" / "pkgsrc"))
		write_project(
			fx_loop,
			v8local="infobases:\n  origin:\n    connection: File=loop-db\n")
		(fx_loop.project / ".dsh" / "1c" / "contour").unlink()
		os.symlink("loop-db", fx_loop.project / "loop-db")
		loop = fx_loop.report()
		loop_info = loop["data"]["project"].get("contour") or {}
		check("T4 P3.8: цикл ссылок в File= — prod/locality, doctor жив",
		      loop["result"].returncode == 0
		      and loop_info.get("kind") == "prod"
		      and loop_info.get("source") == "locality",
		      f"rc={loop['result'].returncode}, contour={loop_info!r}, "
		      f"stderr={loop['result'].stderr[-200:]!r}")

		# ── T4 P3.8 / T5: цикл ссылок в db-share — битый share, свой контур ──
		# T5: битый share теперь FAIL (диагностика), правило контура Т4 не
		# меняется — свой контур остаётся fail-closed.
		fx_loop_share = Fixture(Path(tmp) / "contour-loop-share")
		make_testpilot(fx_loop_share)
		write_install(fx_loop_share,
		              make_package(Path(tmp) / "contour-loop-share" / "pkgsrc"))
		write_project(
			fx_loop_share,
			v8local="infobases:\n  origin:\n    connection: File=build/ib\n")
		(fx_loop_share.project / ".dsh" / "1c" / "contour").unlink()
		os.symlink("loop-owner", fx_loop_share.project / "loop-owner")
		(fx_loop_share.project / ".dsh" / "1c" / "db-share").write_text(
			str(fx_loop_share.project / "loop-owner") + "\n", encoding="utf-8")
		loop_share = fx_loop_share.report()
		loop_share_info = loop_share["data"]["project"].get("contour") or {}
		check("T4/T5: цикл ссылок в db-share — FAIL share, свой контур, "
		      "doctor жив",
		      loop_share["result"].returncode == 1
		      and ("mcp", "contour.db-share-broken")
		      in failing(loop_share["data"])
		      and loop_share_info.get("kind") == "test"
		      and loop_share_info.get("source") == "locality",
		      f"rc={loop_share['result'].returncode}, "
		      f"contour={loop_share_info!r}, "
		      f"stderr={loop_share['result'].stderr[-200:]!r}")

		# ── 8. Чужой профиль и невключённый bundle — разные коды ──
		fx_profile = Fixture(Path(tmp) / "profile")
		make_testpilot(fx_profile)
		write_install(fx_profile, make_package(Path(tmp) / "profile" / "pkgsrc"))
		write_project(fx_profile)
		unknown = fx_profile.report("--profile=missing")
		check("неизвестный профиль — bundle.no-profile",
		      unknown["data"]["bundle"]["code"] == "bundle.no-profile",
		      json.dumps(unknown["data"]["bundle"])[:400])
		fx_off = Fixture(Path(tmp) / "not-enabled")
		make_testpilot(fx_off)
		write_install(fx_off, make_package(Path(tmp) / "not-enabled" / "pkgsrc"),
		              bundle=False)
		write_project(fx_off)
		not_enabled = fx_off.report()
		check("bundle в зависимостях, но не в bundles — bundle.not-enabled",
		      not_enabled["data"]["bundle"]["code"] == "bundle.not-enabled",
		      json.dumps(not_enabled["data"]["bundle"])[:400])

		# ── 9. Проект: схема 0.15 ловится (старая проверка жива) ──
		fx_schema = Fixture(Path(tmp) / "schema")
		make_testpilot(fx_schema)
		write_install(fx_schema, make_package(Path(tmp) / "schema" / "pkgsrc"))
		write_project(fx_schema)
		(fx_schema.project / "v8project.yaml").write_text(
			V8PROJECT + "builder: designer\n", encoding="utf-8")
		schema = fx_schema.report()
		check("v8project 0.15: builder отвергнут — project.schema",
		      schema["data"]["project"]["code"] == "project.schema"
		      and "builder" in schema["result"].stdout, schema["result"].stdout[-600:])

		# ── 9b. Маршрутизация run-операций: пины ibcmd (инвариант 8) ──
		fx_pins = Fixture(Path(tmp) / "pins-missing")
		make_testpilot(fx_pins)
		write_install(fx_pins, make_package(Path(tmp) / "pins-missing" / "pkgsrc"))
		write_project(fx_pins, v8local="infobases:\n  origin:\n    connection: 'File=build/ib'\n")
		pins_missing = fx_pins.report()
		check("нет пинов ibcmd — WARN project.providers-pins",
		      pins_missing["data"]["project"]["code"] == "project.providers-pins"
		      and pins_missing["result"].returncode == 0,
		      json.dumps(pins_missing["data"]["project"])[:400])

		fx_foreign = Fixture(Path(tmp) / "pins-foreign")
		make_testpilot(fx_foreign)
		write_install(fx_foreign, make_package(Path(tmp) / "pins-foreign" / "pkgsrc"))
		write_project(fx_foreign, v8local=V8LOCAL.replace("push: ibcmd", "push: designer"))
		pins_foreign = fx_foreign.report()
		check("чужой исполнитель — FAIL project.providers-policy",
		      pins_foreign["data"]["project"]["code"] == "project.providers-policy"
		      and pins_foreign["result"].returncode == 1,
		      json.dumps(pins_foreign["data"]["project"])[:400])

		fx_pinned = Fixture(Path(tmp) / "pins-full")
		make_testpilot(fx_pinned)
		write_install(fx_pinned, make_package(Path(tmp) / "pins-full" / "pkgsrc"))
		write_project(fx_pinned)
		pins_full = fx_pinned.report()
		check("полные пины ibcmd — project ok",
		      "запинены на ibcmd" in pins_full["result"].stdout,
		      pins_full["result"].stdout[-600:])

		# ── 10. Незавершённая топология — FAIL с ритуалом навыка ──
		fx_topo = Fixture(Path(tmp) / "topology")
		make_testpilot(fx_topo)
		write_install(fx_topo, make_package(Path(tmp) / "topology" / "pkgsrc"))
		write_project(fx_topo, topology=False)
		topo = fx_topo.report()
		check("неполная топология — FAIL с ритуалом 1c-project-layout",
		      topo["data"]["project"]["code"] == "project.topology"
		      and "1c-project-layout" in topo["result"].stdout,
		      topo["result"].stdout[-600:])

		# ── 11. Состояние: корень из DSH-переменной ──
		# spec: docs/plans/dsh-contour.md, решение 7 — состояние задаёт
		# DSH_1C_STATE_DIR; legacy-переменная ZCode снята (Т10).
		fx_state = Fixture(Path(tmp) / "state")
		make_testpilot(fx_state)
		write_install(fx_state, make_package(Path(tmp) / "state" / "pkgsrc"))
		write_project(fx_state)
		env_state = Path(tmp) / "state" / "env-state"
		state_report = fx_state.report(
			extra_env={"DSH_1C_STATE_DIR": str(env_state)})
		check("корень состояния взят из DSH_1C_STATE_DIR",
		      state_report["data"]["state"]["dir"] == str(env_state)
		      and state_report["data"]["state"]["source"] == "DSH_1C_STATE_DIR",
		      json.dumps(state_report["data"]["state"])[:400])

		# ── 12. Инстансы 1c-db: коллизия ловится, MCP-запись названа ──
		fx_inst = Fixture(Path(tmp) / "instances")
		make_testpilot(fx_inst)
		write_install(fx_inst, make_package(Path(tmp) / "instances" / "pkgsrc"))
		write_project(fx_inst)
		(fx_inst.project / ".dsh" / "1c" / "db-instances.yaml").write_text(
			"instances:\n"
			"  same:\n    channel: one\n    connection: File=x\n    user: u\n"
			'    password: ""\n    display: 98\n'
			"  twice:\n    channel: one\n    connection: File=y\n    user: u\n"
			'    password: ""\n    display: 98\n', encoding="utf-8")
		instances = fx_inst.report()
		check("инстансы: дубль канала и дисплея — FAIL mcp.instances",
		      instances["data"]["mcp"]["code"] == "mcp.instances"
		      and "объявлен дважды" in instances["result"].stdout,
		      instances["result"].stdout[-800:])

		# ── 12a. Канал 1c-db: прокси жив, клиент 1С его не опрашивает ──
		# spec: docs/plans/1c-db-tools-recovery.md, «Готово» 2 — `/1c/status`
		# 200 с `last_seen_at: null` даёт WARN с именем канала; свежий
		# `last_seen_at` — без WARN; эндпоинт не прокси тулкита (404) —
		# проверка канала пропускается, вердикт liveness не меняется.
		stub_script = Path(tmp) / "status_stub.py"
		stub_script.write_text(STUB_SOURCE, encoding="utf-8")

		fx_null = Fixture(Path(tmp) / "channel-null")
		make_testpilot(fx_null)
		write_install(fx_null, make_package(Path(tmp) / "channel-null" / "pkgsrc"))
		stub_null = ProxyStub(stub_script, no_client=("main",))
		try:
			write_project(fx_null, db_url=stub_null.url(), db_channel="main")
			null_channel = fx_null.report()
		finally:
			stub_null.close()
		check("канал без клиента — WARN mcp.db-no-client",
		      null_channel["data"]["mcp"].get("code") == "mcp.db-no-client"
		      and null_channel["result"].returncode == 0,
		      json.dumps(null_channel["data"]["mcp"], ensure_ascii=False)[:600])
		check("канал без клиента — названы канал из contour.json и ожидание",
		      any("канал main" in item and "тулы есть" in item
		          and "вызовы повиснут до подключения клиента 1С" in item
		          for item in (null_channel["data"]["mcp"].get("messages") or [])),
		      json.dumps(null_channel["data"]["mcp"]["messages"],
		                 ensure_ascii=False)[:600])
		check("канал без клиента — --json несёт канал и last_seen_at",
		      any(item.get("channel") == "main" and item.get("last_seen_at") is None
		          for item in (null_channel["data"]["mcp"].get("channels") or [])),
		      json.dumps(null_channel["data"]["mcp"]["channels"],
		                 ensure_ascii=False)[:400])

		fx_fresh = Fixture(Path(tmp) / "channel-fresh")
		make_testpilot(fx_fresh)
		write_install(fx_fresh, make_package(Path(tmp) / "channel-fresh" / "pkgsrc"))
		stub_fresh = ProxyStub(stub_script)
		try:
			write_project(fx_fresh, db_url=stub_fresh.url("main"))
			fresh_channel = fx_fresh.report()
		finally:
			stub_fresh.close()
		check("свежий last_seen_at — WARN mcp.db-no-client нет",
		      fresh_channel["data"]["mcp"].get("code") != "mcp.db-no-client"
		      and not any("повиснут" in item
		                  for item in (fresh_channel["data"]["mcp"].get("messages") or [])),
		      json.dumps(fresh_channel["data"]["mcp"], ensure_ascii=False)[:600])
		check("свежий last_seen_at — --json несёт значение канала",
		      any(item.get("channel") == "main" and item.get("last_seen_at")
		          for item in (fresh_channel["data"]["mcp"].get("channels") or [])),
		      json.dumps(fresh_channel["data"]["mcp"].get("channels"),
		                 ensure_ascii=False)[:400])

		fx_404 = Fixture(Path(tmp) / "channel-404")
		make_testpilot(fx_404)
		write_install(fx_404, make_package(Path(tmp) / "channel-404" / "pkgsrc"))
		stub_404 = ProxyStub(stub_script, mode="missing")
		try:
			write_project(fx_404, db_url=stub_404.url())
			missing_channel = fx_404.report()
		finally:
			stub_404.close()
		check("эндпоинт 404 — liveness жив, WARN канала и mcp.db-down нет",
		      "1c-db отвечает" in missing_channel["result"].stdout
		      and missing_channel["data"]["mcp"].get("code") != "mcp.db-no-client"
		      and missing_channel["data"]["mcp"].get("code") != "mcp.db-down"
		      and not (missing_channel["data"]["mcp"].get("channels") or []),
		      json.dumps(missing_channel["data"]["mcp"], ensure_ascii=False)[:600])

		fx_chan_inst = Fixture(Path(tmp) / "channel-instance")
		make_testpilot(fx_chan_inst)
		write_install(fx_chan_inst,
		              make_package(Path(tmp) / "channel-instance" / "pkgsrc"))
		stub_inst = ProxyStub(stub_script, no_client=("inst2",))
		try:
			write_project(fx_chan_inst, db_url=stub_inst.url())
			(fx_chan_inst.project / ".dsh" / "1c" / "db-instances.yaml").write_text(
				"instances:\n"
				"  inst2:\n    channel: inst2\n    connection: File=x\n    user: u\n"
				'    password: ""\n    display: 98\n', encoding="utf-8")
			inst_channel = fx_chan_inst.report()
		finally:
			stub_inst.close()
		check("канал инстанса без клиента — WARN с именем канала",
		      any("1c-db-inst2" in item and "канал inst2" in item
		          for item in (inst_channel["data"]["mcp"].get("messages") or []))
		      and any(item.get("channel") == "inst2"
		              for item in (inst_channel["data"]["mcp"].get("channels") or [])),
		      json.dumps(inst_channel["data"]["mcp"], ensure_ascii=False)[:800])

		# ── 13. Реестр проектов: нет записи, расхождение, битый файл ──
		# spec: docs/plans/dsh-contour.md, «Готово» 9 — реестр читают doctor
		# и оператор; запись создаёт перевод проекта в парк.
		fx_noreg = Fixture(Path(tmp) / "no-registry")
		make_testpilot(fx_noreg)
		write_install(fx_noreg, make_package(Path(tmp) / "no-registry" / "pkgsrc"))
		write_project(fx_noreg)
		noreg = fx_noreg.report()
		check("реестра нет — WARN project.registry-missing, exit 0",
		      noreg["result"].returncode == 0
		      and noreg["data"]["project"]["code"] == "project.registry-missing",
		      json.dumps(noreg["data"]["project"])[:400])
		check("реестра нет — запись не создана",
		      not (fx_noreg.home / ".dsh" / "state" / "1c"
		           / "projects.json").exists(), "doctor создал запись")

		fx_div = Fixture(Path(tmp) / "registry-diverged")
		make_testpilot(fx_div)
		write_install(fx_div, make_package(Path(tmp) / "registry-diverged" / "pkgsrc"))
		write_project(fx_div)
		write_registry(fx_div, entry={"path": str(fx_div.project),
		                              "layout": "none",
		                              "contour_version": "9.9.9",
		                              "migrated_at": "2026-11-12"})
		div = fx_div.report()
		check("реестр разошёлся: раскладка — WARN project.registry-diverged",
		      div["result"].returncode == 0
		      and div["data"]["project"]["code"] == "project.registry-diverged",
		      json.dumps(div["data"]["project"])[:400])

		fx_bad = Fixture(Path(tmp) / "registry-broken")
		make_testpilot(fx_bad)
		write_install(fx_bad, make_package(Path(tmp) / "registry-broken" / "pkgsrc"))
		write_project(fx_bad)
		write_registry(fx_bad, raw="{not json")
		bad = fx_bad.report()
		check("битый реестр — WARN project.registry-unreadable, exit 0",
		      bad["result"].returncode == 0
		      and bad["data"]["project"]["code"] == "project.registry-unreadable",
		      json.dumps(bad["data"]["project"])[:400])

		# spec: Т10 — контур не развёрнут: запись реестра none подтверждается.
		fx_none = Fixture(Path(tmp) / "registry-none")
		make_testpilot(fx_none)
		write_install(fx_none, make_package(Path(tmp) / "registry-none" / "pkgsrc"))
		write_project(fx_none)
		(fx_none.project / ".dsh" / "1c" / "contour.json").unlink()
		write_registry(fx_none, entry={"path": str(fx_none.project),
		                               "layout": "none",
		                               "contour_version": "9.9.9",
		                               "migrated_at": "2026-11-13"})
		none_reg = fx_none.report()
		check("контур не развёрнут: запись none подтверждена (registry ok)",
		      none_reg["data"]["project"]["registry"] == "ok",
		      json.dumps(none_reg["data"]["project"])[:400])

		# spec: юнит Unica 0.17 — бандл живёт в профиле DSH, doctor сличает
		# манифест с unica.yaml, скиллы и живость ядра; рассинхрон называется
		# кодом, а не молчит.
		values = load_unica_versions()
		expected_version = values["unica"]

		# ── 13a. Бандла нет в профиле — FAIL mcp.unica-plugin-missing ──
		fx_plugin = Fixture(Path(tmp) / "no-unica")
		make_testpilot(fx_plugin)
		write_install(fx_plugin, make_package(Path(tmp) / "no-unica" / "pkgsrc"),
		              unica=False)
		write_project(fx_plugin)
		no_plugin = fx_plugin.report()
		check("бандла Unica нет — exit 1 и FAIL mcp.unica-plugin-missing",
		      no_plugin["result"].returncode == 1
		      and no_plugin["data"]["mcp"]["code"] == "mcp.unica-plugin-missing",
		      json.dumps(no_plugin["data"]["mcp"], ensure_ascii=False)[:600])
		check("бандла Unica нет — FAIL только в разделе mcp",
		      [name for name, _ in failing(no_plugin["data"])] == ["mcp"],
		      failing(no_plugin["data"]))

		# ── 13a2. Манифест бандла битый — один FAIL, без каскада версий ──
		fx_broken = Fixture(Path(tmp) / "unica-broken")
		make_testpilot(fx_broken)
		write_install(fx_broken, make_package(Path(tmp) / "unica-broken" / "pkgsrc"))
		write_project(fx_broken)
		broken_plugin = (fx_broken.dsh / "profiles" / "web" / "node_modules"
		                 / "@ingvarconsulting" / "unica")
		(broken_plugin / "runtime-manifest.json").write_text("{", encoding="utf-8")
		broken = fx_broken.report()
		check("битый манифест бандла — FAIL mcp.unica-plugin-missing",
		      broken["result"].returncode == 1
		      and broken["data"]["mcp"]["code"] == "mcp.unica-plugin-missing",
		      json.dumps(broken["data"]["mcp"], ensure_ascii=False)[:400])
		check("битый манифест бандла — FAIL только в разделе mcp",
		      [name for name, _ in failing(broken["data"])] == ["mcp"],
		      failing(broken["data"]))

		# ── 13b. Манифест бандла расходится с unica.yaml — FAIL mcp.unica-version ──
		fx_version = Fixture(Path(tmp) / "unica-version")
		make_testpilot(fx_version)
		write_install(fx_version, make_package(Path(tmp) / "unica-version" / "pkgsrc"),
		              unica_versions={"bsl-analyzer": "0.0.1"})
		write_project(fx_version)
		version_mismatch = fx_version.report()
		version_message = str(version_mismatch["data"]["mcp"]["message"])
		check("манифест расходится с yaml — FAIL mcp.unica-version",
		      version_mismatch["result"].returncode == 1
		      and version_mismatch["data"]["mcp"]["code"] == "mcp.unica-version",
		      json.dumps(version_mismatch["data"]["mcp"], ensure_ascii=False)[:600])
		check("манифест расходится с yaml — названы ключ и оба значения",
		      "bsl-analyzer" in version_message
		      and values["bsl-analyzer"] in version_message
		      and "0.0.1" in version_message, version_message[:400])

		fx_tag = Fixture(Path(tmp) / "unica-tag")
		make_testpilot(fx_tag)
		write_install(fx_tag, make_package(Path(tmp) / "unica-tag" / "pkgsrc"),
		              unica_versions={"tag": "v0.0.0"})
		write_project(fx_tag)
		tag_mismatch = fx_tag.report()
		tag_message = str(tag_mismatch["data"]["mcp"]["message"])
		check("тег манифеста расходится с yaml — release.tag и оба значения",
		      tag_mismatch["result"].returncode == 1
		      and "release.tag" in tag_message and values["tag"] in tag_message
		      and "v0.0.0" in tag_message, tag_message[:400])

		# ── 13c. Скиллов бандла не 50 — WARN mcp.unica-skills ──
		fx_unica_skills = Fixture(Path(tmp) / "unica-skills")
		make_testpilot(fx_unica_skills)
		write_install(fx_unica_skills,
		              make_package(Path(tmp) / "unica-skills" / "pkgsrc"),
		              unica_skills=49)
		write_project(fx_unica_skills)
		unica_skills_report = fx_unica_skills.report()
		check("скиллов бандла не 50 — WARN mcp.unica-skills, exit 0",
		      unica_skills_report["result"].returncode == 0
		      and unica_skills_report["data"]["mcp"]["status"] == "warn"
		      and unica_skills_report["data"]["mcp"]["code"] == "mcp.unica-skills",
		      json.dumps(unica_skills_report["data"]["mcp"],
		                 ensure_ascii=False)[:600])
		check("скиллов бандла не 50 — счёт назван",
		      "49 из 50" in str(unica_skills_report["data"]["mcp"]["message"]),
		      str(unica_skills_report["data"]["mcp"]["message"])[:300])

		# ── 13d. Кэш рантаймов не создан — WARN mcp.unica-runtimes-missing ──
		fx_cache = Fixture(Path(tmp) / "unica-cache")
		make_testpilot(fx_cache)
		write_install(fx_cache, make_package(Path(tmp) / "unica-cache" / "pkgsrc"),
		              cache=False)
		write_project(fx_cache)
		cache_missing = fx_cache.report()
		check("кэша рантаймов нет — WARN mcp.unica-runtimes-missing, exit 0",
		      cache_missing["result"].returncode == 0
		      and cache_missing["data"]["mcp"]["code"]
		      == "mcp.unica-runtimes-missing",
		      json.dumps(cache_missing["data"]["mcp"], ensure_ascii=False)[:600])
		check("кэша рантаймов нет — назван первый вызов",
		      "первый вызов скачает" in str(cache_missing["data"]["mcp"]["message"]),
		      str(cache_missing["data"]["mcp"]["message"])[:300])

		# ── 13d2. Артефакты кэша сверяются с манифестом (ишью 02) ──
		expected_versions = load_unica_versions()

		def art_fixture(tag):
			fx = Fixture(Path(tmp) / tag)
			make_testpilot(fx)
			write_install(fx, make_package(Path(tmp) / tag / "pkgsrc"))
			write_project(fx)
			return fx

		def art_folder(fx, name):
			plugin = fx.dsh / "profiles" / "web" / "node_modules" / UNICA
			manifest = json.loads(
				(plugin / "runtime-manifest.json").read_text(encoding="utf-8"))
			spec = manifest["artifacts"][name]
			sha = spec["targets"][runtime_target()]["asset"]["sha256"]
			return (fx.dsh / "unica" / "runtimes" / name
			        / f"{spec['version']}--{sha}" / runtime_target())

		art_ok = art_fixture("unica-artifacts-ok").report()
		check("полный кэш по манифесту — в сообщениях mcp кэш готов, нет FAIL",
		      art_ok["data"]["mcp"]["status"] != "fail"
		      and any("кэш рантаймов Unica готов по манифесту" in str(msg)
		              for msg in (art_ok["data"]["mcp"].get("messages") or [])),
		      json.dumps(art_ok["data"]["mcp"], ensure_ascii=False)[:600])

		# пустой кэш при существующем каталоге runtimes
		fx_empty = art_fixture("unica-artifacts-empty")
		cache_dir = fx_empty.dsh / "unica" / "runtimes"
		for sub in cache_dir.iterdir():
			shutil.rmtree(sub)
		art_empty = fx_empty.report()
		check("пустой кэш в существующей папке runtimes — FAIL mcp.unica-artifact-missing, exit 1",
		      art_empty["result"].returncode == 1
		      and art_empty["data"]["mcp"]["status"] == "fail"
		      and art_empty["data"]["mcp"]["code"] == "mcp.unica-artifact-missing",
		      json.dumps(art_empty["data"]["mcp"], ensure_ascii=False)[:600])
		check("пустой кэш — сообщение называет версию bsl-analyzer, dependencies.install и скилл",
		      all(word in str(art_empty["data"]["mcp"]["message"])
		          for word in ("bsl-analyzer", expected_versions["bsl-analyzer"],
		                       "dependencies.install", "1c-unica-artifacts")),
		      str(art_empty["data"]["mcp"]["message"])[:500])

		# ровно кейс ишью: в кэше только каталог прежней версии 0.4.7 вместо 0.4.8
		fx_stale_art = art_fixture("unica-artifacts-stale")
		shutil.rmtree(art_folder(fx_stale_art, "bsl-analyzer"))
		stale_dir = (fx_stale_art.dsh / "unica" / "runtimes" / "bsl-analyzer"
		             / ("0.4.7--" + "0" * 64) / runtime_target())
		stale_dir.mkdir(parents=True)
		(stale_dir / ".ready.json").write_text(json.dumps({
			"artifact": "bsl-analyzer", "version": "0.4.7",
			"target": runtime_target(), "assetSha256": "0" * 64,
		}), encoding="utf-8")
		art_stale = fx_stale_art.report()
		check("только старый bsl-analyzer в кэше — FAIL mcp.unica-artifact-missing, exit 1",
		      art_stale["result"].returncode == 1
		      and art_stale["data"]["mcp"]["code"] == "mcp.unica-artifact-missing",
		      json.dumps(art_stale["data"]["mcp"], ensure_ascii=False)[:600])
		check("старый bsl-analyzer в кэше — названа требуемая версия из манифеста",
		      expected_versions["bsl-analyzer"] in str(art_stale["data"]["mcp"]["message"]),
		      str(art_stale["data"]["mcp"]["message"])[:500])

		# каталог нужной версии есть, но пропал файл из files[]
		fx_no_file = art_fixture("unica-artifacts-no-file")
		(art_folder(fx_no_file, "v8-runner") / "LICENSE").unlink()
		art_no_file = fx_no_file.report()
		check("нет файла из files[] — FAIL mcp.unica-artifact-not-ready, exit 1",
		      art_no_file["result"].returncode == 1
		      and art_no_file["data"]["mcp"]["status"] == "fail"
		      and art_no_file["data"]["mcp"]["code"] == "mcp.unica-artifact-not-ready",
		      json.dumps(art_no_file["data"]["mcp"], ensure_ascii=False)[:600])
		check("нет файла из files[] — в сообщении названы артефакт и путь файла",
		      "v8-runner" in str(art_no_file["data"]["mcp"]["message"])
		      and "LICENSE" in str(art_no_file["data"]["mcp"]["message"]),
		      str(art_no_file["data"]["mcp"]["message"])[:500])

		# .ready.json не совпадает с манифестом по assetSha256
		fx_bad_ready = art_fixture("unica-artifacts-bad-ready")
		ready_file = art_folder(fx_bad_ready, "bsl-analyzer") / ".ready.json"
		ready_data = json.loads(ready_file.read_text(encoding="utf-8"))
		ready_data["assetSha256"] = "0" * 64
		ready_file.write_text(json.dumps(ready_data), encoding="utf-8")
		art_bad_ready = fx_bad_ready.report()
		check(".ready.json с чужим assetSha256 — FAIL mcp.unica-artifact-not-ready",
		      art_bad_ready["result"].returncode == 1
		      and art_bad_ready["data"]["mcp"]["status"] == "fail"
		      and art_bad_ready["data"]["mcp"]["code"] == "mcp.unica-artifact-not-ready",
		      json.dumps(art_bad_ready["data"]["mcp"], ensure_ascii=False)[:600])
		check(".ready.json с чужим assetSha256 — в сообщении назван артефакт и маркер",
		      "bsl-analyzer" in str(art_bad_ready["data"]["mcp"]["message"])
		      and ".ready.json" in str(art_bad_ready["data"]["mcp"]["message"]),
		      str(art_bad_ready["data"]["mcp"]["message"])[:500])

		# ── 13e. Живой ping сверяет версию ядра с unica.yaml ──
		fx_stale = Fixture(Path(tmp) / "stale-unica")
		make_testpilot(fx_stale)
		write_install(fx_stale, make_package(Path(tmp) / "stale-unica" / "pkgsrc"),
		              unica_bootstrap=handshake(fx_stale, "0.0.1", "ping-ran"))
		write_project(fx_stale)
		stale = fx_stale.run_argv(str(fx_stale.project), "--json", "--profile=web")
		stale_data = json.loads(stale.stdout or "{}")
		check("бандл на прежней версии — FAIL mcp.unica-version",
		      stale.returncode == 1
		      and stale_data.get("mcp", {}).get("code") == "mcp.unica-version",
		      stale.stdout[-400:])
		check("бандл на прежней версии — причина называет yaml и обе версии",
		      all(item in str(stale_data.get("mcp", {}).get("message"))
		          for item in ("unica.yaml", expected_version, "0.0.1")),
		      str(stale_data.get("mcp", {}).get("message"))[:300])
		check("живой ping запускает bootstrap бандла",
		      (fx_stale.home / "ping-ran").is_file(), "bootstrap не запускался")

		fx_live = Fixture(Path(tmp) / "live-unica")
		make_testpilot(fx_live)
		write_install(fx_live, make_package(Path(tmp) / "live-unica" / "pkgsrc"),
		              unica_bootstrap=handshake(fx_live, expected_version, "ping-ran"))
		write_project(fx_live)
		live = fx_live.run_argv(str(fx_live.project), "--json", "--profile=web")
		live_data = json.loads(live.stdout or "{}")
		check("живая версия ядра совпадает с yaml — mcp не fail",
		      live.returncode == 0 and live_data.get("mcp", {}).get("status") != "fail",
		      live.stdout[-400:])
		check("живой ping отвечает ok",
		      any("MCP unica жив" in item
		          for item in (live_data.get("mcp", {}).get("messages") or [])),
		      json.dumps(live_data.get("mcp", {}), ensure_ascii=False)[:500])

		fx_no_dep = Fixture(Path(tmp) / "unica-no-dependencies")
		make_testpilot(fx_no_dep)
		write_install(fx_no_dep, make_package(Path(tmp) / "unica-no-dependencies" / "pkgsrc"),
		              unica_bootstrap=handshake(
		                  fx_no_dep, expected_version, "ping-ran",
		                  verbs=tuple(verb for verb in UNICA_VERBS
		                              if verb != "dependencies.install")))
		write_project(fx_no_dep)
		no_dep = fx_no_dep.run_argv(str(fx_no_dep.project), "--json", "--profile=web")
		no_dep_data = json.loads(no_dep.stdout or "{}")
		no_dep_mcp = no_dep_data.get("mcp", {})
		check("живой ping без dependencies.install — FAIL mcp.unica-ping",
		      no_dep.returncode == 1
		      and no_dep_mcp.get("code") == "mcp.unica-ping"
		      and "dependencies.install" in str(no_dep_mcp.get("message")),
		      no_dep.stdout[-500:])

		# ── 14. --fix: механическая конвергенция к эталону чистой установки ──
		# spec: решение оператора — doctor --fix закрывает мешающее состояние
		#       в границах проекта; без --fix read-only (обратная совместимость).
		import time
		import doctor

		# invariant: отбор процессов — чистая функция, чужое не трогается.
		procs = [
			(101, ["/opt/1cv8/x86_64/8.3.24/1cv8", "DESIGNER", "File=/proj/build/ib"]),
			(102, ["/opt/1cv8/1cv8", "DESIGNER", "File=/other/build/ib"]),
			(103, ["/opt/1cv8/1cv8", "ENTERPRISE", "File=/proj/build/ib"]),
			(104, ["/opt/1cv8/1cv8", "DESIGNER", "File=build/ib"]),
			(105, ["/usr/bin/python3", "DESIGNER", "File=/proj/build/ib"]),
		]
		got = doctor.select_designer_pids(procs, ["/proj/build"])
		check("отбор: DESIGNER с путём проекта отобран", 101 in got, got)
		check("отбор: чужой путь не отобран", 102 not in got, got)
		check("отбор: ENTERPRISE не отобран", 103 not in got, got)
		check("отбор: относительный File= не утверждается", 104 not in got, got)
		check("отбор: не-1cv8 не отобран", 105 not in got, got)
		got_origin = doctor.select_designer_pids(
			[(201, ["/opt/1cv8/1cv8", "DESIGNER", "File=/data/origin_ib"])],
			["/data/origin_ib"])
		check("отбор: база origin вне build отобрана", got_origin == [201], got_origin)

		# --fix дописывает недостающие пины (фикстура как в test_topology_fix).
		fx_fix = Fixture(Path(tmp) / "fix-pins")
		make_testpilot(fx_fix)
		write_install(fx_fix, make_package(Path(tmp) / "fix-pins" / "pkgsrc"))
		write_project(fx_fix, v8local="infobases:\n  origin:\n    connection: 'File=build/ib'\n")
		write_registry(fx_fix)
		local_file = fx_fix.project / "v8project.local.yaml"
		rep = fx_fix.report("--fix")
		fixed_text = local_file.read_text(encoding="utf-8")
		check("--fix дописывает недостающие пины ibcmd",
		      "push: ibcmd" in fixed_text and "extensions: ibcmd" in fixed_text,
		      fixed_text[-200:])
		fix_actions = rep["data"]["fix"]["actions"] or []
		check("--fix действие fix.providers названо",
		      any(a["code"] == "fix.providers" for a in fix_actions), fix_actions)
		check("--fix rc 0 (недостающие пины были WARN)",
		      rep["result"].returncode == 0, rep["result"].stdout[-300:])

		# Второй прогон идемпотентен: нечего делать, файл не меняется.
		rep2 = fx_fix.report("--fix")
		check("--fix повтор идемпотентен (actions пусты)",
		      (rep2["data"]["fix"]["actions"] or []) == [],
		      rep2["data"]["fix"]["actions"])
		check("--fix повтор не меняет файл",
		      local_file.read_text(encoding="utf-8") == fixed_text, "файл изменился")

		# Чужой провайдер не перетирается, конфликт назван, rc 1.
		fx_conf = Fixture(Path(tmp) / "fix-conflict")
		make_testpilot(fx_conf)
		write_install(fx_conf, make_package(Path(tmp) / "fix-conflict" / "pkgsrc"))
		write_project(fx_conf, v8local=V8LOCAL.replace("push: ibcmd", "push: designer"))
		write_registry(fx_conf)
		conf_file = fx_conf.project / "v8project.local.yaml"
		repc = fx_conf.report("--fix")
		check("--fix чужой провайдер не перетирается",
		      "push: designer" in conf_file.read_text(encoding="utf-8"),
		      conf_file.read_text(encoding="utf-8")[:200])
		check("--fix конфликт назван (код и conflicts)",
		      any(a["code"] == "fix.providers-conflict"
		          for a in (repc["data"]["fix"]["actions"] or []))
		      and any("push=designer" in item
		              for item in (repc["data"]["fix"]["conflicts"] or [])),
		      json.dumps(repc["data"]["fix"], ensure_ascii=False)[:400])
		check("--fix конфликт даёт rc 1", repc["result"].returncode == 1,
		      repc["result"].stdout[-300:])

		# Без --fix файлы не меняются и поля fix нет (read-only).
		fx_ro = Fixture(Path(tmp) / "fix-readonly")
		make_testpilot(fx_ro)
		write_install(fx_ro, make_package(Path(tmp) / "fix-readonly" / "pkgsrc"))
		write_project(fx_ro, v8local="infobases:\n  origin:\n    connection: 'File=build/ib'\n")
		ro_file = fx_ro.project / "v8project.local.yaml"
		ro_before = ro_file.read_text(encoding="utf-8")
		rep_ro = fx_ro.report()
		check("без --fix файлы не меняются",
		      ro_file.read_text(encoding="utf-8") == ro_before, "файл изменился")
		check("без --fix поля fix нет", "fix" not in rep_ro["data"],
		      sorted(rep_ro["data"]))

		# Просроченный замок ИБ убран, живой остался.
		fx_lock = Fixture(Path(tmp) / "fix-locks")
		make_testpilot(fx_lock)
		write_install(fx_lock, make_package(Path(tmp) / "fix-locks" / "pkgsrc"))
		write_project(fx_lock)
		write_registry(fx_lock)
		lock_dir = fx_lock.home / ".dsh" / "state" / "1c" / "ib-locks"
		lock_dir.mkdir(parents=True, exist_ok=True)
		stale = lock_dir / "stale.json"
		stale.write_text(json.dumps({"connection": "File=build/ib",
		                             "tree": str(fx_lock.project), "session_id": "s",
		                             "operation": "build", "started_at": "x",
		                             "expires_ts": time.time() - 100}), encoding="utf-8")
		live = lock_dir / "live.json"
		live.write_text(json.dumps({"connection": "File=build/ib",
		                            "tree": str(fx_lock.project), "session_id": "s",
		                            "operation": "build", "started_at": "x",
		                            "expires_ts": time.time() + 1000}), encoding="utf-8")
		repl = fx_lock.report("--fix")
		check("--fix просроченный замок убран", not stale.exists(), "замок остался")
		check("--fix живой замок остался", live.exists(), "замок снят")
		check("--fix действие fix.ib-locks названо",
		      any(a["code"] == "fix.ib-locks"
		          for a in (repl["data"]["fix"]["actions"] or [])),
		      repl["data"]["fix"]["actions"])

		# Справка показывает --fix.
		help_res = fx_fix.run_argv("--help")
		check("--help показывает --fix",
		      help_res.returncode == 0 and "--fix" in help_res.stdout,
		      help_res.stdout[:200])

		# ── 9c. Пин платформы: имя каталога — версия (unica.docs + v8-runner) ──
		# Пин отменяет обход /opt: с именем, которое не разбирается как
		# версия, docs отвечает `not-configured`, а раннер — `no exact version`,
		# и Unica показывает это как «could not confirm login». До правки
		# doctor такой пин не видел вовсе и оставался зелёным.
		pin_cases = (
			("install-root", "tools/8.3.27.1859", "8.3.27.1859", True,
			 "ok", None),
			("bin-dir", "tools/8.3.27.1859/bin", "8.3.27.1859", True,
			 "ok", None),
			("shim-dir", "tools/platform-bin", "8.3.27.1859", True,
			 "fail", "project.platform-pin-shape"),
			("version-mismatch", "tools/8.3.27.1859", "8.5.1.123", True,
			 "fail", "project.platform-pin-version"),
			("no-strict", "tools/8.3.27.1859", "8.3.27.1859", False,
			 "warn", "project.platform-pin-strict"),
		)
		for index, (label, relative, version, strict, expect, code) in enumerate(pin_cases):
			fx_pin = Fixture(Path(tmp) / f"platform-pin-{index}")
			make_testpilot(fx_pin)
			write_install(fx_pin, make_package(Path(tmp) / f"platform-pin-{index}" / "pkgsrc"))
			write_project(fx_pin)
			pin_dir = fx_pin.project / relative
			pin_dir.mkdir(parents=True, exist_ok=True)
			(pin_dir / "1cv8").write_text("", encoding="utf-8")
			(fx_pin.project / "v8project.local.yaml").write_text(
				local_with_platform(relative, version=version, strict=strict),
				encoding="utf-8")
			rep_pin = fx_pin.report()
			project_section = rep_pin["data"]["project"]
			if expect == "ok":
				check(f"пин платформы — {label}: project ok",
				      rep_pin["result"].returncode == 0
				      and project_section["status"] != "fail",
				      json.dumps(project_section, ensure_ascii=False)[:500])
			else:
				check(f"пин платформы — {label}: {expect} {code}",
				      project_section["status"] == expect
				      and project_section["code"] == code
				      and rep_pin["result"].returncode == (1 if expect == "fail" else 0),
				      json.dumps(project_section, ensure_ascii=False)[:600])

		fx_pin_file = Fixture(Path(tmp) / "platform-pin-file")
		make_testpilot(fx_pin_file)
		write_install(fx_pin_file, make_package(Path(tmp) / "platform-pin-file" / "pkgsrc"))
		write_project(fx_pin_file)
		(fx_pin_file.project / "tools" / "8.3.27.1859").mkdir(parents=True, exist_ok=True)
		(fx_pin_file.project / "tools" / "8.3.27.1859" / "1cv8").write_text(
			"", encoding="utf-8")
		(fx_pin_file.project / "v8project.local.yaml").write_text(
			local_with_platform("tools/8.3.27.1859/1cv8"), encoding="utf-8")
		pin_file = fx_pin_file.report()
		check("пин платформы — путь на файл: FAIL project.platform-pin-shape",
		      pin_file["data"]["project"]["status"] == "fail"
		      and pin_file["data"]["project"]["code"] == "project.platform-pin-shape"
		      and pin_file["result"].returncode == 1,
		      json.dumps(pin_file["data"]["project"], ensure_ascii=False)[:500])

		# ── T5: local — четыре состояния факта url ──
		# spec: tickets/tree-base-isolation/05-diagnostics-migration.md,
		#       «Что делается» 1 — чужой root/ворктри без root/основное без
		#       root/свой root дают FAIL/FAIL/WARN/ok.
		foreign = (Path(tmp) / "t5-foreign-tree").resolve()
		foreign.mkdir(parents=True)
		fx_foreign = t5_fixture(Path(tmp), "t5-local-foreign")
		make_worktree(fx_foreign.project)
		write_local(fx_foreign, root=foreign)
		rep_foreign = fx_foreign.report()
		foreign_msg = rep_foreign["data"]["mcp"]["message"] or ""
		check("T5 local — чужой root в ворктри: FAIL contour.foreign-local",
		      rep_foreign["result"].returncode == 1
		      and ("mcp", "contour.foreign-local") in failing(rep_foreign["data"]),
		      rep_foreign["result"].stdout[-700:])
		check("T5 local — чужой root: оба пути и рецепт в тексте",
		      str(foreign) in foreign_msg
		      and str(fx_foreign.project.resolve()) in foreign_msg
		      and "--fix" in foreign_msg and "перезапусти" in foreign_msg.lower(),
		      foreign_msg[:700])
		check("T5 local — --json: чужой root и verified false",
		      "local" in rep_foreign["data"]["project"]
		      and (rep_foreign["data"]["project"]["local"] or {}).get("root")
		      == str(foreign)
		      and (rep_foreign["data"]["project"]["local"] or {}).get("verified")
		      is False,
		      json.dumps(rep_foreign["data"]["project"], ensure_ascii=False)[:600])

		fx_wt = t5_fixture(Path(tmp), "t5-local-wt-no-root")
		make_worktree(fx_wt.project)
		write_local(fx_wt)
		rep_wt = fx_wt.report()
		wt_msg = rep_wt["data"]["mcp"]["message"] or ""
		check("T5 local — ворктри без root: FAIL contour.local-no-root",
		      rep_wt["result"].returncode == 1
		      and ("mcp", "contour.local-no-root") in failing(rep_wt["data"]),
		      rep_wt["result"].stdout[-700:])
		check("T5 local — ворктри без root: «унаследованная копия» и рецепт",
		      "унаследован" in wt_msg and "start_1c_db.sh" in wt_msg
		      and "--fix" in wt_msg,
		      wt_msg[:700])

		fx_main = t5_fixture(Path(tmp), "t5-local-main-no-root")
		write_registry(fx_main)
		write_local(fx_main)
		rep_main = fx_main.report()
		main_msg = rep_main["data"]["mcp"]["message"] or ""
		check("T5 local — основное дерево без root: WARN contour.local-no-root, rc 0",
		      rep_main["result"].returncode == 0
		      and rep_main["data"]["mcp"]["status"] == "warn"
		      and rep_main["data"]["mcp"]["code"] == "contour.local-no-root",
		      json.dumps(rep_main["data"]["mcp"], ensure_ascii=False)[:700])
		check("T5 local — основное без root: перезапуск стенда и желаемый url",
		      "перезапусти" in main_msg.lower() and "желаем" in main_msg.lower()
		      and "root" in main_msg,
		      main_msg[:700])
		check("T5 local — основное без root: --json local root null, verified false",
		      "local" in rep_main["data"]["project"]
		      and (rep_main["data"]["project"]["local"] or {}).get("root") is None
		      and (rep_main["data"]["project"]["local"] or {}).get("verified")
		      is False,
		      json.dumps(rep_main["data"]["project"], ensure_ascii=False)[:600])
		# spec: тикет, «Что делается» — миграционная сводка строкой отчёта.
		migration = [item for item in (rep_main["data"]["project"]["messages"] or [])
		             if "ждут перезапуска стенда" in item]
		check("T5 миграция — строка «ждут перезапуска стенда (local без root): 1»",
		      len(migration) == 1 and "local без root): 1" in migration[0]
		      and str(fx_main.project.resolve()) in migration[0],
		      json.dumps(migration, ensure_ascii=False)[:600])

		fx_own = t5_fixture(Path(tmp), "t5-local-own")
		(fx_own.project / ".dsh" / "1c" / "contour").unlink()
		write_local(fx_own, root=fx_own.project)
		rep_own = fx_own.report()
		own_local = rep_own["data"]["project"].get("local") or {}
		own_messages = rep_own["data"]["mcp"]["messages"] or []
		own_contour = rep_own["data"]["project"].get("contour") or {}
		check("T5 local — свой root: verified true и root дерева в --json",
		      own_local.get("root") == str(fx_own.project.resolve())
		      and own_local.get("verified") is True,
		      json.dumps(own_local, ensure_ascii=False)[:500])
		check("T5 local — свой root: ok-строка, FAIL local нет",
		      rep_own["result"].returncode == 0
		      and ("mcp", "contour.foreign-local") not in failing(rep_own["data"])
		      and ("mcp", "contour.local-no-root") not in failing(rep_own["data"])
		      and any("свой факт" in item for item in own_messages),
		      rep_own["result"].stdout[-700:])
		check("T5 --json: локальная без маркера — контур test/locality",
		      own_contour.get("kind") == "test"
		      and own_contour.get("source") == "locality",
		      json.dumps(own_contour, ensure_ascii=False)[:500])

		# ── T5: --fix удаляет унаследованный local только в ворктри ──
		# spec: тикет, «Что делается» 2 — по строке отчёта на файл, путь
		#       абсолютный; основное дерево не трогается.
		fx_fix_wt = t5_fixture(Path(tmp), "t5-fix-wt")
		make_worktree(fx_fix_wt.project)
		write_local(fx_fix_wt)
		inherited = fx_fix_wt.project / ".dsh" / "1c" / "contour.local.json"
		rep_fix_wt = fx_fix_wt.report("--fix")
		fix_actions = rep_fix_wt["data"]["fix"]["actions"] or []
		fix_line = [item for item in fix_actions
		            if item["code"] == "fix.contour-local"]
		check("T5 --fix — унаследованный local ворктри удалён",
		      not inherited.exists(),
		      rep_fix_wt["result"].stdout[-700:])
		check("T5 --fix — строка отчёта на файл с абсолютным путём",
		      len(fix_line) == 1 and str(inherited) in fix_line[0]["message"],
		      json.dumps(fix_line, ensure_ascii=False)[:600])
		check("T5 --fix — первый прогон диагностирует FAIL (rc 1)",
		      rep_fix_wt["result"].returncode == 1
		      and ("mcp", "contour.local-no-root")
		      in failing(rep_fix_wt["data"]),
		      rep_fix_wt["result"].stdout[-700:])
		rep_fix_wt2 = fx_fix_wt.report("--fix")
		check("T5 --fix — второй прогон: FAIL local-no-root исчез, действий "
		      "нет; ворктри без стенда остаётся отказом адреса",
		      rep_fix_wt2["result"].returncode == 1
		      and ("mcp", "contour.local-no-root")
		      not in failing(rep_fix_wt2["data"])
		      and ("mcp", "contour.db-address")
		      in failing(rep_fix_wt2["data"])
		      and not any(item["code"] == "fix.contour-local"
		                  for item in (rep_fix_wt2["data"]["fix"]["actions"] or [])),
		      rep_fix_wt2["result"].stdout[-700:])

		fx_fix_foreign = t5_fixture(Path(tmp), "t5-fix-wt-foreign")
		make_worktree(fx_fix_foreign.project)
		write_local(fx_fix_foreign, root=foreign)
		foreign_local = fx_fix_foreign.project / ".dsh" / "1c" / "contour.local.json"
		fx_fix_foreign.report("--fix")
		check("T5 --fix — чужой root в ворктри тоже унаследован и удалён",
		      not foreign_local.exists(),
		      "файл остался")

		fx_fix_main = t5_fixture(Path(tmp), "t5-fix-main")
		write_registry(fx_fix_main)
		write_local(fx_fix_main)
		main_local = fx_fix_main.project / ".dsh" / "1c" / "contour.local.json"
		rep_fix_main = fx_fix_main.report("--fix")
		check("T5 --fix — local основного дерева автоматически не удалён",
		      main_local.exists(), "файл удалён")
		check("T5 --fix — в отчёте нет удаления local основного дерева",
		      not any(item["code"] == "fix.contour-local"
		                  for item in (rep_fix_main["data"]["fix"]["actions"] or [])))
		check("T5 --fix — причина бездействия в основном дереве названа",
		      any(item["code"] == "fix.contour-local-main"
		          for item in (rep_fix_main["data"]["fix"]["actions"] or [])),
		      json.dumps(rep_fix_main["data"]["fix"]["actions"],
		                 ensure_ascii=False)[:700])

		# ── T5: db-share — владелец, realpath, git-ignore ──
		# spec: тикет, «Что делается» 3 и критерий 2.
		fx_share = t5_fixture(Path(tmp), "t5-share-valid")
		owner = make_owner(Path(tmp) / "t5-share-valid", "owner")
		git_init(fx_share.project)
		(fx_share.project / ".gitignore").write_text(
			".dsh/1c/db-share\n", encoding="utf-8")
		share_file = fx_share.project / ".dsh" / "1c" / "db-share"
		share_file.write_text(str(owner) + "\n", encoding="utf-8")
		rep_share = fx_share.report(extra_env=env_with_git(fx_share))
		share_json = rep_share["data"]["project"].get("share") or {}
		check("T5 share — валидный: rc 0, FAIL contour.db-share* нет",
		      rep_share["result"].returncode == 0
		      and not [item for item in failing(rep_share["data"])
		               if item[1].startswith("contour.db-share")],
		      rep_share["result"].stdout[-700:])
		check("T5 share — --json: владелец realpath, файл в git-ignore",
		      share_json.get("root") == str(owner)
		      and share_json.get("ignored") is True
		      and share_json.get("line") == str(owner),
		      json.dumps(share_json, ensure_ascii=False)[:600])

		plain = (Path(tmp) / "t5-share-plain" / "plain").resolve()
		plain.mkdir(parents=True)
		(plain / "readme.txt").write_text("не 1С\n", encoding="utf-8")
		fx_plain = t5_fixture(Path(tmp), "t5-share-not-project")
		(fx_plain.project / ".dsh" / "1c" / "db-share").write_text(
			str(plain) + "\n", encoding="utf-8")
		rep_plain = fx_plain.report()
		check("T5 share — владелец не проект 1С: FAIL contour.db-share-owner",
		      rep_plain["result"].returncode == 1
		      and ("mcp", "contour.db-share-owner") in failing(rep_plain["data"])
		      and "не проект 1С" in (rep_plain["data"]["mcp"]["message"] or ""),
		      json.dumps(rep_plain["data"]["mcp"], ensure_ascii=False)[:700])

		fx_link = t5_fixture(Path(tmp), "t5-share-link")
		link_owner = make_owner(Path(tmp) / "t5-share-link", "owner")
		link = Path(tmp) / "t5-share-link" / "owner-link"
		os.symlink(link_owner, link)
		git_init(fx_link.project)
		(fx_link.project / ".gitignore").write_text(
			".dsh/1c/db-share\n", encoding="utf-8")
		(fx_link.project / ".dsh" / "1c" / "db-share").write_text(
			str(link) + "\n", encoding="utf-8")
		rep_link = fx_link.report(extra_env=env_with_git(fx_link))
		link_json = rep_link["data"]["project"].get("share") or {}
		check("T5 share — путь через симлинк валиден по realpath",
		      rep_link["result"].returncode == 0
		      and not [item for item in failing(rep_link["data"])
		               if item[1].startswith("contour.db-share")]
		      and link_json.get("root") == str(link_owner)
		      and link_json.get("line") == str(link),
		      json.dumps(link_json, ensure_ascii=False)[:600])

		fx_ignore = t5_fixture(Path(tmp), "t5-share-not-ignored")
		ignore_owner = make_owner(Path(tmp) / "t5-share-not-ignored", "owner")
		git_init(fx_ignore.project)
		(fx_ignore.project / ".gitignore").write_text("build/\n", encoding="utf-8")
		(fx_ignore.project / ".dsh" / "1c" / "db-share").write_text(
			str(ignore_owner) + "\n", encoding="utf-8")
		rep_ignore = fx_ignore.report(extra_env=env_with_git(fx_ignore))
		ignore_message = rep_ignore["data"]["mcp"]["message"] or ""
		check("T5 share — не в git-ignore: WARN contour.db-share-not-ignored",
		      rep_ignore["result"].returncode == 0
		      and rep_ignore["data"]["mcp"]["code"]
		      == "contour.db-share-not-ignored",
		      json.dumps(rep_ignore["data"]["mcp"], ensure_ascii=False)[:700])
		check("T5 share — WARN несёт готовую строку .dsh/1c/db-share",
		      ".dsh/1c/db-share" in ignore_message
		      and ".gitignore" in ignore_message,
		      ignore_message[:700])

		fx_tracked = t5_fixture(Path(tmp), "t5-share-tracked")
		tracked_owner = make_owner(Path(tmp) / "t5-share-tracked", "owner")
		git_init(fx_tracked.project)
		(fx_tracked.project / ".gitignore").write_text(
			".dsh/1c/db-share\n", encoding="utf-8")
		tracked_share = fx_tracked.project / ".dsh" / "1c" / "db-share"
		tracked_share.write_text(str(tracked_owner) + "\n", encoding="utf-8")
		subprocess.run(["git", "-C", str(fx_tracked.project), "add", "-f",
		                ".dsh/1c/db-share"], capture_output=True, text=True)
		rep_tracked = fx_tracked.report(extra_env=env_with_git(fx_tracked))
		check("T5 share — файл уже в git: FAIL contour.db-share-tracked",
		      rep_tracked["result"].returncode == 1
		      and ("mcp", "contour.db-share-tracked")
		      in failing(rep_tracked["data"]),
		      json.dumps(rep_tracked["data"]["mcp"], ensure_ascii=False)[:700])

		fx_broken = t5_fixture(Path(tmp), "t5-share-broken")
		broken_share = fx_broken.project / ".dsh" / "1c" / "db-share"
		broken_cases = (
			("многострочный", "one\ntwo\n", "строк: 2"),
			("относительный", "../owner\n", "абсолютн"),
			("не-UTF8", b"\xff\xfe\n", "не читается"),
			("каталог вместо файла", None, "не читается"),
		)
		for label, content, needle in broken_cases:
			if content is None:
				if broken_share.exists():
					broken_share.unlink()
				broken_share.mkdir()
			elif isinstance(content, bytes):
				broken_share.write_bytes(content)
			else:
				broken_share.write_text(content, encoding="utf-8")
			rep_broken = fx_broken.report()
			check(f"T5 share — битый ({label}): FAIL contour.db-share-broken",
			      rep_broken["result"].returncode == 1
			      and ("mcp", "contour.db-share-broken")
			      in failing(rep_broken["data"])
			      and needle in (rep_broken["data"]["mcp"]["message"] or ""),
			      json.dumps(rep_broken["data"]["mcp"],
			                 ensure_ascii=False)[:700])

		# ── T5 P1 ревью: --fix не удаляет local за симлинком раскладки ──
		# spec: тикет, «Что делается» 2 — удаление безопасно и в границах
		#       дерева; раскладка-симлинк наружу не даёт трогать чужой файл.
		fx_outside = t5_fixture(Path(tmp), "t5-fix-outside")
		make_worktree(fx_outside.project)
		outside = (Path(tmp) / "t5-fix-outside" / "outside").resolve()
		shutil.copytree(fx_outside.project / ".dsh" / "1c", outside)
		outside_local = outside / "contour.local.json"
		outside_local.write_text(json.dumps({"1c_db": {
			"url": "http://127.0.0.1:1/mcp",
			"desired_url": "http://127.0.0.1:1/mcp"}}), encoding="utf-8")
		shutil.rmtree(fx_outside.project / ".dsh" / "1c")
		os.symlink(outside, fx_outside.project / ".dsh" / "1c")
		rep_outside = fx_outside.report("--fix")
		outside_actions = rep_outside["data"]["fix"]["actions"] or []
		outside_line = [item for item in outside_actions
		                if item["code"] == "fix.contour-local-outside"]
		check("T5 P1 --fix — local за симлинком раскладки не удалён",
		      outside_local.exists(),
		      rep_outside["result"].stdout[-700:])
		check("T5 P1 --fix — отказ назван: файл вне дерева и корень",
		      len(outside_line) == 1
		      and str(outside) in outside_line[0]["message"]
		      and str(fx_outside.project.resolve()) in outside_line[0]["message"],
		      json.dumps(outside_line, ensure_ascii=False)[:700])

		# ── T5 P2 ревью: битый вход владельца share — FAIL, не traceback ──
		# spec: тикет, «Что делается» 3 — владелец резолвит факт/желание;
		#       нечитаемый вход владельца — причина контурного вердикта.
		fx_owner_bad = t5_fixture(Path(tmp), "t5-share-owner-bad")
		bad_owner = make_owner(Path(tmp) / "t5-share-owner-bad", "owner")
		(bad_owner / "v8project.yaml").write_bytes(b"\xff\xfe bad\n")
		(fx_owner_bad.project / ".dsh" / "1c" / "db-share").write_text(
			str(bad_owner) + "\n", encoding="utf-8")
		rep_owner_bad = fx_owner_bad.report()
		check("T5 P2 share — не-UTF8 yaml владельца: FAIL "
		      "contour.db-share-broken, JSON без traceback",
		      rep_owner_bad["result"].returncode == 1
		      and ("mcp", "contour.db-share-broken")
		      in failing(rep_owner_bad["data"])
		      and "не читается" in (rep_owner_bad["data"]["mcp"]["message"] or ""),
		      f"rc={rep_owner_bad['result'].returncode}, "
		      f"out={rep_owner_bad['result'].stdout[-500:]!r}, "
		      f"err={rep_owner_bad['result'].stderr[-500:]!r}")

		# ── T5 P3.3 ревью: NUL в local.root — недействительный факт ──
		# invariant: fail-closed — ошибка resolve даёт вердикт, не traceback.
		fx_nul = t5_fixture(Path(tmp), "t5-local-nul")
		(fx_nul.project / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": "http://127.0.0.1:1/mcp",
				"desired_url": "http://127.0.0.1:1/mcp",
				"root": "bad\u0000root"}}), encoding="utf-8")
		rep_nul = fx_nul.report()
		nul_local = rep_nul["data"]["project"].get("local") or {}
		check("T5 P3.3 — NUL в local.root: FAIL contour.foreign-local, "
		      "verified false, без traceback",
		      rep_nul["result"].returncode == 1
		      and ("mcp", "contour.foreign-local") in failing(rep_nul["data"])
		      and nul_local.get("verified") is False
		      and "bad" in str(nul_local.get("root")),
		      f"rc={rep_nul['result'].returncode}, local={nul_local!r}, "
		      f"err={rep_nul['result'].stderr[-500:]!r}")

		# ── T5 P3.4 ревью: миграционная сводка — нули и нечитаемый local ──
		# spec: тикет, «Что делается» — миграция в отчёте doctor: сколько
		#       деревьев ждут перезапуска; битый local не выпадает молча.
		fx_mig0 = t5_fixture(Path(tmp), "t5-migration-zero")
		write_registry_roots(fx_mig0, [fx_mig0.project])
		rep_mig0 = fx_mig0.report()
		mig0 = [item for item in (rep_mig0["data"]["project"]["messages"] or [])
		        if "ждут перезапуска стенда" in item]
		check("T5 миграция — ветка «ждущих нет»: строка с «нет»",
		      len(mig0) == 1 and "нет" in mig0[0],
		      json.dumps(mig0, ensure_ascii=False)[:600])

		fx_mig = t5_fixture(Path(tmp), "t5-migration-many")
		second = (Path(tmp) / "t5-migration-many" / "second").resolve()
		(second / ".dsh" / "1c").mkdir(parents=True)
		(second / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {"url": "http://127.0.0.1:1/mcp"}}),
			encoding="utf-8")
		third = (Path(tmp) / "t5-migration-many" / "third").resolve()
		(third / ".dsh" / "1c").mkdir(parents=True)
		(third / ".dsh" / "1c" / "contour.local.json").write_bytes(b"{not json")
		write_registry_roots(fx_mig, [fx_mig.project, second, third])
		write_local(fx_mig)
		rep_mig = fx_mig.report()
		mig = [item for item in (rep_mig["data"]["project"]["messages"] or [])
		       if "ждут перезапуска стенда" in item]
		check("T5 миграция — N>1 ждут и нечитаемый local посчитаны раздельно",
		      len(mig) == 1
		      and "local без root): 2" in mig[0]
		      and "local не читается: 1" in mig[0]
		      and str(second) in mig[0] and str(third) in mig[0],
		      json.dumps(mig, ensure_ascii=False)[:800])

		# ── T5 P3.5 ревью: непокрытые ветки db-share ──
		# spec: тикет, «Что делается» 3 — владелец резолвит факт или
		#       желание; отсутствие владельца/пустой/цикл — FAIL.
		fx_fact_owner = t5_fixture(Path(tmp), "t5-share-owner-fact")
		fact_owner = make_owner(Path(tmp) / "t5-share-owner-fact", "owner")
		(fact_owner / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": "http://127.0.0.1:2/mcp",
				"desired_url": "http://127.0.0.1:2/mcp",
				"root": str(fact_owner)}}), encoding="utf-8")
		(fx_fact_owner.project / ".dsh" / "1c" / "db-share").write_text(
			str(fact_owner) + "\n", encoding="utf-8")
		rep_fact_owner = fx_fact_owner.report()
		check("T5 share — владелец резолвит свой факт (own): не FAIL",
		      not [item for item in failing(rep_fact_owner["data"])
		           if item[1].startswith("contour.db-share")]
		      and any("факт резолвится" in item
		              for item in (rep_fact_owner["data"]["mcp"]["messages"] or [])),
		      json.dumps(rep_fact_owner["data"]["mcp"],
		                 ensure_ascii=False)[:700])

		fx_foreign_owner = t5_fixture(Path(tmp), "t5-share-owner-foreign")
		foreign_owner = make_owner(Path(tmp) / "t5-share-owner-foreign", "owner")
		foreign_tree = (Path(tmp) / "t5-share-owner-foreign" / "other").resolve()
		foreign_tree.mkdir(parents=True)
		(foreign_owner / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": "http://127.0.0.1:2/mcp",
				"desired_url": "http://127.0.0.1:2/mcp",
				"root": str(foreign_tree)}}), encoding="utf-8")
		(fx_foreign_owner.project / ".dsh" / "1c" / "db-share").write_text(
			str(foreign_owner) + "\n", encoding="utf-8")
		rep_foreign_owner = fx_foreign_owner.report()
		check("T5 share — local владельца чужой: FAIL contour.db-share-owner",
		      rep_foreign_owner["result"].returncode == 1
		      and ("mcp", "contour.db-share-owner")
		      in failing(rep_foreign_owner["data"])
		      and str(foreign_tree)
		      in (rep_foreign_owner["data"]["mcp"]["message"] or ""),
		      json.dumps(rep_foreign_owner["data"]["mcp"],
		                 ensure_ascii=False)[:700])

		fx_empty_share = t5_fixture(Path(tmp), "t5-share-empty")
		(fx_empty_share.project / ".dsh" / "1c" / "db-share").write_text(
			"", encoding="utf-8")
		rep_empty_share = fx_empty_share.report()
		check("T5 share — пустой файл: FAIL contour.db-share-broken",
		      rep_empty_share["result"].returncode == 1
		      and ("mcp", "contour.db-share-broken")
		      in failing(rep_empty_share["data"])
		      and "пустой" in (rep_empty_share["data"]["mcp"]["message"] or ""),
		      json.dumps(rep_empty_share["data"]["mcp"],
		                 ensure_ascii=False)[:700])

		fx_cycle_share = t5_fixture(Path(tmp), "t5-share-cycle")
		cycle = fx_cycle_share.project / "loop-owner"
		os.symlink("loop-owner", cycle)
		(fx_cycle_share.project / ".dsh" / "1c" / "db-share").write_text(
			str(cycle) + "\n", encoding="utf-8")
		rep_cycle_share = fx_cycle_share.report()
		check("T5 share — цикл ссылок: FAIL contour.db-share-broken",
		      rep_cycle_share["result"].returncode == 1
		      and ("mcp", "contour.db-share-broken")
		      in failing(rep_cycle_share["data"])
		      and "не разрешается"
		      in (rep_cycle_share["data"]["mcp"]["message"] or ""),
		      json.dumps(rep_cycle_share["data"]["mcp"],
		                 ensure_ascii=False)[:700])

		fx_missing_owner = t5_fixture(Path(tmp), "t5-share-missing-owner")
		missing_owner = (Path(tmp) / "t5-share-missing-owner" / "nope").resolve()
		(fx_missing_owner.project / ".dsh" / "1c" / "db-share").write_text(
			str(missing_owner) + "\n", encoding="utf-8")
		rep_missing_owner = fx_missing_owner.report()
		check("T5 share — владельца нет: FAIL contour.db-share-owner",
		      rep_missing_owner["result"].returncode == 1
		      and ("mcp", "contour.db-share-owner")
		      in failing(rep_missing_owner["data"])
		      and "не существует"
		      in (rep_missing_owner["data"]["mcp"]["message"] or ""),
		      json.dumps(rep_missing_owner["data"]["mcp"],
		                 ensure_ascii=False)[:700])

		# ── T6: Г5 — вердикт адреса по правилу Г1 ──
		# spec: docs/plans/worktree-db-url.md, Г5; tickets/worktree-db-url/
		#       03-diagnostics.md, К3.2 — FAIL и dbUrl:null по типизированному
		#       исходу резолвера, а не по отсутствию contour.local.json;
		#       отказ называет корень и команду подъёма; записи и пробы
		#       1c-db* при dbUrl:null не строятся.
		def address_message(rep):
			messages = rep["data"]["mcp"].get("messages") or []
			return next((item for item in messages
			             if "адрес 1c-db не разрешён для " in item), "")

		def refusal_ok(rep, root):
			text = address_message(rep)
			root_real = str(Path(root).resolve())
			return bool(text) and root_real in text \
				and f'start_1c_db.sh" {root_real}' in text \
				and 'bash "$DSH_1C_ROOT/scripts/start_1c_db.sh"' in text

		def no_db_entries(rep):
			items = list(rep["data"]["mcp"].get("records") or []) \
				+ list(rep["data"]["mcp"].get("servers") or [])
			return not any(str(item.get("name", "")).startswith("1c-db")
			               for item in items)

		def no_db_probes(rep):
			messages = rep["data"]["mcp"].get("messages") or []
			return not any("1c-db отвечает" in item
			               or "1c-db не отвечает" in item
			               for item in messages)

		def null_outcome(rep, root):
			mcp = rep["data"]["mcp"]
			return (rep["result"].returncode == 1
			        and refusal_ok(rep, root)
			        and "dbUrl" in mcp and mcp.get("dbUrl") is None
			        and no_db_entries(rep) and no_db_probes(rep))

		def point_contour(fx, url):
			path = fx.project / ".dsh" / "1c" / "contour.json"
			data = json.loads(path.read_text(encoding="utf-8"))
			data["1c_db"]["url"] = url
			path.write_text(json.dumps(data), encoding="utf-8")

		null_probe_log = Path(tmp) / "t6-address-null-probes.log"

		def report_with_probes(fx):
			null_probe_log.unlink(missing_ok=True)
			stub = ProxyStub(stub_script, log=null_probe_log)
			try:
				point_contour(fx, stub.url("main"))
				return fx.report()
			finally:
				stub.close()

		def no_probe_calls():
			return (not null_probe_log.exists()
			        or not null_probe_log.read_text(encoding="utf-8"))

		# ворктри без local и без share: адрес не разрешён; прокси не пробит
		wt_nolocal_log = Path(tmp) / "t6-wt-nolocal.log"
		stub_nolocal = ProxyStub(stub_script, log=wt_nolocal_log)
		try:
			fx_wt_nolocal = t5_fixture(Path(tmp), "t6-address-wt-nolocal")
			make_worktree(fx_wt_nolocal.project)
			point_contour(fx_wt_nolocal, stub_nolocal.url("main"))
			rep_wt_nolocal = fx_wt_nolocal.report()
		finally:
			stub_nolocal.close()
		check("T6 doctor — ворктри без факта и share: FAIL адреса, корень и "
		      "команда подъёма, dbUrl null, записей и проб 1c-db нет",
		      null_outcome(rep_wt_nolocal, fx_wt_nolocal.project)
		      and ("mcp", "contour.db-address")
		      in failing(rep_wt_nolocal["data"])
		      and (not wt_nolocal_log.exists()
		           or not wt_nolocal_log.read_text(encoding="utf-8")),
		      f"rc={rep_wt_nolocal['result'].returncode}, "
		      f"mcp={json.dumps(rep_wt_nolocal['data']['mcp'], ensure_ascii=False)[:900]}, "
		      f"log={wt_nolocal_log.read_text(encoding='utf-8') if wt_nolocal_log.exists() else ''!r}")

		# local без root в ворктри
		fx_wt_noroot = t5_fixture(Path(tmp), "t6-address-wt-no-root")
		make_worktree(fx_wt_noroot.project)
		write_local(fx_wt_noroot)
		rep_wt_noroot = report_with_probes(fx_wt_noroot)
		check("T6 doctor — ворктри с local без root: FAIL local-no-root и "
		      "адреса, dbUrl null, записей 1c-db нет",
		      null_outcome(rep_wt_noroot, fx_wt_noroot.project)
		      and ("mcp", "contour.local-no-root")
		      in failing(rep_wt_noroot["data"])
		      and no_probe_calls(),
		      json.dumps(rep_wt_noroot["data"]["mcp"],
		                 ensure_ascii=False)[:900])

		# устаревший desired_url при своём root
		fx_stale = t5_fixture(Path(tmp), "t6-address-stale")
		make_worktree(fx_stale.project)
		desired_stale = json.loads(
			(fx_stale.project / ".dsh" / "1c" / "contour.json")
			.read_text(encoding="utf-8"))["1c_db"]["url"]
		(fx_stale.project / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": desired_stale,
				"desired_url": "http://127.0.0.1:9/mcp",
				"root": str(fx_stale.project.resolve())}}), encoding="utf-8")
		rep_stale = report_with_probes(fx_stale)
		check("T6 doctor — устаревший desired_url в ворктри: FAIL "
		      "local-stale и адреса, dbUrl null, корень и команда",
		      null_outcome(rep_stale, fx_stale.project)
		      and ("mcp", "contour.local-stale")
		      in failing(rep_stale["data"])
		      and any("desired_url" in item
		              for item in (rep_stale["data"]["mcp"].get("messages") or []))
		      and no_probe_calls(),
		      json.dumps(rep_stale["data"]["mcp"],
		                 ensure_ascii=False)[:900])

		# local с root, но без url
		fx_nourl = t5_fixture(Path(tmp), "t6-address-no-url")
		make_worktree(fx_nourl.project)
		(fx_nourl.project / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"desired_url": "http://127.0.0.1:1/mcp",
				"root": str(fx_nourl.project.resolve())}}), encoding="utf-8")
		rep_nourl = report_with_probes(fx_nourl)
		check("T6 doctor — local без url в ворктри: FAIL local-stale и "
		      "адреса, dbUrl null",
		      null_outcome(rep_nourl, fx_nourl.project)
		      and ("mcp", "contour.local-stale")
		      in failing(rep_nourl["data"])
		      and any("url не записан" in item
		              for item in (rep_nourl["data"]["mcp"].get("messages") or []))
		      and no_probe_calls(),
		      json.dumps(rep_nourl["data"]["mcp"],
		                 ensure_ascii=False)[:900])

		# нечитаемый local в ворктри
		fx_unread_local = t5_fixture(Path(tmp), "t6-address-unreadable")
		make_worktree(fx_unread_local.project)
		(fx_unread_local.project / ".dsh" / "1c" / "contour.local.json").write_text(
			"{not json", encoding="utf-8")
		rep_unread_local = report_with_probes(fx_unread_local)
		check("T6 doctor — нечитаемый local в ворктри: FAIL и адреса, "
		      "dbUrl null, корень и команда",
		      null_outcome(rep_unread_local, fx_unread_local.project)
		      and ("mcp", "mcp.records")
		      in failing(rep_unread_local["data"])
		      and no_probe_calls(),
		      json.dumps(rep_unread_local["data"]["mcp"],
		                 ensure_ascii=False)[:900])

		# чужой root в ворктри
		fx_foreign_addr = t5_fixture(Path(tmp), "t6-address-foreign")
		make_worktree(fx_foreign_addr.project)
		foreign_addr = (Path(tmp) / "t6-address-foreign-tree").resolve()
		foreign_addr.mkdir(parents=True)
		write_local(fx_foreign_addr, root=foreign_addr)
		rep_foreign_addr = report_with_probes(fx_foreign_addr)
		check("T6 doctor — чужой root в ворктри: FAIL foreign-local и "
		      "адреса, dbUrl null",
		      null_outcome(rep_foreign_addr, fx_foreign_addr.project)
		      and ("mcp", "contour.foreign-local")
		      in failing(rep_foreign_addr["data"])
		      and no_probe_calls(),
		      json.dumps(rep_foreign_addr["data"]["mcp"],
		                 ensure_ascii=False)[:900])

		# битый share
		fx_broken_addr = t5_fixture(Path(tmp), "t6-address-share-broken")
		make_worktree(fx_broken_addr.project)
		(fx_broken_addr.project / ".dsh" / "1c" / "db-share").write_text(
			"one\ntwo\n", encoding="utf-8")
		rep_broken_addr = report_with_probes(fx_broken_addr)
		check("T6 doctor — битый db-share: FAIL share-broken и адреса, "
		      "dbUrl null",
		      null_outcome(rep_broken_addr, fx_broken_addr.project)
		      and ("mcp", "contour.db-share-broken")
		      in failing(rep_broken_addr["data"])
		      and no_probe_calls(),
		      json.dumps(rep_broken_addr["data"]["mcp"],
		                 ensure_ascii=False)[:900])

		# владелец-ворктри без факта — share нерезолвящийся
		fx_owner_wt = t5_fixture(Path(tmp) / "t6 space owner",
		                         "project")
		make_worktree(fx_owner_wt.project)
		fx_share_owner_wt = t5_fixture(
			Path(tmp), "t6-address-share-owner-worktree")
		make_worktree(fx_share_owner_wt.project)
		(fx_share_owner_wt.project / ".dsh" / "1c" / "db-share").write_text(
			str(fx_owner_wt.project.resolve()) + "\n", encoding="utf-8")
		rep_owner_wt = report_with_probes(fx_share_owner_wt)
		owner_wt_quoted = shlex.quote(str(fx_owner_wt.project.resolve()))
		check("T6 doctor — владелец-ворктри без факта: FAIL share-owner и "
		      "адреса, dbUrl null, корень и команда; путь владельца "
		      "экранирован",
		      null_outcome(rep_owner_wt, fx_share_owner_wt.project)
		      and ("mcp", "contour.db-share-owner")
		      in failing(rep_owner_wt["data"])
		      and any("владелец-ворктри" in item
		              for item in (rep_owner_wt["data"]["mcp"].get("messages") or []))
		      and any(f'start_1c_db.sh" {owner_wt_quoted}' in item
		              for item in (rep_owner_wt["data"]["mcp"].get("messages") or []))
		      and no_probe_calls(),
		      json.dumps(rep_owner_wt["data"]["mcp"],
		                 ensure_ascii=False)[:900])

		# годный share: адрес владельца и его канал, без FAIL
		share_owner = make_owner(Path(tmp) / "t6-address-share",
		                         "owner", url="http://127.0.0.1:2/mcp",
		                         channel="ownerch")
		fx_valid_share = t5_fixture(Path(tmp), "t6-address-share-wt")
		make_worktree(fx_valid_share.project)
		(fx_valid_share.project / ".dsh" / "1c" / "db-share").write_text(
			str(share_owner) + "\n", encoding="utf-8")
		rep_valid_share = fx_valid_share.report()
		share_expected = "http://127.0.0.1:2/mcp?channel=ownerch"
		share_records = rep_valid_share["data"]["mcp"].get("records") or []
		share_record = next((item for item in share_records
		                     if item.get("name") == "1c-db"), {})
		check("T6 doctor — годный db-share: без FAIL, dbUrl и запись 1c-db "
		      "несут эффективный адрес владельца",
		      not failing(rep_valid_share["data"])
		      and rep_valid_share["data"]["mcp"].get("dbUrl") == share_expected
		      and share_record.get("url") == share_expected
		      and not address_message(rep_valid_share),
		      f"failing={failing(rep_valid_share['data'])}, "
		      f"mcp={json.dumps(rep_valid_share['data']['mcp'], ensure_ascii=False)[:900]}")

		# годный share: владелец с собственным фактом
		share_owner_fact = make_owner(
			Path(tmp) / "t6-address-share-fact", "owner",
			url="http://127.0.0.1:3/mcp")
		(share_owner_fact / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": "http://127.0.0.1:3/mcp",
				"desired_url": "http://127.0.0.1:3/mcp",
				"root": str(share_owner_fact)}}), encoding="utf-8")
		fx_share_fact = t5_fixture(Path(tmp), "t6-address-share-fact-wt")
		make_worktree(fx_share_fact.project)
		(fx_share_fact.project / ".dsh" / "1c" / "db-share").write_text(
			str(share_owner_fact) + "\n", encoding="utf-8")
		rep_share_fact = fx_share_fact.report()
		check("T6 doctor — годный share владельца с фактом: без FAIL, "
		      "dbUrl — эффективный факт владельца",
		      not failing(rep_share_fact["data"])
		      and rep_share_fact["data"]["mcp"].get("dbUrl")
		      == "http://127.0.0.1:3/mcp?channel=default",
		      f"failing={failing(rep_share_fact['data'])}, "
		      f"mcp={json.dumps(rep_share_fact['data']['mcp'], ensure_ascii=False)[:900]}")

		# основное дерево без факта — без нового FAIL
		fx_main_addr = t5_fixture(Path(tmp), "t6-address-main")
		main_desired = "http://127.0.0.1:10/mcp"
		point_contour(fx_main_addr, main_desired)
		rep_main_addr = fx_main_addr.report()
		check("T6 doctor — основное дерево без факта: без нового FAIL, "
		      "dbUrl — желаемый адрес",
		      rep_main_addr["result"].returncode == 0
		      and not failing(rep_main_addr["data"])
		      and rep_main_addr["data"]["mcp"].get("dbUrl")
		      == f"{main_desired}?channel=default"
		      and not address_message(rep_main_addr),
		      f"failing={failing(rep_main_addr['data'])}, "
		      f"mcp={json.dumps(rep_main_addr['data']['mcp'], ensure_ascii=False)[:900]}")

		# P2 панели: WARN local-stale в основном дереве — при desired
		# доставка идёт желаемым адресом, без обещания при отказе резолвера.
		fx_main_stale = t5_fixture(Path(tmp), "t6-address-main-stale")
		(fx_main_stale.project / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": "http://127.0.0.1:1/mcp",
				"desired_url": "http://127.0.0.1:9/mcp",
				"root": str(fx_main_stale.project.resolve())}}),
			encoding="utf-8")
		rep_main_stale = fx_main_stale.report()
		main_stale_messages = rep_main_stale["data"]["mcp"].get("messages") or []
		main_stale_warn = next(
			(item for item in main_stale_messages
			 if "local с root дерева" in item), "")
		check("T6 doctor — основное дерево, устаревший local при desired: "
		      "WARN говорит про желаемый адрес, не про отказ",
		      rep_main_stale["result"].returncode == 0
		      and not failing(rep_main_stale["data"])
		      and "доставка идёт желаемым адресом" in main_stale_warn
		      and "адрес 1c-db не разрешён" not in main_stale_warn
		      and rep_main_stale["data"]["mcp"].get("dbUrl")
		      == "http://127.0.0.1:1/mcp?channel=default",
		      f"failing={failing(rep_main_stale['data'])}, "
		      f"warn={main_stale_warn!r}, "
		      f"mcp={json.dumps(rep_main_stale['data']['mcp'], ensure_ascii=False)[:900]}")

		# P2 панели: нечитаемый contour.json в основном дереве — detail
		# местного факта называет фактическую причину отказа резолвера,
		# а WARN не обещает доставку.
		fx_unread_contour = t5_fixture(
			Path(tmp), "t6-address-unreadable-contour")
		(fx_unread_contour.project / ".dsh" / "1c" / "contour.json").write_text(
			"{not json", encoding="utf-8")
		(fx_unread_contour.project / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": "http://127.0.0.1:6003/mcp",
				"desired_url": "http://127.0.0.1:6003/mcp",
				"root": str(fx_unread_contour.project.resolve())}}),
			encoding="utf-8")
		rep_unread_contour = fx_unread_contour.report()
		unread_messages = rep_unread_contour["data"]["mcp"].get("messages") or []
		unread_local_warn = next(
			(item for item in unread_messages
			 if "local с root дерева" in item), "")
		check("T6 doctor — нечитаемый contour.json: WARN local-stale называет "
		      "фактическую причину отказа (нечитаемый вход), не desired_url; "
		      "адрес не разрешён, dbUrl null",
		      null_outcome(rep_unread_contour, fx_unread_contour.project)
		      and "нечитаемый вход" in unread_local_warn
		      and "contour.json" in unread_local_warn
		      and "следующий шаг" in unread_local_warn
		      and "url не записан" not in unread_local_warn
		      and "доставка идёт желаемым" not in unread_local_warn,
		      f"warn={unread_local_warn!r}, "
		      f"mcp={json.dumps(rep_unread_contour['data']['mcp'], ensure_ascii=False)[:900]}")

		# P3 панели: путь с пробелом в команде подъёма экранирован
		fx_space = t5_fixture(Path(tmp) / "t6 space path", "project")
		make_worktree(fx_space.project)
		space_root = str(fx_space.project.resolve())
		space_quoted = shlex.quote(space_root)
		(fx_space.project / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": {
				"url": "http://127.0.0.1:1/mcp",
				"desired_url": "http://127.0.0.1:9/mcp",
				"root": space_root}}), encoding="utf-8")
		rep_space = report_with_probes(fx_space)
		space_messages = rep_space["data"]["mcp"].get("messages") or []
		space_address = address_message(rep_space)
		check("T6 doctor — путь с пробелом в команде подъёма экранирован "
		      "shell-аргументом (local-stale и отказ адреса)",
		      rep_space["result"].returncode == 1
		      and "dbUrl" in rep_space["data"]["mcp"]
		      and rep_space["data"]["mcp"].get("dbUrl") is None
		      and no_db_entries(rep_space) and no_db_probes(rep_space)
		      and f'start_1c_db.sh" {space_quoted}' in space_address
		      and any("local с root дерева" in item
		              and f'start_1c_db.sh" {space_quoted}' in item
		              for item in space_messages)
		      and no_probe_calls(),
		      f"address={space_address!r}, "
		      f"mcp={json.dumps(rep_space['data']['mcp'], ensure_ascii=False)[:1000]}")

		# db-instances.yaml в ворктри без стенда: URL не строится, проб нет
		inst_log = Path(tmp) / "t6-wt-instances.log"
		stub_instances = ProxyStub(stub_script, log=inst_log)
		try:
			fx_wt_inst = t5_fixture(Path(tmp), "t6-address-wt-instances")
			make_worktree(fx_wt_inst.project)
			point_contour(fx_wt_inst, stub_instances.url("main"))
			(fx_wt_inst.project / ".dsh" / "1c" / "db-instances.yaml").write_text(
				"instances:\n"
				"  inst2:\n"
				"    channel: inst2\n"
				"    connection: File=x\n"
				"    user: u\n"
				'    password: ""\n', encoding="utf-8")
			rep_wt_inst = fx_wt_inst.report()
		finally:
			stub_instances.close()
		inst_records = rep_wt_inst["data"]["mcp"].get("records") or []
		check("T6 doctor — db-instances.yaml в ворктри без стенда: FAIL "
		      "адреса, URL не строится, записей 1c-db* и проб нет, --json цел",
		      null_outcome(rep_wt_inst, fx_wt_inst.project)
		      and any(item.get("name") == "1c-kd" for item in inst_records)
		      and not any(item.get("name") == "1c-db-inst2"
		                  for item in inst_records)
		      and (not inst_log.exists()
		           or not inst_log.read_text(encoding="utf-8"))
		      and not (rep_wt_inst["data"]["mcp"].get("channels") or []),
		      f"rc={rep_wt_inst['result'].returncode}, "
		      f"mcp={json.dumps(rep_wt_inst['data']['mcp'], ensure_ascii=False)[:900]}, "
		      f"log={inst_log.read_text(encoding='utf-8') if inst_log.exists() else ''!r}")

		return summary()


if __name__ == "__main__":
	sys.exit(main())
