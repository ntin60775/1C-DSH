#!/usr/bin/env python3
"""Тесты шаблона e2e-набора: адрес 1c-db правилом дерева.

spec: docs/plans/worktree-db-url.md, Г6 — `test_contour_basics.py` разрешает
адрес через общее правило `$DSH_1C_ROOT/scripts/contour_paths.py`
(`resolve_db`), а не прямым чтением `contour.json`; ворктри без
действительного факта и без годного `db-share` — ошибка pytest с корнем и
исполнимой командой подъёма (стенд сам не поднимается); свой факт и годный
`db-share` дают соответствующий адрес; основное дерево — желаемый; без
`DSH_1C_ROOT` — явная ошибка без перехода на сырой вход; автоподъём при
спящем прокси для разрешённого адреса сохранён; хардкода порта нет.
tickets/worktree-db-url/04-e2e-baseline-template.md, К4.1.

Матрица гоняет настоящий шаблон из `skills/1c-project-layout/templates/e2e`
на временных деревьях: копия шаблона кладётся в `tests/e2e` дерева, пакет
контура — во временный `$DSH_1C_ROOT` с настоящим `contour_paths.py` и
заглушкой стартера, которая только пишет факт вызова. Отказы проверяются
реальным запуском pytest; разрешённые адреса и автоподъём — импортом
скопированного шаблона.
Запуск: python3 tests/test_e2e_baseline.py
"""
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = (REPO / "skills" / "1c-project-layout" / "templates" / "e2e"
            / "test_contour_basics.py")
CONTOUR_PATHS = REPO / "scripts" / "contour_paths.py"

DRIVER = """\
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("e2e_template_under_test", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
try:
    if sys.argv[2] == "origin":
        result = {"ok": True, "origin": module._origin()}
    elif sys.argv[2] == "autoraise":
        module._anon_on = lambda api: True
        result = {"ok": True, "origin": module._channel_origin()}
    else:
        raise SystemExit("неизвестный режим: " + sys.argv[2])
except BaseException as error:
    result = {"ok": False, "type": type(error).__name__, "error": str(error)}
print(json.dumps(result, ensure_ascii=False))
"""


def clean_env(**extra):
    env = {key: value for key, value in os.environ.items()
           if key not in ("DSH_1C_ROOT", "DSH_1C_STATE_DIR", "ONEC_DB_URL",
                          "PYTEST_ADDOPTS")
           and not key.startswith("E2E_")}
    env.update(extra)
    return env


def make_package(base: Path) -> tuple[Path, Path]:
    """Временный пакет контура: настоящий contour_paths.py и заглушка стартера."""
    pkg = base / "pkg"
    scripts = pkg / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy(CONTOUR_PATHS, scripts / "contour_paths.py")
    starter = scripts / "start_1c_db.sh"
    starter.write_text(
        '#!/bin/sh\n'
        'printf "%s\\n" "$*" >> "${E2E_STARTER_LOG:-/dev/null}"\n'
        'exit 0\n', encoding="utf-8")
    log = base / "starter.log"
    return pkg, log


def make_tree(base: Path, name: str, *, worktree: bool = False,
              desired: str = "http://127.0.0.1:6100/mcp",
              fact: str | None = None, fact_root: Path | None = None,
              desired_in_local: str | None = None,
              share: str | None = None) -> Path:
    tree = base / name
    (tree / ".dsh" / "1c").mkdir(parents=True)
    (tree / "v8project.yaml").write_text("infobases:\n  origin:\n",
                                         encoding="utf-8")
    (tree / ".dsh" / "1c" / "contour.json").write_text(
        json.dumps({"1c_db": {"url": desired}}), encoding="utf-8")
    if fact is not None:
        local = {"1c_db": {
            "url": fact,
            "desired_url": desired_in_local or desired,
            "root": str((fact_root or tree).resolve()),
        }}
        (tree / ".dsh" / "1c" / "contour.local.json").write_text(
            json.dumps(local), encoding="utf-8")
    if share is not None:
        (tree / ".dsh" / "1c" / "db-share").write_text(share, encoding="utf-8")
    if worktree:
        (tree / ".git").write_text("gitdir: /nonexistent\n", encoding="utf-8")
    (tree / "tests" / "e2e").mkdir(parents=True)
    shutil.copy(TEMPLATE, tree / "tests" / "e2e" / "test_contour_basics.py")
    return tree


