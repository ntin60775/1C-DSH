#!/usr/bin/env python3
"""init_worktree.sh: ворктри не наследует чужую привязку к базе.

spec: docs/plans/tree-base-isolation.md, «Готово» п. 2 — init не копирует
`contour.local.json`; абсолютный `File=` под основным деревом нормализуется
в относительный (иначе отказ с сообщением); маркер `test` — только для
локальной файловой базы внутри дерева (флаг `--test-contour` упразднён);
`--share-base` пишет `db-share` с realpath и предупреждает, если файл не в
git-ignore.
invariant: docs/plans/tree-base-isolation.md, «Модель» — база ворктри своя
копия (относительный путь от корня), чужая/внешняя привязка не переносится
молча; «Ограничения» — путь вне основного дерева нормализовать некуда.
 spec: issues/01-worktree-ignored-inputs.md (GitHub #34) — init переносит
 все машино-локальные входы (`.agents/packs`, `tools/`, `build/.ibsrv/ibases.json`
 под базу ворктри), не перезаписывает существующее, не вкладывает каталоги
 при повторе, в конце печатает точный список недостающего; единая команда
 создания ворктри — `scripts/worktree_new.sh`.
 spec: docs/plans/worktree-test-python.md#Г6 — init_worktree.sh проверяет
 интерпретатор testpilot резолвером contour.json целевого дерева и импорт
 pytest, onec_db, testpilot; неготовность — WARN с путём, источником,
 причиной и модулями без падения инициализации; печатает команду
 run_e2e.sh с корнем дерева и абсолютным путём пакета.

Фикстуры — временный git-репозиторий с основным деревом и настоящим
`git worktree`; ожидаемые пути берутся из раскладки фикстуры, не из кода
скрипта. Запуск: python3 tests/test_init_worktree.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "init_worktree.sh"
NEW_SCRIPT = REPO / "scripts" / "worktree_new.sh"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, script_env, summary  # noqa: E402


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
	result = subprocess.run(["git", *args], cwd=str(cwd),
	                        capture_output=True, text=True)
	if result.returncode != 0:
		raise RuntimeError(f"git {' '.join(args)}: {result.stderr}")
	return result


def make_main(base: Path) -> Path:
	"""Основное дерево: коммит v8project.yaml и .gitignore, прочее — local."""
	main = (base / "main").resolve()
	main.mkdir(parents=True)
	git(main, "init", "-q", "-b", "main")
	git(main, "config", "user.email", "test@example.com")
	git(main, "config", "user.name", "test")
	(main / "v8project.yaml").write_text(
		"workPath: build\n"
		"source-set:\n  - name: main\n    type: CONFIGURATION\n    path: src/cf\n",
		encoding="utf-8")
	(main / ".gitignore").write_text(
		"build/\n"
		"v8project.local.yaml\n"
		".dsh/1c/contour.local.json\n"
		".dsh/1c/testpilot/profiles.yaml\n"
		".dsh/1c/db-instances.yaml\n"
		".dsh/1c/contour\n",
		encoding="utf-8")
	(main / ".dsh" / "1c").mkdir(parents=True)
	(main / ".dsh" / "1c" / "contour.json").write_text(
		'{"1c_db": {"url": "http://127.0.0.1:6999/mcp"}}', encoding="utf-8")
	git(main, "add", "-A")
	git(main, "commit", "-q", "-m", "fixture")
	return main


def seed_main(main: Path, connection: str, profile_base: str = None,
              connection_raw: str = None, profile_base_raw: str = None) -> None:
	"""Машино-локальные входы основного дерева; contour.local — чужой факт.

	`connection_raw`/`profile_base_raw` — скаляр целиком (кавычки, inline-
	комментарий), когда кейсу нужна форма записи, а не только значение.
	"""
	connection_line = connection_raw if connection_raw is not None else f"'{connection}'"
	(main / "v8project.local.yaml").write_text(
		f"infobases:\n  origin:\n    connection: {connection_line}\n",
		encoding="utf-8")
	layout = main / ".dsh" / "1c"
	(layout / "testpilot").mkdir(parents=True)
	(layout / "contour.local.json").write_text(
		'{"1c_db": {"url": "http://127.0.0.1:6999/mcp", '
		'"desired_url": "http://127.0.0.1:6999/mcp", '
		f'"root": "{main}"}}}}', encoding="utf-8")
	(layout / "db-instances.yaml").write_text("instances: {}\n", encoding="utf-8")
	base = profile_base if profile_base is not None else str(main / "build" / "ib")
	base_line = profile_base_raw if profile_base_raw is not None else base
	(layout / "testpilot" / "profiles.yaml").write_text(
		"profiles:\n"
		"  main:\n"
		f"    base: {base_line}\n"
		"    user: test\n"
		"    password: ''\n"
		"    desktop: isolated\n",
		encoding="utf-8")
	(main / "build" / "tools").mkdir(parents=True)
	(main / "build" / "tools" / "readme.txt").write_text("tools\n", encoding="utf-8")
	(main / "build" / "ib").mkdir(parents=True)
	(main / "build" / "ib" / "1Cv8.1CL").write_text("ib\n", encoding="utf-8")


def add_worktree(main: Path, path: Path) -> Path:
	"""Настоящий git worktree рядом с основным деревом."""
	path.parent.mkdir(parents=True, exist_ok=True)
	git(main, "worktree", "add", "-q", "-b", path.name, str(path), "HEAD")
	return path


def init_env(extra=None, default_home=None) -> dict:
	"""Окружение init: без операторского TESTPILOT_PYTHON и чужого HOME."""
	values = {"TESTPILOT_PYTHON": ""}
	if default_home is not None:
		values["HOME"] = str(default_home)
	values.update(extra or {})
	return script_env(**values)


def run_init(worktree: Path, *args: str,
             extra_env: dict = None) -> subprocess.CompletedProcess:
	return subprocess.run(
		["bash", str(SCRIPT), str(worktree), *args],
		capture_output=True, text=True, cwd=str(worktree.parent),
		env=init_env(extra_env, worktree.parent / ".test-home"))


def run_new(cwd: Path, *args: str,
            extra_env: dict = None) -> subprocess.CompletedProcess:
	return subprocess.run(
		["bash", str(NEW_SCRIPT), *args],
		capture_output=True, text=True, cwd=str(cwd),
		env=init_env(extra_env, cwd / ".test-home"))


def seed_local_extras(main: Path) -> None:
	"""Игнорируемые входы, которые checkout в ворктри не приносит."""
	packs = main / ".agents" / "packs" / "pack-one"
	packs.mkdir(parents=True, exist_ok=True)
	(packs / "README.md").write_text("pack\n", encoding="utf-8")
	skills = main / ".agents" / "skills" / "skill-one"
	skills.mkdir(parents=True, exist_ok=True)
	(skills / "SKILL.md").write_text("skill\n", encoding="utf-8")
	(main / "tools" / "mcp").mkdir(parents=True, exist_ok=True)
	(main / "tools" / "ibsrv.sh").write_text("main-ibsrv\n", encoding="utf-8")
	(main / "tools" / "mcp" / "srv.py").write_text("mcp\n", encoding="utf-8")
	(main / "tools" / "AGENTS.md").write_text("tools agents\n", encoding="utf-8")


def yaml_scalar(raw: str) -> str:
	"""Скаляр фикстуры: кавычки и inline-комментарий вне кавычек."""
	raw = raw.strip()
	if raw[:1] in ("'", '"'):
		end = raw.find(raw[0], 1)
		if end >= 0:
			return raw[1:end]
	index = raw.find(" #")
	if index >= 0:
		raw = raw[:index].rstrip()
	return raw


def connection_of(path: Path):
	"""Строка connection из local-слоя (YAML-кавычки и комментарий сняты)."""
	text = path.read_text(encoding="utf-8")
	m = re.search(r"(?m)^\s+connection:\s*(.+?)\s*$", text)
	return yaml_scalar(m.group(1)) if m else None


def profile_base_of(path: Path):
	"""Поле base профиля main (YAML-кавычки и комментарий сняты)."""
	text = path.read_text(encoding="utf-8")
	m = re.search(r"(?m)^\s+base:\s*(.+?)\s*$", text)
	return yaml_scalar(m.group(1)) if m else None


def marker_of(worktree: Path):
	path = worktree / ".dsh" / "1c" / "contour"
	return path.read_text(encoding="utf-8").strip() if path.is_file() else None


def set_python_key(root: Path, value: str) -> None:
	"""Записать 1c.testpilot.python в contour.json дерева."""
	path = root / ".dsh" / "1c" / "contour.json"
	data = json.loads(path.read_text(encoding="utf-8"))
	section = data.setdefault("1c", {})
	section.setdefault("testpilot", {})["python"] = value
	path.write_text(json.dumps(data), encoding="utf-8")


def fake_interpreter(path: Path, *, fail_modules=(),
                     error_modules=()) -> Path:
	"""Фейковый Python: импорты перечисленных модулей дают ненулевой код.

	`fail_modules` — нет модуля (`No module named`), `error_modules` — иная
	ошибка интерпретатора при импорте.
	"""
	path.parent.mkdir(parents=True, exist_ok=True)
	lines = ["#!/bin/sh"]
	if fail_modules or error_modules:
		lines += ['if [ "$1" = "-c" ]; then', '  case "$2" in']
		for module in fail_modules:
			lines.append(f'    "import {module}") echo "No module named {module}" >&2; exit 1;;')
		for module in error_modules:
			lines.append(
				f'    "import {module}") echo "RuntimeError: поломка '
				f'интерпретатора при импорте {module}" >&2; exit 1;;')
		lines += ["  esac", "fi"]
	lines.append("exit 0")
	path.write_text("\n".join(lines) + "\n", encoding="utf-8")
	path.chmod(0o755)
	return path


def run_command(worktree: Path) -> str:
	"""Готовая команда прогона с корнем дерева и абсолютным путём пакета."""
	return (f'cd "{worktree}" && bash "{REPO / "scripts" / "run_e2e.sh"}" '
	        f'[профиль] [TESTS…]')


def case_testpilot_env(base: Path) -> None:
	"""Т3: тестовое окружение testpilot целевого дерева и команда прогона.

	spec: docs/plans/worktree-test-python.md#Г6 — резолвер по contour.json
	целевого дерева (не основного), WARN с путём/источником/причиной/
	модулями при неготовности, команда run_e2e.sh с абсолютным путём пакета.
	"""
	main = make_main(base / "tpenv")
	seed_main(main, f"File={main}/build/ib")
	pythons = base / "tpenv" / "pythons"
	main_python = fake_interpreter(
		pythons / "main-python",
		fail_modules=("pytest", "onec_db", "testpilot"))
	target_python = fake_interpreter(pythons / "target-python")
	missing_python = pythons / "missing-python"

	# ── Готовый нестандартный интерпретатор цели, а не основного дерева ──
	worktree = add_worktree(main, base / "tpenv" / "wt-ready")
	set_python_key(main, str(main_python))
	set_python_key(worktree, str(target_python))
	result = run_init(worktree)
	out = result.stdout + result.stderr
	check("tpenv: готовый интерпретатор — init exit 0", result.returncode == 0,
	      out[-1200:])
	check("tpenv: выбран ключ contour.json целевого дерева",
	      f"✓ интерпретатор testpilot: {target_python} "
	      "(.dsh/1c/contour.json: 1c.testpilot.python)" in out
	      and str(main_python) not in out,
	      out[-1200:])
	check("tpenv: названы модули pytest, onec_db, testpilot",
	      "pytest, onec_db, testpilot" in out, out[-1200:])
	check("tpenv: команда прогона с корнем дерева и абсолютным путём пакета",
	      run_command(worktree) in out, out[-1200:])

	# ── Неготовый интерпретатор: WARN с путём, источником, причиной и
	# модулями; инициализация успешна, команда напечатана ──
	worktree_missing = add_worktree(main, base / "tpenv" / "wt-missing-python")
	set_python_key(worktree_missing, str(missing_python))
	result = run_init(worktree_missing)
	out = result.stdout + result.stderr
	check("tpenv: неготовый интерпретатор — init exit 0", result.returncode == 0,
	      out[-1200:])
	check("tpenv: WARN с путём, источником и причиной",
	      "WARN: интерпретатор testpilot:" in out
	      and str(missing_python) in out
	      and ".dsh/1c/contour.json: 1c.testpilot.python" in out
	      and "путь не существует" in out
	      and "pytest, onec_db, testpilot" in out,
	      out[-1200:])
	check("tpenv: при WARN команда прогона напечатана",
	      run_command(worktree_missing) in out, out[-1200:])

	# ── Отсутствующий модуль (каждый из трёх): WARN называет модуль и
	# подсказку установки ──
	for module in ("pytest", "onec_db", "testpilot"):
		no_module_python = fake_interpreter(
			pythons / f"no-{module}", fail_modules=(module,))
		worktree_module = add_worktree(
			main, base / "tpenv" / f"wt-module-{module}")
		set_python_key(worktree_module, str(no_module_python))
		result = run_init(worktree_module)
		out = result.stdout + result.stderr
		check(f"tpenv: нет {module} — init exit 0",
		      result.returncode == 0, out[-1200:])
		check(f"tpenv: WARN о {module} называет путь, источник, причину и модуль",
		      "WARN: интерпретатор testpilot:" in out
		      and str(no_module_python) in out
		      and ".dsh/1c/contour.json: 1c.testpilot.python" in out
		      and f"нет модулей: {module}" in out
		      and "scripts/install_testpilot.sh" in out,
		      out[-1200:])
		check(f"tpenv: при WARN о {module} команда прогона напечатана",
		      run_command(worktree_module) in out, out[-1200:])

	# ── Иная ошибка интерпретатора при импорте: WARN отличает её от
	# отсутствия модуля и называет причину ──
	error_python = fake_interpreter(
		pythons / "error-python", error_modules=("testpilot",))
	worktree_error = add_worktree(main, base / "tpenv" / "wt-import-error")
	set_python_key(worktree_error, str(error_python))
	result = run_init(worktree_error)
	out = result.stdout + result.stderr
	check("tpenv: иная ошибка импорта — init exit 0",
	      result.returncode == 0, out[-1200:])
	check("tpenv: WARN отличает ошибку интерпретатора от отсутствия модуля",
	      "WARN: интерпретатор testpilot:" in out
	      and str(error_python) in out
	      and ".dsh/1c/contour.json: 1c.testpilot.python" in out
	      and "ошибка импорта: testpilot:" in out
	      and "RuntimeError" in out
	      and "нет модулей:" not in out
	      and "scripts/install_testpilot.sh" in out,
	      out[-1200:])

	# ── Исчерпание источников: подсказка установки в WARN не дублируется
	# после reason резолвера ──
	worktree_nosource = add_worktree(
		main, base / "tpenv" / "wt-no-source")
	result = run_init(worktree_nosource)
	out = result.stdout + result.stderr
	check("tpenv: неготовый интерпретатор без источников — init exit 0",
	      result.returncode == 0, out[-1200:])
	check("tpenv: подсказка установки в WARN не дублируется",
	      "WARN: интерпретатор testpilot:" in out
	      and out.count("scripts/install_testpilot.sh") == 1
	      and "модули не проверены" in out,
	      out[-1200:])

	# ── Явно невалидный путь ключа при живом стандартном venv: WARN без
	# подмены стандартным интерпретатором ──
	live_home = base / "tpenv" / "live-home"
	standard_python = fake_interpreter(
		live_home / ".local" / "venvs" / "1c-testpilot" / "bin" / "python")
	worktree_live = add_worktree(main, base / "tpenv" / "wt-live-venv")
	set_python_key(worktree_live, str(missing_python))
	result = run_init(worktree_live, extra_env={"HOME": str(live_home)})
	out = result.stdout + result.stderr
	check("tpenv: невалидный ключ при живом venv — init exit 0",
	      result.returncode == 0, out[-1200:])
	check("tpenv: невалидный ключ при живом venv — WARN без подмены",
	      "WARN: интерпретатор testpilot:" in out
	      and str(missing_python) in out
	      and ".dsh/1c/contour.json: 1c.testpilot.python" in out
	      and "путь не существует" in out
	      and str(standard_python) not in out,
	      out[-1200:])
	check("tpenv: при невалидном ключе команда прогона напечатана",
	      run_command(worktree_live) in out, out[-1200:])


def case_file_base(base: Path) -> None:
	"""Файловая база: абсолютный путь под main → относительный, маркер test."""
	main = make_main(base / "file")
	seed_main(main, f"File={main}/build/ib")
	worktree = add_worktree(main, base / "file" / "wt-file")
	result = run_init(worktree, "--test-contour")
	out = result.stdout + result.stderr

	check("file: init exit 0", result.returncode == 0, out[-800:])
	check("file: contour.local.json не скопирован",
	      not (worktree / ".dsh" / "1c" / "contour.local.json").exists())
	check("file: contour.local.json основного дерева не тронут",
	      (main / ".dsh" / "1c" / "contour.local.json").is_file())
	check("file: маркер контура test", marker_of(worktree) == "test",
	      repr(marker_of(worktree)))
	check("file: строка контура test в выводе", "контур: test" in out, out[-500:])
	check("file: абсолютный File= стал относительным",
	      connection_of(worktree / "v8project.local.yaml") == "File=build/ib",
	      repr(connection_of(worktree / "v8project.local.yaml")))
	check("file: абсолютный путь в основном дереве не переписан",
	      connection_of(main / "v8project.local.yaml") == f"File={main}/build/ib",
	      repr(connection_of(main / "v8project.local.yaml")))
	profile = worktree / ".dsh" / "1c" / "testpilot" / "profiles.yaml"
	profile_base = profile_base_of(profile)
	check("file: base профиля стал относительным",
	      profile_base is not None and not os.path.isabs(profile_base),
	      repr(profile_base))
	check("file: base профиля резолвится в копию базы ворктри",
	      profile_base is not None
	      and (profile.parent / profile_base).resolve() == (worktree / "build" / "ib").resolve(),
	      f"{profile_base!r} -> "
	      f"{(profile.parent / profile_base).resolve() if profile_base else None}")
	check("file: база скопирована в ворктри",
	      (worktree / "build" / "ib" / "1Cv8.1CL").is_file())
	check("file: db-instances.yaml скопирован",
	      (worktree / ".dsh" / "1c" / "db-instances.yaml").is_file())
	check("file: --test-contour принят и объяснён как автоматический",
	      "--test-contour" in out and "автоматическ" in out.lower(), out[-500:])


def case_secondary_base(base: Path) -> None:
	"""Вторая база только в основном дереве: профиль и инстанс убираются."""
	main = make_main(base / "secondary")
	seed_main(main, f"File={main}/build/ib")
	(main / "build" / "ib-base2").mkdir(parents=True)
	(main / "build" / "ib-base2" / "1Cv8.1CL").write_text("ib2\n", encoding="utf-8")
	profiles = main / ".dsh" / "1c" / "testpilot" / "profiles.yaml"
	profiles.write_text(
		"profiles:\n"
		"  main:\n"
		f"    base: {main}/build/ib\n"
		"    user: test\n"
		"    password: ''\n"
		"    desktop: isolated\n"
		"  base2:\n"
		f"    base: {main}/build/ib-base2\n"
		"    user: test\n"
		"    password: ''\n"
		"    desktop: isolated\n",
		encoding="utf-8")
	(main / ".dsh" / "1c" / "db-instances.yaml").write_text(
		"instances:\n"
		"  main:\n"
		f"    connection: File={main}/build/ib\n"
		"    user: test\n"
		"    password: ''\n"
		"  base2:\n"
		f"    connection: File={main}/build/ib-base2\n"
		"    user: test\n"
		"    password: ''\n",
		encoding="utf-8")
	worktree = add_worktree(main, base / "secondary" / "wt-secondary")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("secondary: init exit 0", result.returncode == 0, out[-800:])
	wt_profiles = (worktree / ".dsh" / "1c" / "testpilot"
	               / "profiles.yaml").read_text(encoding="utf-8")
	check("secondary: профиль main остался",
	      "  main:" in wt_profiles and "base2" not in wt_profiles,
	      wt_profiles)
	check("secondary: убранный профиль назван в выводе",
	      "профиль base2 убран" in out, out[-500:])
	wt_instances = (worktree / ".dsh" / "1c"
	                / "db-instances.yaml").read_text(encoding="utf-8")
	check("secondary: инстанс main остался и нормализован",
	      "  main:" in wt_instances and "File=build/ib" in wt_instances
	      and "base2" not in wt_instances, wt_instances)
	check("secondary: убранный инстанс назван в выводе",
	      "инстанс base2 убран" in out, out[-500:])

	sys.path.insert(0, str(REPO / "scripts"))
	import doctor as doctor_module  # noqa: E402
	report = doctor_module.Report(True)
	doctor_module._check_profile_bases(
		report, worktree / ".dsh" / "1c" / "testpilot" / "profiles.yaml")
	check("secondary: doctor не ругается на base профилей",
	      report.sections["mcp"]["status"] == "ok",
	      report.sections["mcp"])


def case_srvr(base: Path) -> None:
	"""Серверная база: --test-contour игнорируется, маркера нет, prod."""
	main = make_main(base / "srvr")
	seed_main(main, 'Srvr="host";Ref="base";')
	worktree = add_worktree(main, base / "srvr" / "wt-srvr")
	result = run_init(worktree, "--test-contour")
	out = result.stdout + result.stderr

	check("srvr: init exit 0", result.returncode == 0, out[-800:])
	check("srvr: маркера нет даже с --test-contour", marker_of(worktree) is None,
	      repr(marker_of(worktree)))
	check("srvr: строка контура prod (серверная база)",
	      "контур: prod (серверная база)" in out, out[-500:])
	check("srvr: contour.local.json не скопирован",
	      not (worktree / ".dsh" / "1c" / "contour.local.json").exists())
	check("srvr: Srvr= перенесён как есть",
	      connection_of(worktree / "v8project.local.yaml") == 'Srvr="host";Ref="base";',
	      repr(connection_of(worktree / "v8project.local.yaml")))


def case_external_file(base: Path) -> None:
	"""Файловая база вне дерева: маркера нет, в выводе prod (внешняя)."""
	main = make_main(base / "external")
	seed_main(main, "File=../outside-ib")
	(base / "external" / "outside-ib").mkdir(parents=True)
	worktree = add_worktree(main, base / "external" / "wt-external")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("external: init exit 0", result.returncode == 0, out[-800:])
	check("external: маркера нет", marker_of(worktree) is None,
	      repr(marker_of(worktree)))
	check("external: строка контура prod (внешняя файловая база)",
	      "контур: prod (внешняя файловая база)" in out, out[-500:])
	check("external: contour.local.json не скопирован",
	      not (worktree / ".dsh" / "1c" / "contour.local.json").exists())


def case_quoted_comment(base: Path) -> None:
	"""Кавычки + inline-комментарий в connection и base — нормализуются."""
	main = make_main(base / "quoted")
	seed_main(
		main, f"File={main}/build/ib",
		connection_raw=f"'File={main}/build/ib' # копия базы",
		profile_base_raw=f"'{main}/build/ib' # база")
	worktree = add_worktree(main, base / "quoted" / "wt-quoted")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("quoted: init exit 0", result.returncode == 0, out[-800:])
	check("quoted: connection нормализован при кавычках и комментарии",
	      connection_of(worktree / "v8project.local.yaml") == "File=build/ib",
	      repr(connection_of(worktree / "v8project.local.yaml")))
	profile = worktree / ".dsh" / "1c" / "testpilot" / "profiles.yaml"
	profile_base = profile_base_of(profile)
	check("quoted: base профиля нормализован при кавычках и комментарии",
	      profile_base is not None and not os.path.isabs(profile_base)
	      and (profile.parent / profile_base).resolve()
	      == (worktree / "build" / "ib").resolve(),
	      repr(profile_base))
	check("quoted: маркер test", marker_of(worktree) == "test",
	      repr(marker_of(worktree)))
	check("quoted: база скопирована в ворктри",
	      (worktree / "build" / "ib" / "1Cv8.1CL").is_file())


def case_blank_comment_context(base: Path) -> None:
	"""Пустая строка и комментарий в колонке 0 не сбрасывают origin."""
	main = make_main(base / "blank")
	seed_main(main, f"File={main}/build/ib")
	(main / "v8project.local.yaml").write_text(
		"infobases:\n"
		"  origin:\n"
		"\n"
		"# комментарий перед connection\n"
		f"    connection: 'File={main}/build/ib'\n",
		encoding="utf-8")
	worktree = add_worktree(main, base / "blank" / "wt-blank")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("blank: init exit 0", result.returncode == 0, out[-800:])
	check("blank: connection нормализован через пустую строку и комментарий",
	      connection_of(worktree / "v8project.local.yaml") == "File=build/ib",
	      repr(connection_of(worktree / "v8project.local.yaml")))
	check("blank: маркер test", marker_of(worktree) == "test",
	      repr(marker_of(worktree)))
	check("blank: база скопирована в ворктри",
	      (worktree / "build" / "ib" / "1Cv8.1CL").is_file())


def case_lowercase_file(base: Path) -> None:
	"""`file=` нижним регистром — та же файловая база, не «серверная»."""
	main = make_main(base / "lower")
	seed_main(main, "file=build/ib")
	worktree = add_worktree(main, base / "lower" / "wt-lower")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("lower: init exit 0", result.returncode == 0, out[-800:])
	check("lower: connection остался file= (регистр входа не меняется)",
	      connection_of(worktree / "v8project.local.yaml") == "file=build/ib",
	      repr(connection_of(worktree / "v8project.local.yaml")))
	check("lower: маркер test", marker_of(worktree) == "test",
	      repr(marker_of(worktree)))
	check("lower: строки «база серверная» нет", "база серверная" not in out,
	      out[-500:])
	check("lower: база скопирована в ворктри",
	      (worktree / "build" / "ib" / "1Cv8.1CL").is_file())


def case_existing_marker(base: Path) -> None:
	"""Существующий явный маркер не перезаписывается автоматическим test."""
	main = make_main(base / "marker")
	seed_main(main, "File=build/ib")
	worktree = add_worktree(main, base / "marker" / "wt-marker")
	(worktree / ".dsh" / "1c" / "contour").write_text("prod\n", encoding="utf-8")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("marker: init exit 0", result.returncode == 0, out[-800:])
	check("marker: явный prod сохранён", marker_of(worktree) == "prod",
	      repr(marker_of(worktree)))
	check("marker: в выводе «маркер уже стоит» со значением",
	      "маркер уже стоит" in out and "prod" in out, out[-500:])


def case_init_reminder(base: Path) -> None:
	"""Напоминание init: обычный запуск, --share-base, свой факт, db-share."""
	# spec: docs/plans/worktree-db-url.md, Г8 — напоминание init по
	# состоянию дерева; tickets/worktree-db-url/05-canon-init.md, К5.3.
	main = make_main(base / "reminder")
	seed_main(main, f"File={main}/build/ib")
	worktree = add_worktree(main, base / "reminder" / "wt-reminder")
	result = run_init(worktree)
	out = result.stdout + result.stderr
	command = f'bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" "{worktree}"'
	lines = [line for line in result.stdout.splitlines()
	         if "1c-db" in line and "напомин" in line.lower()]
	line = lines[0] if lines else ""

	check("reminder: обычный init exit 0", result.returncode == 0,
	      out[-800:])
	check("reminder: строка напоминания обычного запуска", bool(lines),
	      out[-800:])
	check("reminder: без своего стенда и db-share адрес после подъёма",
	      "без своего стенда" in line and "db-share" in line
	      and "адрес 1c-db" in line and "после подъёма" in line, line)
	check("reminder: исполнимая команда подъёма", command in line, line)
	check("reminder: contour.local.json не скопирован",
	      not (worktree / ".dsh" / "1c" / "contour.local.json").exists())

	shared = add_worktree(main, base / "reminder" / "wt-reminder-share")
	result = run_init(shared, "--share-base", str(main))
	out = result.stdout + result.stderr
	lines = [line for line in result.stdout.splitlines()
	         if "1c-db" in line and "напомин" in line.lower()]
	line = lines[0] if lines else ""
	check("reminder: --share-base init exit 0", result.returncode == 0,
	      out[-800:])
	check("reminder: строка напоминания --share-base", bool(lines),
	      out[-800:])
	check("reminder: при --share-base адрес даёт владелец",
	      "владелец" in line and "db-share" in line, line)
	check("reminder: --share-base contour.local.json не скопирован",
	      not (shared / ".dsh" / "1c" / "contour.local.json").exists())

	again = run_init(shared)
	out_again = again.stdout + again.stderr
	lines = [line for line in again.stdout.splitlines()
	         if "1c-db" in line and "напомин" in line.lower()]
	line = lines[0] if lines else ""
	check("reminder: повторный init exit 0", again.returncode == 0,
	      out_again[-800:])
	check("reminder: существующий db-share называет владельца",
	      "владелец" in line and "db-share" in line
	      and "start_1c_db.sh" not in line, line)

	own = add_worktree(main, base / "reminder" / "wt-reminder-own")
	(own / ".dsh" / "1c").mkdir(parents=True, exist_ok=True)
	desired = "http://127.0.0.1:6999/mcp"
	(own / ".dsh" / "1c" / "contour.local.json").write_text(
		json.dumps({"1c_db": {"url": desired, "desired_url": desired,
		                      "root": str(own.resolve())}}),
		encoding="utf-8")
	result = run_init(own)
	out = result.stdout + result.stderr
	lines = [line for line in result.stdout.splitlines()
	         if "1c-db" in line and "напомин" in line.lower()]
	line = lines[0] if lines else ""
	check("reminder: init со своим фактом exit 0", result.returncode == 0,
	      out[-800:])
	check("reminder: свой факт называет адрес факта",
	      "действительный факт" in line and desired in line
	      and "start_1c_db.sh" not in line, line)


def case_empty_share(base: Path) -> None:
	"""Пустой --share-base (и --share-base=) — отказ rc 2, не молчание."""
	main = make_main(base / "emptyshare")
	seed_main(main, "File=build/ib")
	worktree = add_worktree(main, base / "emptyshare" / "wt-empty")
	result = run_init(worktree, "--share-base", "")
	out = result.stdout + result.stderr
	check("empty-share: пустой аргумент — rc 2", result.returncode == 2,
	      f"rc={result.returncode} {out[-500:]}")
	check("empty-share: назван флаг и пустой путь",
	      "share-base" in out and "непуст" in out, out[-500:])
	check("empty-share: db-share не создан",
	      not (worktree / ".dsh" / "1c" / "db-share").exists())

	second = add_worktree(main, base / "emptyshare" / "wt-empty-eq")
	result = run_init(second, "--share-base=")
	out = result.stdout + result.stderr
	check("empty-share=: пустое значение — rc 2", result.returncode == 2,
	      f"rc={result.returncode} {out[-500:]}")
	check("empty-share=: назван флаг и пустой путь",
	      "share-base" in out and "непуст" in out, out[-500:])


def case_outside_v8project(base: Path) -> None:
	"""Абсолютный File= вне основного дерева — отказ rc 2 с адресом."""
	main = make_main(base / "outside")
	foreign = (base / "outside" / "foreign-ib").resolve()
	foreign.mkdir(parents=True)
	seed_main(main, f"File={foreign}")
	worktree = add_worktree(main, base / "outside" / "wt-outside")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("outside: отказ rc 2", result.returncode == 2, f"rc={result.returncode} {out[-800:]}")
	check("outside: назван файл", "v8project.local.yaml" in out, out[-800:])
	check("outside: назван ключ", "infobases.origin.connection" in out, out[-800:])
	check("outside: назван путь", str(foreign) in out, out[-800:])
	check("outside: маркер не поставлен", marker_of(worktree) is None,
	      repr(marker_of(worktree)))


def case_outside_profile(base: Path) -> None:
	"""Абсолютный base профиля вне основного дерева — отказ rc 2."""
	main = make_main(base / "profile")
	foreign = (base / "profile" / "foreign-ib").resolve()
	foreign.mkdir(parents=True)
	seed_main(main, "File=build/ib", profile_base=str(foreign))
	worktree = add_worktree(main, base / "profile" / "wt-profile")
	result = run_init(worktree)
	out = result.stdout + result.stderr

	check("profile-outside: отказ rc 2", result.returncode == 2,
	      f"rc={result.returncode} {out[-800:]}")
	check("profile-outside: назван файл", "profiles.yaml" in out, out[-800:])
	check("profile-outside: назван ключ", "profiles.main.base" in out, out[-800:])
	check("profile-outside: назван путь", str(foreign) in out, out[-800:])
	check("profile-outside: маркер не поставлен", marker_of(worktree) is None,
	      repr(marker_of(worktree)))


def case_share_base(base: Path) -> None:
	"""--share-base: realpath через симлинк, предупреждение об ignore, отказ."""
	main = make_main(base / "share")
	seed_main(main, "File=build/ib")
	owner_link = (base / "share" / "owner-link").resolve()
	os.symlink(main, owner_link)
	worktree = add_worktree(main, base / "share" / "wt-share")
	result = run_init(worktree, "--share-base", str(owner_link))
	out = result.stdout + result.stderr
	share = worktree / ".dsh" / "1c" / "db-share"

	check("share: init exit 0", result.returncode == 0, out[-800:])
	check("share: db-share создан", share.is_file(), str(share))
	check("share: строка — realpath владельца (симлинк снят)",
	      share.is_file() and share.read_text(encoding="utf-8").splitlines()
	      == [str(main.resolve())],
	      repr(share.read_text(encoding="utf-8") if share.is_file() else None))
	check("share: маркер test поставлен автоматически", marker_of(worktree) == "test",
	      repr(marker_of(worktree)))
	check("share: предупреждение о git-ignore",
	      ".dsh/1c/db-share" in out and "git-ignore" in out, out[-800:])

	ignored = add_worktree(main, base / "share" / "wt-share-ignored")
	with (ignored / ".gitignore").open("a", encoding="utf-8") as handle:
		handle.write(".dsh/1c/db-share\n")
	result = run_init(ignored, "--share-base", str(main))
	out_ignored = result.stdout + result.stderr
	check("share-ignored: init exit 0", result.returncode == 0, out_ignored[-800:])
	check("share-ignored: предупреждения нет", "не покрыт git-ignore" not in out_ignored,
	      out_ignored[-800:])
	check("share-ignored: db-share записан",
	      (ignored / ".dsh" / "1c" / "db-share").is_file())

	not_project = (base / "share" / "not-project").resolve()
	not_project.mkdir(parents=True)
	(not_project / "readme.txt").write_text("не 1С\n", encoding="utf-8")
	refused = add_worktree(main, base / "share" / "wt-share-refused")
	result = run_init(refused, "--share-base", str(not_project))
	out_refused = result.stdout + result.stderr
	check("share-refused: отказ rc 2", result.returncode == 2,
	      f"rc={result.returncode} {out_refused[-800:]}")
	check("share-refused: назван не-проект", "не проект 1С" in out_refused,
	      out_refused[-800:])
	check("share-refused: db-share не создан",
	      not (refused / ".dsh" / "1c" / "db-share").exists())


def case_full_inputs(base: Path) -> None:
	"""Полный перенос: packs, tools, ibases под свою базу; производное — нет."""
	main = make_main(base / "full")
	seed_main(main, f"File={main}/build/ib")
	seed_local_extras(main)
	(main / "build" / "tools" / "extra.txt").write_text("extra\n", encoding="utf-8")
	(main / "build" / "hash-storages").mkdir(parents=True)
	(main / "build" / "hash-storages" / "state.bin").write_text("state\n", encoding="utf-8")
	(main / "build" / ".ibsrv" / "data").mkdir(parents=True)
	(main / "build" / ".ibsrv" / "ibases.json").write_text(
		"server:\n  port: 1414\ndatabase:\n  path: MAIN\n", encoding="utf-8")
	(main / "build" / ".ibsrv" / "data" / "x").write_text("d\n", encoding="utf-8")
	for rel in ("vendor", ".local", ".gitmark", ".scratch", "test-results", "__pycache__"):
		(main / rel).mkdir(parents=True, exist_ok=True)
		(main / rel / "x").write_text("x\n", encoding="utf-8")
	(main / "docs-map.html").write_text("map\n", encoding="utf-8")
	worktree = add_worktree(main, base / "full" / "wt-full")
	# Существующее в ворктри не перезаписывается при дозаполнении.
	(worktree / "tools").mkdir(parents=True)
	(worktree / "tools" / "ibsrv.sh").write_text("own-ibsrv\n", encoding="utf-8")
	own_skill = worktree / ".agents" / "skills" / "existing"
	own_skill.mkdir(parents=True)
	(own_skill / "SKILL.md").write_text("own-skill\n", encoding="utf-8")
	result = run_init(worktree)
	out = result.stdout + result.stderr
	check("full: init exit 0", result.returncode == 0, out[-1200:])
	check("full: .agents/packs перенесены",
	      (worktree / ".agents" / "packs" / "pack-one" / "README.md").is_file())
	check("full: новое в .agents/skills дополнено",
	      (worktree / ".agents" / "skills" / "skill-one" / "SKILL.md").is_file())
	check("full: существующий .agents/skills не перезаписан",
	      (own_skill / "SKILL.md").read_text(encoding="utf-8") == "own-skill\n")
	check("full: локальные tools перенесены",
	      (worktree / "tools" / "mcp" / "srv.py").is_file()
	      and (worktree / "tools" / "AGENTS.md").is_file(),
	      "нет tools/mcp/srv.py или tools/AGENTS.md")
	check("full: существующий tools не перезаписан",
	      (worktree / "tools" / "ibsrv.sh").read_text(encoding="utf-8") == "own-ibsrv\n")
	check("full: build/tools дополнен",
	      (worktree / "build" / "tools" / "extra.txt").is_file())
	check("full: build/hash-storages перенесены",
	      (worktree / "build" / "hash-storages" / "state.bin").is_file())
	ibases = worktree / "build" / ".ibsrv" / "ibases.json"
	ibases_text = ibases.read_text(encoding="utf-8") if ibases.is_file() else ""
	check("full: ibases.json сгенерирован под базу ворктри",
	      ibases.is_file() and f"path: {worktree / 'build' / 'ib'}" in ibases_text
	      and "path: MAIN" not in ibases_text,
	      ibases_text[:300])
	check("full: build/.ibsrv/data не перенесён",
	      not (worktree / "build" / ".ibsrv" / "data").exists())
	for rel in ("vendor", ".local", ".gitmark", ".scratch", "test-results",
	            "__pycache__", "docs-map.html"):
		check(f"full: производное не перенесено: {rel}",
		      not (worktree / rel).exists())

	second = run_init(worktree)
	out2 = second.stdout + second.stderr
	check("full: повторный init exit 0", second.returncode == 0, out2[-1000:])
	check("full: повторный init не вкладывает build/tools",
	      not (worktree / "build" / "tools" / "tools").exists())
	check("full: повторный init не вкладывает build/hash-storages",
	      not (worktree / "build" / "hash-storages" / "hash-storages").exists())
	(worktree / "tools" / "ibsrv.sh").write_text("own-ibsrv-2\n", encoding="utf-8")
	run_init(worktree)
	check("full: повторный init не перезаписывает tools",
	      (worktree / "tools" / "ibsrv.sh").read_text(encoding="utf-8") == "own-ibsrv-2\n")


def case_empty_ib(base: Path) -> None:
	"""--empty-ib: пустая база, hash-storages не переносится, ibases под неё."""
	main = make_main(base / "emptyib")
	seed_main(main, f"File={main}/build/ib")
	(main / "build" / "hash-storages").mkdir(parents=True)
	(main / "build" / "hash-storages" / "state.bin").write_text(
		"state\n", encoding="utf-8")
	worktree = add_worktree(main, base / "emptyib" / "wt-empty")
	result = run_init(worktree, "--empty-ib")
	out = result.stdout + result.stderr
	check("empty-ib: init exit 0", result.returncode == 0, out[-1000:])
	check("empty-ib: база создана пустой",
	      (worktree / "build" / "ib").is_dir()
	      and not (worktree / "build" / "ib" / "1Cv8.1CL").exists())
	check("empty-ib: build/hash-storages не перенесён",
	      not (worktree / "build" / "hash-storages").exists())
	check("empty-ib: маркер test", marker_of(worktree) == "test",
	      repr(marker_of(worktree)))
	ibases = worktree / "build" / ".ibsrv" / "ibases.json"
	check("empty-ib: ibases.json под пустую базу ворктри",
	      ibases.is_file()
	      and f"path: {worktree / 'build' / 'ib'}" in ibases.read_text(encoding="utf-8"),
	      ibases.read_text(encoding="utf-8") if ibases.is_file() else "нет")


def case_missing_list(base: Path) -> None:
	"""Недостающее в конце — точный список и ненулевой rc, маркера нет."""
	main = make_main(base / "missing")
	seed_main(main, "File=build/ib")
	worktree = add_worktree(main, base / "missing" / "wt-missing")
	(worktree / "v8project.yaml").unlink()
	(worktree / ".dsh" / "1c" / "contour.json").unlink()
	result = run_init(worktree)
	out = result.stdout + result.stderr
	check("missing: rc 1 при недостающем", result.returncode == 1,
	      f"rc={result.returncode} {out[-800:]}")
	check("missing: напечатан список с числом",
	      "Не хватает (2):" in out, out[-800:])
	check("missing: список называет v8project.yaml",
	      "  - v8project.yaml" in out, out[-800:])
	check("missing: список называет contour.json",
	      "  - .dsh/1c/contour.json" in out, out[-800:])
	check("missing: маркер не поставлен", marker_of(worktree) is None,
	      repr(marker_of(worktree)))


def case_worktree_new(base: Path) -> None:
	"""Единая команда: git worktree add + полный init в одном вызове."""
	main = make_main(base / "new")
	seed_main(main, f"File={main}/build/ib")
	seed_local_extras(main)
	target = base / "new" / "wt-one"
	result = run_new(main, str(target), "-b", "branch-one")
	out = result.stdout + result.stderr
	check("new: exit 0", result.returncode == 0, out[-1200:])
	check("new: ворктри создан", target.is_dir())
	branch = subprocess.run(
		["git", "-C", str(main), "show-ref", "--verify", "--quiet", "refs/heads/branch-one"])
	check("new: ветка создана", branch.returncode == 0)
	check("new: паки перенесены",
	      (target / ".agents" / "packs" / "pack-one" / "README.md").is_file())
	check("new: локальные tools перенесены",
	      (target / "tools" / "mcp" / "srv.py").is_file())
	check("new: база скопирована",
	      (target / "build" / "ib" / "1Cv8.1CL").is_file())
	check("new: маркер test", marker_of(target) == "test",
	      repr(marker_of(target)))
	ibases = target / "build" / ".ibsrv" / "ibases.json"
	check("new: ibases.json под базу ворктри",
	      ibases.is_file()
	      and f"path: {target / 'build' / 'ib'}" in ibases.read_text(encoding="utf-8"))

	empty = base / "new" / "wt-empty"
	result = run_new(main, str(empty), "-b", "branch-empty", "--empty-ib")
	out = result.stdout + result.stderr
	check("new: --empty-ib проброшен", result.returncode == 0, out[-1000:])
	check("new: --empty-ib дал пустую базу",
	      (empty / "build" / "ib").is_dir()
	      and not (empty / "build" / "ib" / "1Cv8.1CL").exists())

	share = base / "new" / "wt-share"
	result = run_new(main, str(share), "-b", "branch-share",
	                 "--share-base", str(main))
	out = result.stdout + result.stderr
	db_share = share / ".dsh" / "1c" / "db-share"
	check("new: --share-base проброшен", result.returncode == 0, out[-1000:])
	check("new: db-share записан realpath владельца",
	      db_share.is_file()
	      and db_share.read_text(encoding="utf-8").splitlines() == [str(main.resolve())])

	sub = main / "sub"
	sub.mkdir()
	from_sub = base / "new" / "wt-sub"
	result = run_new(sub, str(from_sub), "-b", "branch-sub")
	check("new: из подкаталога основного дерева",
	      result.returncode == 0 and from_sub.is_dir(),
	      (result.stdout + result.stderr)[-800:])

	bad = base / "new" / "wt-nobranch"
	result = run_new(main, str(bad))
	out = result.stdout + result.stderr
	check("new: без -b отказ rc 2", result.returncode == 2,
	      f"rc={result.returncode} {out[-400:]}")
	check("new: без -b ворктри не создан", not bad.exists())

	result = run_new(main, str(target), "-b", "branch-dup")
	out = result.stdout + result.stderr
	check("new: существующий путь — отказ rc 2",
	      result.returncode == 2 and "уже существует" in out, out[-400:])

	result = run_new(main, str(base / "new" / "wt-branchdup"), "-b", "branch-one")
	out = result.stdout + result.stderr
	check("new: существующая ветка — отказ rc 2",
	      result.returncode == 2 and "ветка уже существует" in out, out[-400:])


def main() -> int:
	with tempfile.TemporaryDirectory(prefix="init-worktree-") as tmp:
		base = Path(tmp).resolve()
		case_file_base(base)
		case_secondary_base(base)
		case_srvr(base)
		case_external_file(base)
		case_quoted_comment(base)
		case_blank_comment_context(base)
		case_lowercase_file(base)
		case_existing_marker(base)
		case_init_reminder(base)
		case_empty_share(base)
		case_outside_v8project(base)
		case_outside_profile(base)
		case_share_base(base)
		case_full_inputs(base)
		case_empty_ib(base)
		case_missing_list(base)
		case_worktree_new(base)
		case_testpilot_env(base)
	return summary()


if __name__ == "__main__":
	sys.exit(main())
