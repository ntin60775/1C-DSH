#!/usr/bin/env python3
"""Резолвер интерпретатора testpilot (Г1 спеки worktree-test-python).

spec: docs/plans/worktree-test-python.md#Г1 — ключ 1c.testpilot.python в
contour.json (JSON-форма "1c": {"testpilot": {"python": "..."}}),
TESTPILOT_PYTHON, стандартные venv/pipx. Выбор и проверка разделены: явно
заданный несуществующий или неисполняемый путь даёт отказ с источником и
путём и не подменяется; битый/нечитаемый contour.json — отказ с именем
файла, кандидат — по оставшимся источникам; исчерпание — подсказка
scripts/install_testpilot.sh и кандидат стандартного venv.
invariant: docs/plans/worktree-test-python.md#Модель выбора — раскладка
.dsh/1c важнее .dsh, существующий нечитаемый вход не уступает следующей
раскладке; поиска по PATH нет; пустое значение ключа или переменной —
«не задано»; неисполняемый стандартный путь не даёт ok=1 и ведёт к
следующему источнику.

Ожидания — из спеки docs/plans/worktree-test-python.md, Г1 и «Модель
выбора», не из кода резолвера. Запуск: python3 tests/test_testpilot_python.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import contour_paths as cp  # noqa: E402
from _lib import check, summary  # noqa: E402

KEY = "1c.testpilot.python"
ENV = "TESTPILOT_PYTHON"
MISSING = object()


def fake_python(path: Path) -> Path:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
	path.chmod(path.stat().st_mode | 0o755)
	return path


def make_tree(base: Path, name: str, *, key=MISSING, layout=".dsh/1c",
              contour_bytes=None) -> Path:
	root = base / "trees" / name
	root.mkdir(parents=True)
	if contour_bytes is not None:
		path = root / layout / "contour.json"
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_bytes(contour_bytes)
	elif key is not MISSING:
		path = root / layout / "contour.json"
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(json.dumps({"1c": {"testpilot": {"python": key}}}),
		                encoding="utf-8")
	return root


def make_home(base: Path, name: str, *, venv=False, pipx=False) -> Path:
	home = base / "homes" / name
	home.mkdir(parents=True)
	if venv:
		fake_python(home / ".local" / "venvs" / "1c-testpilot" / "bin" / "python")
	if pipx:
		fake_python(home / ".local" / "pipx" / "venvs" / "1c-testpilot" / "bin" / "python")
	return home


def venv_of(home: Path) -> str:
	return os.path.normpath(str(home / ".local" / "venvs" / "1c-testpilot" / "bin" / "python"))


def pipx_of(home: Path) -> str:
	return os.path.normpath(str(home / ".local" / "pipx" / "venvs" / "1c-testpilot" / "bin" / "python"))


def main() -> int:
	resolve = getattr(cp, "resolve_testpilot_python", None)
	check("резолвер интерпретатора testpilot есть в contour_paths",
	      callable(resolve), "resolve_testpilot_python отсутствует")
	if not callable(resolve):
		return summary()

	def run(root, *, env=None, home):
		return resolve(root, env=env or {}, home=home)

	with tempfile.TemporaryDirectory(prefix="testpilot-python-") as tmp:
		base = Path(tmp)
		pythons = base / "pythons"
		key_py = fake_python(pythons / "key-python")
		env_py = fake_python(pythons / "env-python")
		other_py = fake_python(pythons / "other-python")
		home_empty = make_home(base, "empty")

		# ── JSON-форма ключа, приоритет ключ > env, env без ключа ──
		root = make_tree(base, "key-form", key=str(key_py))
		got = run(root, env={ENV: str(env_py)}, home=home_empty)
		check("ключ 1c.testpilot.python (JSON-форма) выбран и важнее env",
		      got["ok"] and got["python"] == str(key_py)
		      and got["source"] == f".dsh/1c/contour.json: {KEY}"
		      and got["reason"] is None, str(got))

		root = make_tree(base, "env-no-contour")
		got = run(root, env={ENV: str(env_py)}, home=home_empty)
		check("env без contour.json выбирается, источник TESTPILOT_PYTHON",
		      got["ok"] and got["python"] == str(env_py)
		      and got["source"] == ENV, str(got))

		root = make_tree(base, "empty-key-env", key="")
		got = run(root, env={ENV: str(env_py)}, home=home_empty)
		check("пустой ключ уступает TESTPILOT_PYTHON",
		      got["ok"] and got["python"] == str(env_py)
		      and got["source"] == ENV, str(got))

		root = make_tree(base, "empty-values", key="")
		got = run(root, env={ENV: ""}, home=home_empty)
		check("пустой ключ и пустая переменная — «не задано»",
		      not got["ok"] and got["source"] == "не задано"
		      and got["python"] == venv_of(home_empty)
		      and "scripts/install_testpilot.sh" in (got["reason"] or ""),
		      str(got))

		root = make_tree(base, "exhausted")
		got = run(root, home=home_empty)
		check("исчерпание источников: подсказка install_testpilot и стандартный venv",
		      not got["ok"] and got["python"] == venv_of(home_empty)
		      and got["source"] == "не задано"
		      and "scripts/install_testpilot.sh" in (got["reason"] or ""),
		      str(got))

		# ── стандартные пути: venv затем pipx по существованию ──
		home_both = make_home(base, "both", venv=True, pipx=True)
		root = make_tree(base, "std-both")
		got = run(root, env={ENV: ""}, home=home_both)
		check("стандартный venv раньше pipx; пустой env не мешает",
		      got["ok"] and got["python"] == venv_of(home_both)
		      and got["source"] == "venv", str(got))

		home_pipx = make_home(base, "pipx-only", pipx=True)
		root = make_tree(base, "std-pipx")
		got = run(root, home=home_pipx)
		check("pipx подхватывается, когда стандартного venv нет",
		      got["ok"] and got["python"] == pipx_of(home_pipx)
		      and got["source"] == "pipx", str(got))

		home_venv = make_home(base, "venv-only", venv=True)
		root = make_tree(base, "std-venv")
		got = run(root, home=home_venv)
		check("стандартный venv выбран без ключа и env",
		      got["ok"] and got["python"] == venv_of(home_venv)
		      and got["source"] == "venv", str(got))

		home_noexec = make_home(base, "noexec-venv", pipx=True)
		noexec_venv = home_noexec / ".local" / "venvs" / "1c-testpilot" / "bin" / "python"
		noexec_venv.parent.mkdir(parents=True)
		noexec_venv.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
		noexec_venv.chmod(0o644)
		root = make_tree(base, "std-noexec-venv")
		got = run(root, home=home_noexec)
		check("неисполняемый стандартный venv не даёт ok=1 — выбран pipx",
		      got["ok"] and got["python"] == pipx_of(home_noexec)
		      and got["source"] == "pipx", str(got))

		home_noexec_only = make_home(base, "noexec-only")
		noexec_only = home_noexec_only / ".local" / "venvs" / "1c-testpilot" / "bin" / "python"
		noexec_only.parent.mkdir(parents=True)
		noexec_only.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
		noexec_only.chmod(0o644)
		root = make_tree(base, "std-noexec-only")
		got = run(root, home=home_noexec_only)
		check("неисполняемый единственный стандартный venv — отказ, кандидат venv",
		      not got["ok"] and got["python"] == venv_of(home_noexec_only)
		      and got["source"] == "не задано"
		      and "scripts/install_testpilot.sh" in (got["reason"] or ""),
		      str(got))

		# ── относительный путь от корня дерева и ~ ──
		root = make_tree(base, "relative", key="tools/rel-python")
		rel_py = fake_python(root / "tools" / "rel-python")
		got = run(root, home=home_empty)
		check("относительный путь ключа считается от корня дерева",
		      got["ok"] and got["python"] == os.path.normpath(str(rel_py)),
		      str(got))

		home_tilde = make_home(base, "tilde")
		tilde_py = fake_python(home_tilde / "fake" / "py")
		root = make_tree(base, "tilde-key", key="~/fake/py")
		got = run(root, home=home_tilde)
		check("~ в ключе раскрывается в домашний каталог",
		      got["ok"] and got["python"] == os.path.normpath(str(tilde_py))
		      and got["source"].endswith(KEY), str(got))

		root = make_tree(base, "tilde-env")
		got = run(root, env={ENV: "~/fake/py"}, home=home_tilde)
		check("~/ в TESTPILOT_PYTHON раскрывается",
		      got["ok"] and got["python"] == os.path.normpath(str(tilde_py))
		      and got["source"] == ENV, str(got))

		root = make_tree(base, "tilde-user", key="~__no_such_user__/python")
		got = run(root, home=home_empty)
		check("~user не раскрывается — литерал от корня дерева",
		      not got["ok"]
		      and got["python"] == os.path.normpath(
		          str(root / "~__no_such_user__" / "python")),
		      str(got))

		# ── поиска по PATH нет ──
		path_bin = base / "path-bin"
		fake_python(path_bin / "python3")
		fake_python(path_bin / "python")
		root = make_tree(base, "no-path")
		got = run(root, env={"PATH": str(path_bin)}, home=home_empty)
		check("по PATH интерпретатор не ищется",
		      not got["ok"] and got["python"] == venv_of(home_empty)
		      and got["source"] == "не задано"
		      and str(path_bin) not in (got["reason"] or ""), str(got))

		# ── раскладки: .dsh/1c важнее .dsh, нечитаемый вход не уступает ──
		flat_py = fake_python(pythons / "flat-python")
		home_flat = make_home(base, "flat")
		root = make_tree(base, "flat-layout", key=str(flat_py), layout=".dsh")
		got = run(root, home=home_flat)
		check("раскладка .dsh читается, когда .dsh/1c нет",
		      got["ok"] and got["python"] == str(flat_py)
		      and got["source"] == f".dsh/contour.json: {KEY}", str(got))

		canon_py = fake_python(pythons / "canon-python")
		root = make_tree(base, "both-layouts", key=str(canon_py), layout=".dsh/1c")
		flat = root / ".dsh" / "contour.json"
		flat.write_text(json.dumps({"1c": {"testpilot": {"python": str(flat_py)}}}),
		                encoding="utf-8")
		got = run(root, home=home_flat)
		check(".dsh/1c важнее .dsh при обеих раскладках",
		      got["ok"] and got["python"] == str(canon_py)
		      and got["source"] == f".dsh/1c/contour.json: {KEY}", str(got))

		unreadable_root = make_tree(base, "unreadable-layout",
		                            key=str(flat_py), layout=".dsh")
		canon = unreadable_root / ".dsh" / "1c" / "contour.json"
		canon.parent.mkdir(parents=True, exist_ok=True)
		canon.write_text(
			json.dumps({"1c": {"testpilot": {"python": str(other_py)}}}),
			encoding="utf-8")
		canon.chmod(0o000)
		try:
			got = run(unreadable_root, home=home_flat)
		finally:
			canon.chmod(0o644)
		check("существующий нечитаемый .dsh/1c/contour.json не уступает .dsh",
		      not got["ok"]
		      and ".dsh/1c/contour.json" in (got["reason"] or "")
		      and got["python"] == venv_of(home_flat)
		      and got["python"] != str(flat_py), str(got))

		# ── явно заданный негодный путь не подменяется ──
		home_live = make_home(base, "live-venv", venv=True)
		missing = base / "missing" / "python"
		missing_norm = os.path.normpath(str(missing))
		root = make_tree(base, "key-missing", key=str(missing))
		got = run(root, env={ENV: str(env_py)}, home=home_live)
		check("несуществующий путь ключа — отказ с источником и путём, без env/venv",
		      not got["ok"] and got["python"] == missing_norm
		      and got["source"] == f".dsh/1c/contour.json: {KEY}"
		      and missing_norm in (got["reason"] or ""), str(got))

		root = make_tree(base, "env-missing")
		got = run(root, env={ENV: str(missing)}, home=home_live)
		check("несуществующий TESTPILOT_PYTHON — отказ с путём, без подмены venv",
		      not got["ok"] and got["python"] == missing_norm
		      and got["source"] == ENV
		      and missing_norm in (got["reason"] or ""), str(got))

		noexec = base / "noexec" / "python"
		noexec.parent.mkdir(parents=True)
		noexec.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
		noexec.chmod(0o644)
		noexec_norm = os.path.normpath(str(noexec))
		root = make_tree(base, "key-noexec", key=str(noexec))
		got = run(root, env={ENV: str(env_py)}, home=home_live)
		check("неисполняемый путь ключа — отказ с источником и путём",
		      not got["ok"] and got["python"] == noexec_norm
		      and got["source"] == f".dsh/1c/contour.json: {KEY}"
		      and "не исполняется" in (got["reason"] or ""), str(got))

		root = make_tree(base, "env-noexec")
		got = run(root, env={ENV: str(noexec)}, home=home_live)
		check("неисполняемый TESTPILOT_PYTHON — отказ с источником",
		      not got["ok"] and got["python"] == noexec_norm
		      and got["source"] == ENV
		      and "не исполняется" in (got["reason"] or ""), str(got))

		# ── битый contour.json: отказ с именем файла, кандидат по остатку ──
		root = make_tree(base, "broken-contour", contour_bytes=b"{not json\n")
		got = run(root, env={ENV: str(env_py)}, home=home_live)
		check("битый contour.json — отказ с именем файла, кандидат из env",
		      not got["ok"]
		      and ".dsh/1c/contour.json" in (got["reason"] or "")
		      and got["python"] == str(env_py)
		      and got["source"] == ENV, str(got))

		root = make_tree(base, "broken-contour-venv", contour_bytes=b"{not json\n")
		got = run(root, home=home_live)
		check("битый contour.json без env — кандидат из стандартного venv",
		      not got["ok"]
		      and ".dsh/1c/contour.json" in (got["reason"] or "")
		      and got["python"] == venv_of(home_live)
		      and got["source"] == "venv", str(got))

		root = make_tree(base, "broken-contour-no-source",
		                 contour_bytes=b"{not json\n")
		got = run(root, home=home_empty)
		check("битый contour.json без остальных источников — кандидат venv и подсказка",
		      not got["ok"]
		      and ".dsh/1c/contour.json" in (got["reason"] or "")
		      and got["python"] == venv_of(home_empty)
		      and got["source"] == "не задано"
		      and "scripts/install_testpilot.sh" in (got["reason"] or ""),
		      str(got))

		root = make_tree(base, "non-utf8-contour", contour_bytes=b"{\xff\xfe")
		got = run(root, home=home_empty)
		check("не-UTF8 contour.json — отказ с именем файла",
		      not got["ok"]
		      and ".dsh/1c/contour.json" in (got["reason"] or ""), str(got))

		root = make_tree(base, "non-string-key", key=123)
		got = run(root, env={ENV: str(env_py)}, home=home_live)
		check("нестроковый ключ — отказ с файлом и ключом, кандидат из env",
		      not got["ok"]
		      and ".dsh/1c/contour.json" in (got["reason"] or "")
		      and "1c.testpilot.python" in (got["reason"] or "")
		      and got["python"] == str(env_py)
		      and got["source"] == ENV, str(got))

	return summary()


if __name__ == "__main__":
	sys.exit(main())