def run_driver(driver: Path, tree: Path, pkg: Path, log: Path, state: Path,
               mode: str, dsh_1c_root: str | None = "pkg") -> dict:
    env = clean_env(DSH_1C_STATE_DIR=str(state),
                    E2E_STARTER_LOG=str(log))
    if dsh_1c_root is not None:
        env["DSH_1C_ROOT"] = str(pkg) if dsh_1c_root == "pkg" else dsh_1c_root
    template_copy = tree / "tests" / "e2e" / "test_contour_basics.py"
    r = subprocess.run(
        [sys.executable, str(driver), str(template_copy), mode],
        capture_output=True, text=True, cwd=str(tree), env=env, timeout=60)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {"ok": False, "type": "driver", "error": r.stdout + r.stderr}


def run_pytest(tree: Path, pkg: Path, log: Path, state: Path,
               dsh_1c_root: str | None = "pkg"):
    env = clean_env(DSH_1C_STATE_DIR=str(state),
                    E2E_STARTER_LOG=str(log))
    if dsh_1c_root is not None:
        env["DSH_1C_ROOT"] = str(pkg)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "tests/e2e/test_contour_basics.py", "-k", "test_health"],
        capture_output=True, text=True, cwd=str(tree), env=env, timeout=120)


def origin_of(url: str) -> str:
    from urllib.parse import urlsplit
    split = urlsplit(url)
    return f"{split.scheme}://{split.netloc}"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def refusal_ok(r, tree: Path) -> tuple[bool, str]:
    root_real = str(tree.resolve())
    command = ('bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" '
               + shlex.quote(root_real))
    output = r.stdout + r.stderr
    ok = (r.returncode != 0 and root_real in output and command in output
          and "адрес 1c-db не разрешён" in output)
    return ok, output[-600:]


