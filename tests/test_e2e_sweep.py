#!/usr/bin/env python3
"""Тесты e2e_sweep.py: прогон как процесса против fake MCP-прокси 1c-db.

Fake-сервер эмулирует handshake + tools/call execute_code: check возвращает
зафиксированный список «остатков», apply — удаляет (счётчик) или отказывает
(маркер с FAIL); отдельные режимы — «клиент молчит» (SSE keep-alive без
ответа, бюджет режет по --timeout) и «ответ без схемы found» (прокси жив,
клиент 1С не подключен — тот самый KeyError из issue #20).

spec: docs/plans/worktree-db-url.md, Г3 — без явного адреса свип
разрешает адрес правилом Г1 (`contour_paths.resolve_db`), в ворктри без
действительного факта и без годного db-share — exit 4 до сетевого
обращения; явные --url/ONEC_DB_URL сужают набор адресов, но не расширяют
его; нечитаемые входы не дают права на чужой адрес.
Фикстуры — деревья с contour.json или действительным фактом, указывающим
на фейковый прокси (прежняя /tmp/nowhere не имеет разрешённого адреса).

Запуск: python3 tests/test_e2e_sweep.py
"""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SWEEP = REPO / "scripts" / "e2e_sweep.py"

ITEMS = [
	{"t": "Справочник.Контрагенты", "g": "guid-cat-1", "n": "Е2Е-0101-А"},
	{"t": "Справочник.Контрагенты", "g": "guid-cat-2", "n": "Е2Е-0101-Б"},
	{"t": "Документ.Платёжка", "g": "guid-doc-1", "n": "Е2Е-0101-1"},
]

INSTANCES = (
	"instances:\n"
	"  inst2:\n"
	"    channel: ch2\n"
	"    connection: File=build/ib2\n"
	"    user: u\n"
	'    password: ""\n'
)


class FakeProxy(ThreadingHTTPServer):
	def __init__(self, clean_after_apply: bool = True):
		super().__init__(("127.0.0.1", 0), Handler)
		self.cleaned = False
		self.clean_after_apply = clean_after_apply
		self.requests = 0
		self.paths = []
		self.checks = 0
		self.deleted_calls = 0
		self.hang_calls = False
		self.nokey_calls = False


