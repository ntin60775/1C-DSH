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
заглушкой стартера, которая только пишет факт вызова. Отказы, канал REST и
автоподъём проверяются реальным запуском pytest; разрешённые адреса —
импортом скопированного шаблона.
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
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
    if hasattr(module, "_address"):
        address = module._address()
        result = {"ok": True, "origin": address["origin"],
                  "channel": address["channel"],
                  "raise_root": str(address["root"])}
    else:
        result = {"ok": True, "origin": module._origin()}
except BaseException as error:
    result = {"ok": False, "type": type(error).__name__, "error": str(error)}
print(json.dumps(result, ensure_ascii=False))
"""

PARSER_DRIVER = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("e2e_template_parser", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
out = {}
toon = '[2]{"ПолноеИмя","Синоним"}:\n  Справочник.Тест,"с \\"кавычкой\\" и, запятой"\n  Справочник.А,"с \\\\слэшем"'
out["rows"] = [row["Синоним"] for row in module._parse_toon(toon)["list"]]
try:
    module._parse_toon('[1]{"А","Б"}:\n  одно')
    out["bad_row"] = "no-error"
except Exception as error:
    out["bad_row"] = str(error)
try:
    module._parse_toon('[2]{"А"}:\n  x')
    out["bad_count"] = "no-error"
except Exception as error:
    out["bad_count"] = str(error)
out["json_rows"] = module._list_rows(json.dumps([{"ПолноеИмя": "Справочник.X"}]))
print(json.dumps(out, ensure_ascii=False))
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
              share: str | None = None, channel: str | None = None) -> Path:
    tree = base / name
    (tree / ".dsh" / "1c").mkdir(parents=True)
    (tree / "v8project.yaml").write_text("infobases:\n  origin:\n",
                                         encoding="utf-8")
    layer = {"url": desired}
    if channel:
        layer["channel"] = channel
    (tree / ".dsh" / "1c" / "contour.json").write_text(
        json.dumps({"1c_db": layer}), encoding="utf-8")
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
               dsh_1c_root: str | None = "pkg") -> dict:
    env = clean_env(DSH_1C_STATE_DIR=str(state),
                    E2E_STARTER_LOG=str(log))
    if dsh_1c_root is not None:
        env["DSH_1C_ROOT"] = str(pkg) if dsh_1c_root == "pkg" else dsh_1c_root
    template_copy = tree / "tests" / "e2e" / "test_contour_basics.py"
    r = subprocess.run(
        [sys.executable, str(driver), str(template_copy)],
        capture_output=True, text=True, cwd=str(tree), env=env, timeout=60)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {"ok": False, "type": "driver", "error": r.stdout + r.stderr}


def run_pytest(tree: Path, pkg: Path, log: Path, state: Path,
               dsh_1c_root: str | None = "pkg", all_tests: bool = False):
    env = clean_env(DSH_1C_STATE_DIR=str(state),
                    E2E_STARTER_LOG=str(log))
    if dsh_1c_root is not None:
        env["DSH_1C_ROOT"] = str(pkg)
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "tests/e2e/test_contour_basics.py"]
    if not all_tests:
        args += ["-k", "test_health"]
    return subprocess.run(
        args,
        capture_output=True, text=True, cwd=str(tree), env=env, timeout=120)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def read_log(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def clear_log(path: Path) -> None:
    if path.exists():
        path.unlink()


def run_with_proxy(tmp: Path, pkg: Path, starter_log: Path, state: Path,
                   mode: str, name: str, *, all_tests: bool = True):
    proxy = RecordingProxy(mode)
    server_thread = threading.Thread(target=proxy.serve_forever, daemon=True)
    server_thread.start()
    try:
        port = proxy.server_address[1]
        url = f"http://127.0.0.1:{port}/mcp"
        tree = make_tree(tmp, name, worktree=True, desired=url, fact=url)
        r = run_pytest(tree, pkg, starter_log, state, all_tests=all_tests)
        return r, list(proxy.requests)
    finally:
        proxy.shutdown()
        proxy.server_close()
        server_thread.join(timeout=5)


class RecordingProxy(ThreadingHTTPServer):
    def __init__(self, mode: str = "toon"):
        super().__init__(("127.0.0.1", 0), RecordingHandler)
        self.requests = []
        self.mode = mode


# spec: docs/plans/worktree-db-url.md, Г6 — шаблон разрешает адрес правилом
# дерева; решение оператора 21.12 — шаблон не хардкодит объект метаданных.
# target: базовый шаблон 94da95e падает без Справочник.Контрагенты
# (04-evidence/catalog-discovery-red-on-base.log); этот прокси такого
# объекта не отдаёт — зелёный прогон доказывает исправление.
# invariant: объект и строковый реквизит выбираются по метаданным; ответ
# API принимает TOON и JSON; битые данные и пагинация — явная ошибка.
METADATA_OBJECT = "Справочник.ТестовыйОбъект"
METADATA_LIST = (
    '[1]{"ПолноеИмя","Синоним"}:\n'
    "  Справочник.ТестовыйОбъект,Тестовый объект"
)
METADATA_DETAIL = (
    '"ТипОбъектаМетаданных": Справочник\n'
    '"Имя": ТестовыйОбъект\n'
    '"ПолноеИмя": Справочник.ТестовыйОбъект\n'
    '"Реквизиты"[3]{"Имя","Синоним","Тип","Стандартный"}:\n'
    '  ИмяПредопределенныхДанных,"","Строка(256, Переменная)",true\n'
    '  Наименование,"","Строка(25, Переменная)",true\n'
    '  НаименованиеПоля,"","Строка(100, Переменная)",false\n'
    '"ТабличныеЧасти"[0]:'
)
METADATA_DETAIL_JSON = json.dumps({
    "ТипОбъектаМетаданных": "Справочник",
    "Имя": "ТестовыйОбъект",
    "ПолноеИмя": METADATA_OBJECT,
    "Реквизиты": [
        {"Имя": "ИмяПредопределенныхДанных", "Синоним": "",
         "Тип": "Строка(256, Переменная)", "Стандартный": True},
        {"Имя": "Наименование", "Синоним": "",
         "Тип": "Строка(25, Переменная)", "Стандартный": True},
        {"Имя": "НаименованиеПоля", "Синоним": "",
         "Тип": "Строка(100, Переменная)", "Стандартный": False},
    ],
    "ТабличныеЧасти": [],
}, ensure_ascii=False)
METADATA_LIST_JSON = json.dumps(
    [{"ПолноеИмя": METADATA_OBJECT, "Синоним": "Тестовый объект"}],
    ensure_ascii=False)
METADATA_DETAIL_NO_STRING = (
    '"ТипОбъектаМетаданных": Справочник\n'
    '"Имя": ТестовыйОбъект\n'
    '"ПолноеИмя": Справочник.ТестовыйОбъект\n'
    '"Реквизиты"[1]{"Имя","Синоним","Тип","Стандартный"}:\n'
    '  Количество,"","Число(10, 0)",false\n'
    '"ТабличныеЧасти"[0]:'
)


class RecordingHandler(BaseHTTPRequestHandler):
    server: RecordingProxy

    def log_message(self, *args):
        pass

    def _respond(self, payload, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _metadata(self, params: dict) -> dict:
        mode = self.server.mode
        filter_name = params.get("filter")
        if mode == "bad-pagination" and params.get("meta_type"):
            return {"success": True, "has_more": True, "next_offset": 0,
                    "data": METADATA_LIST}
        if filter_name is not None:
            if filter_name == METADATA_OBJECT:
                if mode == "json":
                    return {"success": True, "data": METADATA_DETAIL_JSON}
                if mode == "no-string":
                    return {"success": True, "data": METADATA_DETAIL_NO_STRING}
                return {"success": True, "data": METADATA_DETAIL}
            return {"success": False, "error": f"Объект не найден: {filter_name}"}
        if params.get("meta_type"):
            if mode == "json":
                return {"success": True, "has_more": False, "next_offset": 1,
                        "data": METADATA_LIST_JSON}
            return {"success": True, "has_more": False, "next_offset": 1,
                    "data": METADATA_LIST}
        return {"success": True,
                "data": '[1]{"Тип","Количество"}:\n  Справочник,1'}

    def do_GET(self):
        self.server.requests.append(self.path)
        split = urllib.parse.urlsplit(self.path)
        path = split.path
        params = {key: values[-1] for key, values in
                  urllib.parse.parse_qs(split.query).items()}
        if path == "/health":
            return self._respond({"status": "healthy"})
        if path == "/1c/status":
            return self._respond({"version": 1, "channel": "treechan"})
        if path == "/api/get_metadata":
            return self._respond(self._metadata(params))
        return self._respond({"error": "unknown"}, status=404)

    def do_POST(self):
        self.server.requests.append(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b""
        path = urllib.parse.urlsplit(self.path).path
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = {}
        if path in ("/api/get_object_by_link", "/api/get_link_of_object"):
            return self._respond({"error": "bad link"}, status=422)
        if path == "/api/get_metadata":
            return self._respond(self._metadata(payload))
        if path == "/api/execute_query":
            query = payload.get("query", "")
            if "ПроверкаAnon" in query:
                data = "[PER-1]"
            elif "6*7" in query:
                data = "42"
            elif "НаименованиеПоля" in query:
                data = '[1]{"Значение"}:\n  "[STR-1]"'
            elif "ИмяПредопределенныхДанных" in query:
                data = "Прод"
            elif "Контрагенты" in query:
                return self._respond({"success": False,
                                      "error": "Таблица не найдена: "
                                               "Справочник.Контрагенты"})
            elif "Наименование" in query:
                data = '[1]{"Значение"}:\n  "[STR-2]"'
            elif "ТестовыйОбъект" in query:
                data = "[STR-1]"
            else:
                return self._respond({"success": False,
                                      "error": "неожиданный объект запроса"})
            return self._respond({"success": True, "data": data})
        return self._respond({"error": "unknown"}, status=404)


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
    # spec: docs/plans/worktree-db-url.md, Г6; решение оператора 21.12 —
    # шаблон не хардкодит объект метаданных, а выбирает существующий.
    # invariant: в шаблоне нет литерала объекта/каталога проекта.
    hardcoded = re.findall(
        r"(?:Справочник|Документ|Регистр\w*)\.[A-Za-zА-Яа-яЁё_]", text)
    _lib.check("шаблон: нет захардкоженного объекта метаданных",
               not hardcoded and "Контрагенты" not in text,
               ", ".join(hardcoded[:5]) or "Контрагенты")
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
        parser_driver = tmp / "parser_driver.py"
        parser_driver.write_text(PARSER_DRIVER, encoding="utf-8")

        # ── разбор TOON: экранирование, битые строки, JSON-ответ ──
        parser_tree = make_tree(tmp, "parser-tree")
        template_copy = parser_tree / "tests" / "e2e" / "test_contour_basics.py"
        template_copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(TEMPLATE, template_copy)
        r = subprocess.run(
            [sys.executable, str(parser_driver), str(template_copy)],
            capture_output=True, text=True, timeout=30)
        try:
            parsed = json.loads(r.stdout)
        except json.JSONDecodeError:
            parsed = {"error": r.stderr[-300:]}
        _lib.check(
            "шаблон: TOON читает кавычки/запятые/слэши без потери строк",
            parsed.get("rows") == ['с "кавычкой" и, запятой', "с \\слэшем"],
            str(parsed))
        _lib.check(
            "шаблон: битая строка TOON — явная ошибка, не молчаливый пропуск",
            "полей" in parsed.get("bad_row", ""), str(parsed.get("bad_row")))
        _lib.check(
            "шаблон: счётчик TOON не совпал — явная ошибка",
            "строк" in parsed.get("bad_count", ""), str(parsed.get("bad_count")))
        _lib.check(
            "шаблон: JSON-ответ метаданных разобран отдельно от TOON",
            parsed.get("json_rows") == [{"ПолноеИмя": "Справочник.X"}],
            str(parsed.get("json_rows")))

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
        got = run_driver(driver, wt_fact, pkg, starter_log, state)
        _lib.check("ворктри с действительным фактом — свой адрес",
                   got.get("ok") is True
                   and got.get("origin") == "http://127.0.0.1:6101",
                   str(got))

        # ── свой факт сильнее db-share ──
        owner_main = make_tree(
            tmp, "owner-main", desired="http://127.0.0.1:6200/mcp")
        wt_fact_share = make_tree(
            tmp, "wt-fact-share", worktree=True,
            desired="http://127.0.0.1:6100/mcp",
            fact="http://127.0.0.1:6101/mcp",
            share=f"{owner_main.resolve()}\n")
        got = run_driver(driver, wt_fact_share, pkg, starter_log, state)
        _lib.check("ворктри: свой факт сильнее db-share",
                   got.get("ok") is True
                   and got.get("origin") == "http://127.0.0.1:6101",
                   str(got))

        # ── годный db-share — адрес владельца ──
        wt_share = make_tree(
            tmp, "wt-share", worktree=True,
            desired="http://127.0.0.1:6100/mcp",
            share=f"{owner_main.resolve()}\n")
        got = run_driver(driver, wt_share, pkg, starter_log, state)
        _lib.check("ворктри с годным db-share — адрес владельца",
                   got.get("ok") is True
                   and got.get("origin") == "http://127.0.0.1:6200",
                   str(got))

        owner_fact = make_tree(
            tmp, "owner-fact", worktree=True,
            desired="http://127.0.0.1:6300/mcp",
            fact="http://127.0.0.1:6301/mcp")
        wt_share_fact = make_tree(
            tmp, "wt-share-fact", worktree=True,
            desired="http://127.0.0.1:6100/mcp",
            share=f"{owner_fact.resolve()}\n")
        got = run_driver(driver, wt_share_fact, pkg, starter_log, state)
        _lib.check("ворктри с db-share на владельца с фактом — его факт",
                   got.get("ok") is True
                   and got.get("origin") == "http://127.0.0.1:6301",
                   str(got))

        # ── основное дерево без факта — желаемый адрес ──
        main_tree = make_tree(
            tmp, "main-desired", desired="http://127.0.0.1:6400/mcp")
        got = run_driver(driver, main_tree, pkg, starter_log, state)
        _lib.check("основное дерево — желаемый адрес",
                   got.get("ok") is True
                   and got.get("origin") == "http://127.0.0.1:6400",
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

        # ── канал дерева несётся во все REST-запросы шаблона ──
        proxy = RecordingProxy()
        server_thread = threading.Thread(target=proxy.serve_forever,
                                         daemon=True)
        server_thread.start()
        try:
            proxy_port = proxy.server_address[1]
            proxy_url = f"http://127.0.0.1:{proxy_port}/mcp"
            channel_tree = make_tree(
                tmp, "channel-tree", worktree=True,
                desired=proxy_url, fact=proxy_url, channel="treechan")
            clear_log(starter_log)
            r = run_pytest(channel_tree, pkg, starter_log, state,
                           all_tests=True)
            channels = [
                (urllib.parse.parse_qs(
                    urllib.parse.urlsplit(path).query).get("channel")
                 or [""])[0]
                for path in proxy.requests
            ]
            paths = {urllib.parse.urlsplit(path).path
                     for path in proxy.requests}
            expected_paths = {
                "/health", "/1c/status", "/api/execute_query",
                "/api/get_metadata", "/api/get_object_by_link",
                "/api/get_link_of_object",
            }
            _lib.check("шаблон: канал дерева во всех REST-запросах",
                       r.returncode == 0 and proxy.requests
                       and all(channel == "treechan" for channel in channels)
                       and expected_paths <= paths,
                       f"rc={r.returncode} channels={channels} "
                       f"paths={sorted(paths)} out={(r.stdout + r.stderr)[-300:]}")
            # target: базовый шаблон 94da95e падает на отсутствии
            # Справочник.Контрагенты (red-on-base лог в 04-evidence);
            # новый шаблон на этом прокси проходит все пробы.
            _lib.check(
                "target: шаблон проходит на базе без Справочник.Контрагенты",
                r.returncode == 0 and "7 passed" in (r.stdout + r.stderr),
                (r.stdout + r.stderr)[-500:])
        finally:
            proxy.shutdown()
            proxy.server_close()
            server_thread.join(timeout=5)

        # ── JSON-ответ метаданных: отчёт форматов явный, без TOON-парсера ──
        r, _ = run_with_proxy(tmp, pkg, starter_log, state, "json",
                              "json-metadata")
        _lib.check(
            "target: JSON-ответ метаданных проходит пробы шаблона",
            r.returncode == 0 and "7 passed" in (r.stdout + r.stderr),
            (r.stdout + r.stderr)[-500:])

        # ── нет подходящего объекта: discovery отказывает с причиной ──
        r, _ = run_with_proxy(tmp, pkg, starter_log, state, "no-string",
                              "no-string")
        _lib.check(
            "target: discovery отказывает, когда нет подходящего объекта",
            r.returncode != 0
            and "не найден справочник со строковым реквизитом" in (r.stdout + r.stderr),
            (r.stdout + r.stderr)[-500:])

        # ── плохая пагинация: явная ошибка, список не обрывается молча ──
        r, _ = run_with_proxy(tmp, pkg, starter_log, state, "bad-pagination",
                              "bad-pagination")
        output = r.stdout + r.stderr
        _lib.check(
            "target: плохой next_offset — явная ошибка разбора метаданных",
            r.returncode != 0 and "пагинация get_metadata сломана" in output
            and "не разобраны" in output,
            output[-500:])

        # ── автоподъём при спящем прокси для разрешённого адреса ──
        sleeping_port = free_port()
        sleeping = make_tree(
            tmp, "sleeping",
            desired=f"http://127.0.0.1:{sleeping_port}/mcp")
        clear_log(starter_log)
        r = run_pytest(sleeping, pkg, starter_log, state)
        starter_text = read_log(starter_log)
        _lib.check("спящий прокси разрешённого адреса — автоподъём по своему "
                   "корню",
                   str(sleeping.resolve()) in starter_text
                   and "--stop" in starter_text
                   and "адрес 1c-db не разрешён" not in (r.stdout + r.stderr),
                   f"rc={r.returncode}; starter={starter_text!r}; "
                   f"out={(r.stdout + r.stderr)[-300:]}")

        # ── автоподъём адреса из db-share — стенд владельца, не ворктри ──
        owner_sleep_port = free_port()
        owner_sleep = make_tree(
            tmp, "owner-sleep",
            desired=f"http://127.0.0.1:{owner_sleep_port}/mcp")
        wt_desired_port = free_port()
        wt_owner_raise = make_tree(
            tmp, "wt-owner-raise", worktree=True,
            desired=f"http://127.0.0.1:{wt_desired_port}/mcp",
            share=f"{owner_sleep.resolve()}\n")
        clear_log(starter_log)
        r = run_pytest(wt_owner_raise, pkg, starter_log, state)
        starter_text = read_log(starter_log)
        owner_real = str(owner_sleep.resolve())
        wt_real = str(wt_owner_raise.resolve())
        _lib.check("db-share: автоподъём называет корень владельца, а не "
                   "ворктри",
                   owner_real in starter_text and wt_real not in starter_text,
                   f"rc={r.returncode}; starter={starter_text!r}; "
                   f"out={(r.stdout + r.stderr)[-300:]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(_lib.summary())


if __name__ == "__main__":
    main()