def main() -> int:
    # ── охраняющая проверка шаблона: одно правило, без сырого входа ──
    text = TEMPLATE.read_text(encoding="utf-8")
    _lib.check("шаблон: адрес разрешает contour_paths.resolve_db",
               "contour_paths.py" in text and "resolve_db" in text,
               text[:300])
    _lib.check("шаблон: вход контура напрямую не читается",
               "contour.json" not in text
               and "contour.local.json" not in text, text[:300])
    _lib.check("шаблон: правило подъёма — $DSH_1C_ROOT/scripts/start_1c_db.sh",
               'bash "$DSH_1C_ROOT/scripts/start_1c_db.sh"' in text)
    _lib.check("шаблон: без DSH_1C_ROOT — явная ошибка",
               "DSH_1C_ROOT не задан" in text, text[:300])
    port_literal = re.search(
        r"(?:localhost|(?:\d{1,3}\.){3}\d{1,3}):\d+", text)
    _lib.check("шаблон: хардкода порта нет",
               port_literal is None and "6003" not in text,
               port_literal.group(0) if port_literal else "")

    tmp = Path(tempfile.mkdtemp(prefix="e2e-baseline-"))
    try:
        pkg, starter_log = make_package(tmp)
        state = tmp / "state"
        state.mkdir()
        driver = tmp / "driver.py"
        driver.write_text(DRIVER, encoding="utf-8")

        # ── матрица разрешения: ворктри без факта и без db-share — отказ ──
        bare = make_tree(tmp, "wt-bare", worktree=True)
        r = run_pytest(bare, pkg, starter_log, state)
        ok, output = refusal_ok(r, bare)
        _lib.check("ворктри без факта и db-share: ошибка pytest с корнем и "
                   "командой подъёма", ok, output)
        _lib.check("ворктри без факта и db-share: стенд не поднимается",
                   not starter_log.exists() or not starter_log.read_text(
                       encoding="utf-8").strip(),
                   starter_log.read_text(encoding="utf-8")
                   if starter_log.exists() else "")

        # ── ворктри с действительным фактом — свой адрес ──
        wt_fact = make_tree(
            tmp, "wt-fact", worktree=True,
            desired="http://127.0.0.1:6100/mcp",
            fact="http://127.0.0.1:6101/mcp")
        got = run_driver(driver, wt_fact, pkg, starter_log, state, "origin")
        _lib.check("ворктри с действительным фактом — свой адрес",
                   got.get("ok") is True
                   and got.get("origin") == origin_of("http://127.0.0.1:6101/mcp"),
                   str(got))

        # ── свой факт сильнее db-share ──
        owner_main = make_tree(
            tmp, "owner-main", desired="http://127.0.0.1:6200/mcp")
        wt_fact_share = make_tree(
            tmp, "wt-fact-share", worktree=True,
            desired="http://127.0.0.1:6100/mcp",
            fact="http://127.0.0.1:6101/mcp",
            share=f"{owner_main.resolve()}\n")
        got = run_driver(driver, wt_fact_share, pkg, starter_log, state,
                         "origin")
        _lib.check("ворктри: свой факт сильнее db-share",
                   got.get("ok") is True
                   and got.get("origin") == origin_of("http://127.0.0.1:6101/mcp"),
                   str(got))

        # ── годный db-share — адрес владельца ──
        wt_share = make_tree(
            tmp, "wt-share", worktree=True,
            desired="http://127.0.0.1:6100/mcp",
            share=f"{owner_main.resolve()}\n")
        got = run_driver(driver, wt_share, pkg, starter_log, state, "origin")
        _lib.check("ворктри с годным db-share — адрес владельца",
                   got.get("ok") is True
                   and got.get("origin") == origin_of("http://127.0.0.1:6200/mcp"),
                   str(got))

        owner_fact = make_tree(
            tmp, "owner-fact", worktree=True,
            desired="http://127.0.0.1:6300/mcp",
            fact="http://127.0.0.1:6301/mcp")
        wt_share_fact = make_tree(
            tmp, "wt-share-fact", worktree=True,
            desired="http://127.0.0.1:6100/mcp",
            share=f"{owner_fact.resolve()}\n")
        got = run_driver(driver, wt_share_fact, pkg, starter_log, state,
                         "origin")
        _lib.check("ворктри с db-share на владельца с фактом — его факт",
                   got.get("ok") is True
                   and got.get("origin") == origin_of("http://127.0.0.1:6301/mcp"),
                   str(got))

        # ── основное дерево без факта — желаемый адрес ──
        main_tree = make_tree(
            tmp, "main-desired", desired="http://127.0.0.1:6400/mcp")
        got = run_driver(driver, main_tree, pkg, starter_log, state, "origin")
        _lib.check("основное дерево — желаемый адрес",
                   got.get("ok") is True
                   and got.get("origin") == origin_of("http://127.0.0.1:6400/mcp"),
                   str(got))

        # ── отсутствие DSH_1C_ROOT — явная ошибка, без сырого входа ──
        no_root = make_tree(
            tmp, "no-root", desired="http://127.0.0.1:6500/mcp")
        r = run_pytest(no_root, pkg, starter_log, state, dsh_1c_root=None)
        output = r.stdout + r.stderr
        _lib.check("без DSH_1C_ROOT — явная ошибка без сырого contour.json",
                   r.returncode != 0 and "DSH_1C_ROOT" in output
                   and "не задан" in output, output[-600:])
        _lib.check("без DSH_1C_ROOT — стенд не поднимается",
                   not starter_log.exists() or not starter_log.read_text(
                       encoding="utf-8").strip(),
                   starter_log.read_text(encoding="utf-8")
                   if starter_log.exists() else "")

        # ── автоподъём при спящем прокси для разрешённого адреса ──
        sleeping_port = free_port()
        sleeping = make_tree(
            tmp, "sleeping",
            desired=f"http://127.0.0.1:{sleeping_port}/mcp")
        got = run_driver(driver, sleeping, pkg, starter_log, state,
                         "autoraise")
        starter_text = starter_log.read_text(encoding="utf-8") \
            if starter_log.exists() else ""
        _lib.check("спящий прокси разрешённого адреса — автоподъём сохранён",
                   got.get("ok") is True
                   and got.get("origin")
                   == origin_of(f"http://127.0.0.1:{sleeping_port}/mcp")
                   and str(sleeping.resolve()) in starter_text
                   and "--stop" in starter_text,
                   f"{got}; starter={starter_text!r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(_lib.summary())


if __name__ == "__main__":
    main()