class Handler(BaseHTTPRequestHandler):
	server: FakeProxy

	def log_message(self, *a):
		pass

	def _respond(self, payload, session="fake-session", status=200):
		body = json.dumps(payload).encode("utf-8")
		self.send_response(status)
		self.send_header("Content-Type", "application/json")
		if session:
			self.send_header("Mcp-Session-Id", session)
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def _hang_open(self, req_id):
		"""Long-poll без клиента: SSE-поток с keep-alive — socket-timeout
		не срабатывает (прокси капает данными), резать должен общий бюджет."""
		self.send_response(200)
		self.send_header("Content-Type", "text/event-stream")
		self.send_header("Mcp-Session-Id", "fake-session")
		self.end_headers()
		try:
			while True:
				self.wfile.write(b": keepalive\n\n")
				self.wfile.flush()
				time.sleep(0.2)
		except OSError:
			pass

	def do_POST(self):
		self.server.requests += 1
		self.server.paths.append(self.path)
		req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
		method = req.get("method", "")
		if method == "initialize":
			return self._respond({"jsonrpc": "2.0", "id": req["id"], "result": {
				"protocolVersion": "2024-11-05", "capabilities": {}}})
		if method.startswith("notifications/"):
			return self._respond({}, session=None, status=202)
		if method == "tools/call":
			if self.server.hang_calls:
				return self._hang_open(req["id"])
			code = req["params"]["arguments"]["code"]
			if self.server.nokey_calls:
				# клиент заявился и погас: прокси отдаёт ответ тулкита без схемы свипа
				text = json.dumps({"success": True,
				                   "data": json.dumps(
				                       {"error": "клиент не подключен"},
				                       ensure_ascii=False)},
				                  ensure_ascii=False)
				return self._respond({"jsonrpc": "2.0", "id": req["id"], "result": {
					"content": [{"type": "text", "text": text}]}})
			if "Удалить" in code:
				self.server.deleted_calls += 1
				if self.server.clean_after_apply:
					self.server.cleaned = True
					result = {"found": len(ITEMS), "deleted": len(ITEMS), "failed": []}
				else:
					result = {"found": len(ITEMS), "deleted": 0,
					          "failed": [i["t"] + ": " + i["n"] for i in ITEMS]}
				return self._respond({"jsonrpc": "2.0", "id": req["id"], "result": {
					"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}})
			# check: маркер доходит до запроса?
			if "ПОДОБНО" not in code:
				return self._respond({"jsonrpc": "2.0", "id": req["id"], "error":
					{"message": "ожидался запрос ПОДОБНО"}}, session=None)
			self.server.checks += 1
			found = [] if self.server.cleaned else ITEMS
			result = {"found": len(found), "items": found}
			return self._respond({"jsonrpc": "2.0", "id": req["id"], "result": {
				"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}})
		return self._respond({"jsonrpc": "2.0", "id": req.get("id", 0), "error":
			{"message": "unknown method"}}, session=None)


def sweep_env(**extra):
	env = {k: v for k, v in os.environ.items()
	       if k not in ("ONEC_DB_URL", "DSH_1C_STATE_DIR", "E2E_INSTANCE",
	                    "E2E_INSTANCE2", "E2E_PROFILE")}
	env.update(extra)
	return env


def run_sweep(*args, env=None):
	return subprocess.run(
		[sys.executable, str(SWEEP), *[str(a) for a in args]],
		capture_output=True, text=True, timeout=60,
		env=sweep_env(**(env or {})))


def make_tree(base: Path, name: str, *, url=None, channel=None,
              contour=True, contour_bytes=None, local=None,
              local_bytes=None, share=None, share_bytes=None,
              instances=None, instances_bytes=None,
              worktree=False) -> Path:
	tree = base / name
	(tree / ".dsh" / "1c").mkdir(parents=True, exist_ok=True)
	(tree / "v8project.yaml").write_text("infobases:\n  origin:\n",
	                                     encoding="utf-8")
	if contour or contour_bytes is not None:
		target = tree / ".dsh" / "1c" / "contour.json"
		if contour_bytes is not None:
			target.write_bytes(contour_bytes)
		else:
			data = {"1c_db": {"url": url or "http://127.0.0.1:1/mcp"}}
			if channel is not None:
				data["1c_db"]["channel"] = channel
			target.write_text(json.dumps(data), encoding="utf-8")
	if local is not None or local_bytes is not None:
		target = tree / ".dsh" / "1c" / "contour.local.json"
		if local_bytes is not None:
			target.write_bytes(local_bytes)
		else:
			target.write_text(json.dumps({"1c_db": local}), encoding="utf-8")
	if share is not None or share_bytes is not None:
		target = tree / ".dsh" / "1c" / "db-share"
		if share_bytes is not None:
			target.write_bytes(share_bytes)
		else:
			target.write_text(share, encoding="utf-8")
	if instances is not None or instances_bytes is not None:
		target = tree / ".dsh" / "1c" / "db-instances.yaml"
		if instances_bytes is not None:
			target.write_bytes(instances_bytes)
		else:
			target.write_text(instances, encoding="utf-8")
	if worktree:
		(tree / ".git").write_text("gitdir: /nonexistent\n", encoding="utf-8")
	return tree


def with_fact(tree: Path, fact_url: str, desired_url: str):
	layer = {"url": fact_url, "desired_url": desired_url,
	         "root": str(tree.resolve())}
	(tree / ".dsh" / "1c" / "contour.local.json").write_text(
		json.dumps({"1c_db": layer}), encoding="utf-8")


def reset(srv: FakeProxy):
	srv.requests = 0
	srv.paths = []
	srv.checks = 0
	srv.deleted_calls = 0


def refusal_message(r, tree: Path):
	root_real = str(tree.resolve())
	command = ('bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" '
	           + shlex.quote(root_real))
	return r.returncode == 4 and root_real in r.stderr and command in r.stderr


def main() -> int:
	with tempfile.TemporaryDirectory(prefix="e2e-sweep-") as tmp:
		base = Path(tmp)
		state = base / "state"
		(state / "proxies").mkdir(parents=True)
		env_base = {"DSH_1C_STATE_DIR": str(state)}

		with FakeProxy() as srv:
			threading.Thread(target=srv.serve_forever, daemon=True).start()
			url = f"http://127.0.0.1:{srv.server_address[1]}/mcp"
			main_tree = make_tree(base, "main", url=url)

			# ── check: чисто → exit 0 ──
			srv.cleaned = True
			reset(srv)
			r = run_sweep(main_tree, "--url", url, env=env_base)
			check("check чисто: exit 0", r.returncode == 0, r.stdout + r.stderr)
			check("check чисто: текст про отсутствие остатков", "нет" in r.stdout, r.stdout)

			# ── check: есть остатки → exit 1, счёт назван ──
			srv.cleaned = False
			r = run_sweep(main_tree, "--url", url, env=env_base)
			check("check остатки: exit 1", r.returncode == 1, r.stdout + r.stderr)
			check("check остатки: счёт в выводе", "3" in r.stdout, r.stdout)

			# ── apply: чистит, документы раньше справочников ──
			reset(srv)
			r = run_sweep(main_tree, "--url", url, "--apply", env=env_base)
			check("apply: exit 0", r.returncode == 0, r.stdout + r.stderr)
			check("apply: один проход удаления", srv.deleted_calls == 1, str(srv.deleted_calls))
			check("apply: удалено 3", "зачищено: 3; осталось: 0" in r.stdout, r.stdout)

			# ── apply: машиночитаемый json-вывод ──
			srv.cleaned = False
			r = run_sweep(main_tree, "--url", url, "--apply", "--json", env=env_base)
			data = json.loads(r.stdout.strip().splitlines()[-1])
			check("apply json: deleted=3, found_after=0",
			      data.get("deleted") == 3 and data.get("found_after") == 0, str(data))

			# ── url с каналом инстанса (мультистенд #37): query не мешает;
			#    дерево объявляет тот же эффективный канал ──
			chan_tree = make_tree(base, "chan", url=url, channel="inst2")
			srv.cleaned = False
			reset(srv)
			r = run_sweep(chan_tree, "--url", f"{url}?channel=inst2",
			              "--apply", "--json", env=env_base)
			data = json.loads(r.stdout.strip().splitlines()[-1])
			check("url с ?channel=: apply работает в канал",
			      r.returncode == 0 and data.get("deleted") == 3 and srv.deleted_calls == 1,
			      str(data) + f", calls={srv.deleted_calls}")

			# ── канал объявленного инстанса дерева принят явным адресом ──
			declared = make_tree(base, "declared", url=url, instances=INSTANCES)
			srv.cleaned = True
			reset(srv)
			r = run_sweep(declared, "--url", f"{url}?channel=ch2", env=env_base)
			check("явный адрес с каналом объявленного инстанса: принят",
			      r.returncode == 0 and srv.requests > 0
			      and all("channel=ch2" in p for p in srv.paths),
			      f"rc={r.returncode}, requests={srv.requests}, "
			      f"paths={srv.paths[:2]}, {r.stderr[:300]}")
			reset(srv)
			r = run_sweep(declared, "--url", f"{url}?channel=other", env=env_base)
			check("необъявленный канал при объявленных инстансах: exit 4 без сети",
			      refusal_message(r, declared) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── apply: не удаляется → exit 3, неудачи названы ──
			srv.cleaned = False
			srv.clean_after_apply = False
			r = run_sweep(main_tree, "--url", url, "--apply", env=env_base)
			check("apply неудача: exit 3", r.returncode == 3, r.stdout + r.stderr)
			check("apply неудача: остались после зачистки", "осталось: 3" in r.stdout, r.stdout)
			srv.clean_after_apply = True

			# ── недоступный прокси → exit 2 (дерево разрешает тот адрес) ──
			dead = make_tree(base, "dead", url="http://127.0.0.1:1/mcp")
			r = run_sweep(dead, "--url", "http://127.0.0.1:1/mcp", "--json", env=env_base)
			check("недоступен: exit 2", r.returncode == 2, r.stdout + r.stderr)
			check("недоступен: причина в stderr", "недоступен" in r.stderr, r.stderr)
			data = json.loads(r.stdout.strip().splitlines()[-1])
			check("недоступен: error=proxy", data.get("error") == "proxy", str(data))

			# ── прокси жив, клиент никогда не подключался: long-poll с keep-alive,
			#    режет общий бюджет (--timeout), не висит (issue #20) ──
			srv.hang_calls = True
			t0 = time.monotonic()
			r = run_sweep(main_tree, "--url", url, "--timeout", "2", "--json", env=env_base)
			elapsed = time.monotonic() - t0
			srv.hang_calls = False
			check("клиент молчит: exit 2 по бюджету", r.returncode == 2, r.stdout + r.stderr)
			check("клиент молчит: не висит (уложился в 30 с)", elapsed < 30, f"{elapsed:.1f} с")
			data = json.loads(r.stdout.strip().splitlines()[-1])
			check("клиент молчит: error=client-unavailable",
			      data.get("error") == "client-unavailable", str(data))
			check("клиент молчит: причина в stderr", "не подключен" in r.stderr, r.stderr)

			# ── прокси жив, клиент ответил без схемы found → exit 2, не KeyError ──
			srv.nokey_calls = True
			r = run_sweep(main_tree, "--url", url, "--json", env=env_base)
			srv.nokey_calls = False
			check("ответ без found: exit 2", r.returncode == 2, r.stdout + r.stderr)
			check("ответ без found: KeyError пойман", "KeyError" not in r.stderr, r.stderr)
			data = json.loads(r.stdout.strip().splitlines()[-1])
			check("ответ без found: error=client-unavailable",
			      data.get("error") == "client-unavailable", str(data))
			check("ответ без found: причина в stderr", "не подключен" in r.stderr, r.stderr)

			# ── Г3: ворктри без факта и без db-share — exit 4 до сети ──
			wt_bare = make_tree(base, "wt-bare", url=url, worktree=True)
			for label, args, env_extra in (
				("без --url", [], {}),
				("явный --url основного прокси", ["--url", url], {}),
				("ONEC_DB_URL основного прокси", [], {"ONEC_DB_URL": url}),
				("--apply --json", ["--apply", "--json", "--url", url], {}),
			):
				reset(srv)
				r = run_sweep(wt_bare, *args, env={**env_base, **env_extra})
				check(f"ворктри без факта/share ({label}): exit 4 до сети",
				      refusal_message(r, wt_bare) and srv.requests == 0,
				      f"rc={r.returncode}, requests={srv.requests}, "
				      f"{r.stderr[:300]}")
				if "--json" in args:
					data = json.loads(r.stdout.strip().splitlines()[-1])
					check("отказ адреса json: error=address-not-allowed",
					      data.get("error") == "address-not-allowed"
					      and data.get("cause") == "no-stand", str(data))

			# ── Г3: владелец db-share нерезолвящийся/без факта — отказ до сети ──
			missing_owner = base / "missing-owner"
			wt_share_missing = make_tree(
				base, "wt-share-missing", url=url, worktree=True,
				share=str(missing_owner) + "\n")
			for args in ([], ["--apply", "--url", url]):
				reset(srv)
				r = run_sweep(wt_share_missing, *args, env=env_base)
				check(f"db-share на несуществующего владельца ({args}): exit 4 без сети",
				      refusal_message(r, wt_share_missing) and srv.requests == 0,
				      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			owner_wt = make_tree(base, "owner-wt", url="http://127.0.0.1:1/mcp",
			                     worktree=True)
			wt_share_owner_wt = make_tree(
				base, "wt-share-owner-wt", url=url, worktree=True,
				share=str(owner_wt.resolve()) + "\n")
			reset(srv)
			r = run_sweep(wt_share_owner_wt, env=env_base)
			check("db-share на владельца-ворктри без факта: exit 4 без сети",
			      refusal_message(r, wt_share_owner_wt) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── Г3: нечитаемые contour.json — отказ без адреса по умолчанию ──
			wt_bad_contour = make_tree(base, "wt-bad-contour", worktree=True,
			                           contour_bytes=b"\xff\xfe\n")
			for label, args in (("без --url", []), ("явный --url", ["--url", url])):
				reset(srv)
				r = run_sweep(wt_bad_contour, *args, env=env_base)
				check(f"нечитаемый contour.json ({label}): exit 4 без сети",
				      refusal_message(r, wt_bad_contour) and srv.requests == 0,
				      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			main_bad_contour = make_tree(base, "main-bad-contour",
			                             contour_bytes=b"\xff\xfe\n")
			reset(srv)
			r = run_sweep(main_bad_contour, env=env_base)
			check("нечитаемый contour.json основного дерева: exit 4 без сети "
			      "(молчаливого адреса по умолчанию нет)",
			      refusal_message(r, main_bad_contour) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── нечитаемый контейнер инстансов прав на канал не даёт ──
			bad_instances = make_tree(base, "bad-instances", url=url,
			                          instances_bytes=b"\xff\xfe\n")
			srv.cleaned = True
			reset(srv)
			r = run_sweep(bad_instances, "--url", f"{url}?channel=ch2", env=env_base)
			check("нечитаемый db-instances.yaml прав на канал не даёт: exit 4 без сети",
			      refusal_message(r, bad_instances) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			reset(srv)
			r = run_sweep(bad_instances, env=env_base)
			check("нечитаемый db-instances.yaml: желаемый адрес дерева работает",
			      r.returncode == 0 and srv.requests > 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── ворктри с пробелом в пути: команда подъёма экранирована ──
			space_tree = make_tree(base, "wt with space", url=url, worktree=True)
			reset(srv)
			r = run_sweep(space_tree, env=env_base)
			check("отказ называет экранированный путь с пробелом",
			      refusal_message(r, space_tree) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── Г3: нечитаемый contour.local.json ──
			wt_bad_local = make_tree(base, "wt-bad-local", url=url,
			                         worktree=True, local_bytes=b"\xff\xfe\n")
			reset(srv)
			r = run_sweep(wt_bad_local, env=env_base)
			check("нечитаемый contour.local.json ворктри: exit 4 без сети",
			      refusal_message(r, wt_bad_local) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			main_bad_local = make_tree(base, "main-bad-local", url=url,
			                           local_bytes=b"\xff\xfe\n")
			reset(srv)
			r = run_sweep(main_bad_local,
			              "--url", url.replace("/mcp", "/other"), env=env_base)
			check("нечитаемый local основного дерева не даёт права на чужой адрес",
			      refusal_message(r, main_bad_local) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			srv.cleaned = True
			reset(srv)
			r = run_sweep(main_bad_local, env=env_base)
			check("нечитаемый local основного дерева: разрешён желаемый адрес",
			      r.returncode == 0 and srv.requests > 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── Г3: нечитаемый db-share — отказ независимо от дерева ──
			main_bad_share = make_tree(base, "main-bad-share", url=url,
			                           share_bytes=b"\xff\xfe\n")
			reset(srv)
			r = run_sweep(main_bad_share, env=env_base)
			check("нечитаемый db-share основного дерева: exit 4 без сети",
			      refusal_message(r, main_bad_share) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			wt_bad_share = make_tree(base, "wt-bad-share", url=url,
			                         worktree=True, share_bytes=b"\xff\xfe\n")
			reset(srv)
			r = run_sweep(wt_bad_share, env=env_base)
			check("нечитаемый db-share ворктри: exit 4 без сети",
			      refusal_message(r, wt_bad_share) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── Г3: основное дерево без факта — желаемый адрес ──
			srv.cleaned = True
			reset(srv)
			r = run_sweep(main_tree, env=env_base)
			check("основное дерево без факта: свип разрешает желаемый адрес",
			      r.returncode == 0 and srv.requests > 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stdout}{r.stderr}")
			reset(srv)
			r = run_sweep(main_tree, env={**env_base, "ONEC_DB_URL": url})
			check("ONEC_DB_URL, совпавший с разрешённым: принят",
			      r.returncode == 0 and srv.requests > 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			reset(srv)
			r = run_sweep(main_tree, "--url", f"{url}?channel=other", env=env_base)
			check("явный адрес с чужим каналом: exit 4 без сети",
			      refusal_message(r, main_tree) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")
			chan_explicit = make_tree(base, "chan-explicit", url=url,
			                          channel="base2")
			srv.cleaned = True
			reset(srv)
			r = run_sweep(chan_explicit, "--url", url, env=env_base)
			check("явный адрес без ?channel при непустом канале дерева: "
			      "запросы идут с эффективным каналом",
			      r.returncode == 0 and srv.requests > 0
			      and all("channel=base2" in p for p in srv.paths),
			      f"rc={r.returncode}, requests={srv.requests}, "
			      f"paths={srv.paths[:2]}, {r.stderr[:300]}")
			reset(srv)
			r = run_sweep(main_tree, "--url", "http://127.0.0.1:1/mcp", env=env_base)
			check("явный чужой адрес: exit 4 без сети",
			      refusal_message(r, main_tree) and srv.requests == 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stderr[:300]}")

			# ── Г3: свой факт (переезд порта) — фактический адрес ──
			old_url = "http://127.0.0.1:1/mcp"
			own_move = make_tree(base, "own-move", url=old_url)
			with_fact(own_move, url, old_url)
			srv.cleaned = True
			reset(srv)
			r = run_sweep(own_move, env=env_base)
			check("свой факт с переездом порта: свип в фактическом адресе",
			      r.returncode == 0 and srv.requests > 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stdout}{r.stderr}")

			# ── Г3: свой факт сильнее db-share ──
			share_old_owner = make_tree(base, "share-old-owner", url=old_url)
			own_share = make_tree(
				base, "own-share", url=old_url, worktree=True,
				share=str(share_old_owner.resolve()) + "\n")
			with_fact(own_share, url, old_url)
			srv.cleaned = True
			reset(srv)
			r = run_sweep(own_share, env=env_base)
			check("свой факт и db-share одновременно: свип в своём факте",
			      r.returncode == 0 and srv.requests > 0,
			      f"rc={r.returncode}, requests={srv.requests}, {r.stdout}{r.stderr}")

			# ── Г3: годный db-share — адрес владельца (включая переезд порта) ──
			owner_main = make_tree(base, "owner-main", url=url,
			                       channel="owner-ch")
			share_ok = make_tree(
				base, "share-ok", url=old_url, channel="wt-ch",
				worktree=True, share=str(owner_main.resolve()) + "\n")
			srv.cleaned = True
			reset(srv)
			r = run_sweep(share_ok, env=env_base)
			check("годный db-share (владелец основное дерево): адрес и канал владельца",
			      r.returncode == 0 and srv.requests > 0
			      and all("channel=owner-ch" in p for p in srv.paths)
			      and not any("wt-ch" in p for p in srv.paths),
			      f"rc={r.returncode}, requests={srv.requests}, "
			      f"paths={srv.paths[:2]}, {r.stdout}{r.stderr}")
			owner_move = make_tree(base, "owner-move", url=old_url,
			                       channel="owner-ch")
			with_fact(owner_move, url, old_url)
			share_move = make_tree(
				base, "share-move", url=old_url, channel="wt-ch",
				worktree=True, share=str(owner_move.resolve()) + "\n")
			reset(srv)
			r = run_sweep(share_move, env=env_base)
			check("годный db-share с переездом порта владельца: фактический адрес и канал владельца",
			      r.returncode == 0 and srv.requests > 0
			      and all("channel=owner-ch" in p for p in srv.paths)
			      and not any("wt-ch" in p for p in srv.paths),
			      f"rc={r.returncode}, requests={srv.requests}, "
			      f"paths={srv.paths[:2]}, {r.stdout}{r.stderr}")

	# ── маркер кастомный доходит до запроса (в коде ПОДОБНО с маркером) ──
	with FakeProxy() as srv:
		threading.Thread(target=srv.serve_forever, daemon=True).start()
		url = f"http://127.0.0.1:{srv.server_address[1]}/mcp"
		with tempfile.TemporaryDirectory(prefix="e2e-sweep-marker-") as tmp:
			base = Path(tmp)
			state = base / "state"
			(state / "proxies").mkdir(parents=True)
			tree = make_tree(base, "marker", url=url)
			seen = []
			orig = Handler.do_POST
			def spy(self):
				# самодостаточный обработчик: orig нельзя звать после чтения потока
				req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
				method = req.get("method", "")
				if method == "initialize":
					return self._respond({"jsonrpc": "2.0", "id": req["id"], "result": {
						"protocolVersion": "2024-11-05", "capabilities": {}}})
				if method.startswith("notifications/"):
					return self._respond({}, session=None, status=202)
				seen.append(req["params"]["arguments"]["code"])
				result = {"found": 0, "items": []}
				return self._respond({"jsonrpc": "2.0", "id": req.get("id", 0), "result": {
					"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}})
			Handler.do_POST = spy
			try:
				run_sweep(tree, "--url", url, "--marker", "Е2Е-0502-",
				          env={"DSH_1C_STATE_DIR": str(state)})
			finally:
				Handler.do_POST = orig
			check("кастомный маркер в запросе",
			      any("Е2Е-0502-" in c for c in seen), str(seen)[:200])

	return summary()


if __name__ == "__main__":
	sys.exit(main())
