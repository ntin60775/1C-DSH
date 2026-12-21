#!/usr/bin/env python3
"""contour_paths.py — общий слой раскладок, состояния и разбора инстансов.

spec: docs/plans/dsh-contour.md, «Готово» 9 (Т10) — раскладки только DSH,
корень состояния задаёт DSH_1C_STATE_DIR; разбор db-instances.yaml переехал
из снятого wire_config.py без изменения семантики (мультистенд #37, Т6).
Ожидаемые значения разбора — из шаблона templates/db-instances.example.yaml
и семантики скаляров (кавычки, inline-комментарий), не из кода модуля.

Запуск: python3 tests/test_contour_paths.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import contour_paths as cp  # noqa: E402
from _lib import check, summary  # noqa: E402

# Пример из шаблона templates/db-instances.example.yaml (независимый источник).
TEMPLATE_INSTANCE = """instances:
  base2:
    channel: base2
    connection: File=build/ib/base2
    user: ""
    password: ""
    display: 98
    publish_port: 6011
"""


def main() -> int:
	# ── таблица раскладок: только DSH (Т10) ──
	check("LAYOUT_DIRS: канон и промежуточная, legacy снят",
	      cp.LAYOUT_DIRS == (".dsh/1c", ".dsh"), str(cp.LAYOUT_DIRS))

	# ── корень состояния ──
	saved = os.environ.get("DSH_1C_STATE_DIR")
	try:
		os.environ["DSH_1C_STATE_DIR"] = "/tmp/contour-state"
		root, source = cp.state_root()
		check("state_root: DSH_1C_STATE_DIR задаёт корень",
		      str(root) == "/tmp/contour-state" and source == "DSH_1C_STATE_DIR",
		      f"{root} ({source})")
		os.environ["DSH_1C_STATE_DIR"] = "~__no_such_user__/state"
		root, source = cp.state_root()
		check("state_root: ~user — литерал, не раскрывается",
		      str(root) == "~__no_such_user__/state"
		      and source == "DSH_1C_STATE_DIR",
		      f"{root} ({source})")
		os.environ["DSH_1C_STATE_DIR"] = "~/state"
		root, source = cp.state_root()
		check("state_root: ~/ раскрывается в домашний каталог",
		      root == Path.home() / "state", f"{root} ({source})")
		os.environ.pop("DSH_1C_STATE_DIR", None)
		root, source = cp.state_root()
		check("state_root: без переменной — ~/.dsh/state/1c",
		      root == Path.home() / ".dsh" / "state" / "1c" and source == "умолчание",
		      f"{root} ({source})")
	finally:
		if saved is None:
			os.environ.pop("DSH_1C_STATE_DIR", None)
		else:
			os.environ["DSH_1C_STATE_DIR"] = saved

	with tempfile.TemporaryDirectory(prefix="contour-paths-") as tmp:
		root = Path(tmp)
		# ── find_input: канон перекрывает промежуточную ──
		(root / ".dsh").mkdir(parents=True)
		(root / ".dsh" / "contour.json").write_text('{"layer": "flat"}', encoding="utf-8")
		hit = cp.find_input(root, "contour.json")
		check("find_input: промежуточная .dsh читается",
		      hit is not None and hit[1] == ".dsh/contour.json", str(hit))
		(root / ".dsh" / "1c").mkdir(parents=True)
		(root / ".dsh" / "1c" / "contour.json").write_text('{"layer": "canon"}', encoding="utf-8")
		hit = cp.find_input(root, "contour.json")
		check("find_input: канон .dsh/1c перекрывает .dsh",
		      hit is not None and hit[1] == ".dsh/1c/contour.json", str(hit))
		check("find_input: отсутствующий вход — None",
		      cp.find_input(root, "db-instances.yaml") is None, "не None")

		# ── parse_instances_at: семантика шаблона и скаляров ──
		inst = root / "db-instances.yaml"
		inst.write_text(TEMPLATE_INSTANCE, encoding="utf-8")
		records = cp.parse_instances_at(inst)
		check("разбор: одна запись base2 из шаблона",
		      len(records) == 1 and records[0]["name"] == "base2", str(records))
		r = records[0]
		check("разбор: поля шаблона прочитаны",
		      r["channel"] == "base2" and r["connection"] == "File=build/ib/base2"
		      and r["display"] == "98" and r["publish_port"] == "6011"
		      and r["user"] == "" and r["password"] == "", str(r))
		check("разбор: _seen несёт присутствующие ключи",
		      {"channel", "connection", "user", "password", "display", "publish_port"}
		      <= r["_seen"], str(r["_seen"]))

		inst.write_text("instances:\n  b2:\n    connection: File=x\n    user: u\n"
		                '    password: ""\n', encoding="utf-8")
		r = cp.parse_instances_at(inst)[0]
		# Запись несёт канал как объявлен: фолбэк «имя инстанса» применяют
		# потребители (doctor, run_e2e, publish_ib, start_1c_db) и валидация —
		# семантика снятого wire_config.py, перенос без изменения.
		check("разбор: канал не задан — в записи пусто (фолбэк на потребителе)",
		      r["channel"] == "", str(r))
		check("разбор: password отсутствует в _seen (пустой валиден, отсутствие — нет)",
		      "publish_port" not in r["_seen"] and "password" in r["_seen"], str(r["_seen"]))

		inst.write_text("instances:\n  b2:\n    password: 'p#1'   # комментарий\n"
		                "    connection: File=x\n    user: u\n", encoding="utf-8")
		r = cp.parse_instances_at(inst)[0]
		check("скаляр: кавычки сняты, inline-комментарий вне кавычек срезан",
		      r["password"] == "p#1", repr(r["password"]))

		for bad, fragment in (
			("instances:\n\tb2:\n", "табуляция"),
			("instances:\n  B2:\n    connection: File=x\n", "имя инстанса"),
			("instances:\n  b2:\n    channel: два\n", "канал"),
			("instances:\n  b2:\n    мусор\n", "не разобрал строку"),
		):
			inst.write_text(bad, encoding="utf-8")
			try:
				cp.parse_instances_at(inst)
				check(f"fail-loud: {fragment}", False, "ValueError не поднят")
			except ValueError as error:
				check(f"fail-loud: {fragment}", fragment in str(error), str(error))

		# ── channel_url ──
		check("channel_url: ? к url без query",
		      cp.channel_url("http://h/mcp", "ch") == "http://h/mcp?channel=ch", "")
		check("channel_url: & к url с query",
		      cp.channel_url("http://h/mcp?x=1", "ch") == "http://h/mcp?x=1&channel=ch", "")
		check("channel_url: существующий channel заменяется, не дублируется",
		      cp.channel_url("http://h/mcp?channel=old&x=1", "ch")
		      == "http://h/mcp?x=1&channel=ch", "")

		# ── идентичность дерева и верификация факта (Т1) ──
		# spec: docs/plans/tree-base-isolation.md, «Готово» 1 — own/foreign/
		# no-fact/port-foreign; treeKey = sha1(realpath корня) первые 8.
		tree = root / "tree"
		tree.mkdir()
		other = root / "other"
		other.mkdir()
		key = hashlib.sha1(str(tree.resolve()).encode("utf-8")).hexdigest()[:8]
		check("tree_key: sha1(realpath корня), первые 8",
		      cp.tree_key(tree) == key, f"{cp.tree_key(tree)!r} != {key!r}")

		desired = "http://127.0.0.1:6100/mcp"
		fact = "http://127.0.0.1:6101/mcp"
		contour = {"1c_db": {"url": desired}}
		state = root / "state"
		own_local = {"1c_db": {"url": fact, "desired_url": desired,
		                       "root": str(tree.resolve())}}
		check("actual_db_url: own — свой root, фактический url",
		      cp.actual_db_url(contour, own_local, tree, state_dir=state)
		      == {"kind": "own", "url": fact, "desired": desired},
		      str(cp.actual_db_url(contour, own_local, tree, state_dir=state)))
		foreign_local = {"1c_db": {"url": fact, "desired_url": desired,
		                           "root": str(other.resolve())}}
		check("actual_db_url: foreign — чужой root недействителен",
		      cp.actual_db_url(contour, foreign_local, tree, state_dir=state)
		      == {"kind": "foreign", "owner": str(other.resolve()),
		          "desired": desired},
		      str(cp.actual_db_url(contour, foreign_local, tree, state_dir=state)))
		check("actual_db_url: no-fact — local нет",
		      cp.actual_db_url(contour, None, tree, state_dir=state)
		      == {"kind": "no-fact", "desired": desired}, "")
		check("actual_db_url: no-fact — local без root",
		      cp.actual_db_url(contour, {"1c_db": {"url": fact,
		                                           "desired_url": desired}},
		                       tree, state_dir=state)
		      == {"kind": "no-fact", "desired": desired}, "")
		stale = {"1c_db": {"url": fact, "desired_url": "http://127.0.0.1:6200/mcp",
		                   "root": str(tree.resolve())}}
		check("actual_db_url: смена желаемого снимает факт (no-fact)",
		      cp.actual_db_url(contour, stale, tree, state_dir=state)
		      == {"kind": "no-fact", "desired": desired}, "")

		proxies = state / "proxies"
		proxies.mkdir(parents=True)

		def write_owner(port, owner_root, pid):
			record = {"root": str(owner_root.resolve()),
			          "treeKey": hashlib.sha1(
			              str(owner_root.resolve()).encode("utf-8")).hexdigest()[:8],
			          "pid": pid, "url": fact}
			(proxies / f"{port}.json").write_text(json.dumps(record),
			                                      encoding="utf-8")

		write_owner(6101, other, os.getpid())
		check("actual_db_url: port-foreign — порт факта держит живое чужое дерево",
		      cp.actual_db_url(contour, own_local, tree, state_dir=state)
		      == {"kind": "port-foreign", "owner": str(other.resolve()),
		          "desired": desired},
		      str(cp.actual_db_url(contour, own_local, tree, state_dir=state)))
		write_owner(6100, other, os.getpid())
		check("actual_db_url: port-foreign — желаемый порт занят чужим деревом",
		      cp.actual_db_url(contour, None, tree, state_dir=state)
		      == {"kind": "port-foreign", "owner": str(other.resolve()),
		          "desired": desired}, "")
		write_owner(80, other, os.getpid())
		check("actual_db_url: неявный порт url — эффективный 80",
		      cp.actual_db_url({"1c_db": {"url": "http://127.0.0.1/mcp"}},
		                       None, tree, state_dir=state)
		      == {"kind": "port-foreign", "owner": str(other.resolve()),
		          "desired": "http://127.0.0.1/mcp"}, "")
		dead = int(subprocess.run(["sh", "-c", "echo $$"], capture_output=True,
		                          text=True).stdout)
		write_owner(6101, other, dead)
		check("actual_db_url: запись с мёртвым pid владельцем не считается",
		      cp.actual_db_url(contour, own_local, tree, state_dir=state)
		      == {"kind": "own", "url": fact, "desired": desired}, "")

		# ── правило контура (Т4) ──
		# spec: docs/plans/tree-base-isolation.md, «Контур» — явный маркер
		# сильнее вывода; нечитаемый/пустой/неизвестный маркер — prod без
		# fallback; без маркера локальная файловая база дерева — test, Srvr=
		# или файловая вне дерева — prod; legacy-ключ — только без маркера;
		# db-share — строжайший из своего и владельца.
		LOCAL = "infobases:\n  origin:\n    connection: File=build/ib\n"
		SRVR = 'infobases:\n  origin:\n    connection: Srvr="srv";Ref="db"\n'
		LEGACY = "contour: test\n" + LOCAL

		cases_root = root / "contour-cases"

		def write_case(name, files, unreadable_marker=False):
			tree = cases_root / name
			for relative, content in files.items():
				path = tree / relative
				path.parent.mkdir(parents=True, exist_ok=True)
				path.write_text(content.replace("$TMP", str(root)),
				                encoding="utf-8")
			if unreadable_marker:
				(tree / ".dsh" / "1c" / "contour").mkdir(
					parents=True, exist_ok=True)
			return tree

		rule = getattr(cp, "contour_of", None)

		def contour_info(tree):
			try:
				return rule(tree) if callable(rule) else {}
			except Exception as error:  # noqa: BLE001 — сбой обязан быть виден
				return {"error": type(error).__name__}

		cases = (
			("marker-test", {"v8project.local.yaml": LOCAL,
			                 ".dsh/1c/contour": "test\n"}, "test", "marker", False),
			("marker-prod", {"v8project.local.yaml": LOCAL,
			                 ".dsh/1c/contour": "prod\n"}, "prod", "marker", False),
			("marker-empty", {"v8project.local.yaml": LOCAL,
			                  ".dsh/1c/contour": ""}, "prod", "marker", False),
			("marker-unknown", {"v8project.local.yaml": LOCAL,
			                    ".dsh/1c/contour": "может быть\n"},
			 "prod", "marker", False),
			("marker-unreadable", {"v8project.local.yaml": LEGACY},
			 "prod", "marker", True),
			("local-relative", {"v8project.local.yaml": LOCAL},
			 "test", "locality", False),
			("local-absolute",
			 {"v8project.local.yaml":
			  "infobases:\n  origin:\n    connection: File=$TMP/contour-cases/local-absolute/build/ib\n"},
			 "test", "locality", False),
			("server", {"v8project.local.yaml": SRVR},
			 "prod", "locality", False),
			("file-outside",
			 {"v8project.local.yaml":
			  "infobases:\n  origin:\n    connection: File=$TMP/outside/build/ib\n"},
			 "prod", "locality", False),
			("no-base", {}, "prod", "locality", False),
			("legacy-test", {"v8project.local.yaml": LEGACY},
			 "test", "legacy", False),
			("legacy-prod-over-locality",
			 {"v8project.local.yaml":
			  "contour: prod\n" + LOCAL}, "prod", "legacy", False),
			("marker-prod-over-legacy",
			 {"v8project.local.yaml": LEGACY,
			  ".dsh/1c/contour": "prod\n"}, "prod", "marker", False),
			("marker-test-on-server", {"v8project.local.yaml": SRVR,
			                           ".dsh/1c/contour": "test\n"},
			 "test", "marker", False),
			# P2.9: неизвестный маркер не проваливается в legacy contour: test.
			("marker-unknown-legacy",
			 {"v8project.local.yaml": LEGACY,
			  ".dsh/1c/contour": "может быть\n"}, "prod", "marker", False),
			# P3.7: раскрывается только ~ и ~/; ~user — не локальная.
			("tilde-user",
			 {"v8project.local.yaml":
			  "infobases:\n  origin:\n    connection: File=~__no_such_user__/db\n"},
			 "prod", "locality", False),
		)
		for name, files, want_kind, want_source, unreadable in cases:
			tree = write_case(name, files, unreadable_marker=unreadable)
			info = contour_info(tree) or {}
			check(f"контур {name}: {want_kind}/{want_source}",
			      info.get("kind") == want_kind
			      and info.get("source") == want_source,
			      f"{info!r}")

		# P2.5: имена на `..` внутри дерева — не traversal: resolve решает.
		dotdot = write_case("local-dotdot-name",
		                    {"v8project.local.yaml":
		                     "infobases:\n  origin:\n    connection: File=..data/ib\n"})
		info = contour_info(dotdot) or {}
		check("контур local-dotdot-name: test/locality",
		      info.get("kind") == "test" and info.get("source") == "locality",
		      f"{info!r}")

		# P3.8: цикл символических ссылок не валит правило — prod.
		loop = write_case("symlink-loop",
		                  {"v8project.local.yaml":
		                   "infobases:\n  origin:\n    connection: File=loop-db\n"})
		os.symlink("loop-db", loop / "loop-db")
		info = contour_info(loop) or {}
		check("контур symlink-loop: prod/locality", info.get("kind") == "prod"
		      and info.get("source") == "locality", f"{info!r}")

		# P2.4: не-UTF8 маркер — существующий, но нечитаемый: prod/marker.
		non_utf8 = write_case("marker-non-utf8", {"v8project.local.yaml": LOCAL})
		(non_utf8 / ".dsh" / "1c").mkdir(parents=True, exist_ok=True)
		(non_utf8 / ".dsh" / "1c" / "contour").write_bytes(b"test\xff\n")
		info = contour_info(non_utf8) or {}
		check("контур marker-non-utf8: prod/marker", info.get("kind") == "prod"
		      and info.get("source") == "marker", f"{info!r}")

		# абсолютный путь и отсутствие базы: подключение названо честно
		check("контур local-relative: эффективное подключение File=build/ib",
		      (contour_info(cases_root / "local-relative") or {}).get("connection")
		      == "File=build/ib",
		      str(contour_info(cases_root / "local-relative")))
		check("контур no-base: подключение не объявлено (None)",
		      (contour_info(cases_root / "no-base") or {}).get("connection") is None,
		      str(contour_info(cases_root / "no-base")))

		# db-share: строжайший контур своего дерева и владельца
		owner_test = write_case("share-owner-test",
		                        {"v8project.local.yaml": LOCAL})
		owner_prod = write_case("share-owner-prod",
		                        {"v8project.local.yaml": SRVR})
		share_cases = (
			("share-test-test",
			 {"v8project.local.yaml": LOCAL,
			  ".dsh/1c/db-share": f"{owner_test.resolve()}\n"},
			 "test", "share"),
			("share-test-prod",
			 {"v8project.local.yaml": LOCAL,
			  ".dsh/1c/db-share": f"{owner_prod.resolve()}\n"},
			 "prod", "share"),
			("share-prod-test",
			 {"v8project.local.yaml": SRVR,
			  ".dsh/1c/db-share": f"{owner_test.resolve()}\n"},
			 "prod", "share"),
			("share-broken",
			 {"v8project.local.yaml": LOCAL,
			  ".dsh/1c/db-share": ""},
			 "test", "locality"),
			# spec: docs/plans/tree-base-isolation.md, «Контур»: «битый
			# share оставляет свой контур» — share на себя битый, источник свой.
			("share-self",
			 {"v8project.local.yaml": LOCAL,
			  ".dsh/1c/db-share": "$TMP/contour-cases/share-self\n"},
			 "test", "locality"),
			# P2.10: битый share — не только пустой файл.
			("share-multiline",
			 {"v8project.local.yaml": LOCAL,
			  ".dsh/1c/db-share": f"{owner_test.resolve()}\n{owner_test.resolve()}\n"},
			 "test", "locality"),
			("share-relative",
			 {"v8project.local.yaml": LOCAL,
			  ".dsh/1c/db-share": "other-tree\n"},
			 "test", "locality"),
		)
		for name, files, want_kind, want_source in share_cases:
			tree = write_case(name, files)
			info = contour_info(tree) or {}
			check(f"контур {name}: {want_kind}/{want_source}",
			      info.get("kind") == want_kind
			      and info.get("source") == want_source,
			      f"{info!r}")
		check("контур share-test-prod: источник называет владельца",
		      (contour_info(cases_root / "share-test-prod") or {}).get("detail")
		      == str(owner_prod.resolve()),
		      str(contour_info(cases_root / "share-test-prod")))
		check("контур share-test-prod: root — корень владельца (для текста)",
		      (contour_info(cases_root / "share-test-prod") or {}).get("root")
		      == str(owner_prod.resolve()),
		      str(contour_info(cases_root / "share-test-prod")))

		# P2.10: нечитаемый share (каталог) — битый, свой контур.
		unreadable_share = write_case("share-unreadable",
		                              {"v8project.local.yaml": LOCAL})
		(unreadable_share / ".dsh" / "1c" / "db-share").mkdir(parents=True)
		info = contour_info(unreadable_share) or {}
		check("контур share-unreadable: test/locality", info.get("kind") == "test"
		      and info.get("source") == "locality", f"{info!r}")

		# P3.8: цикл ссылок в db-share — битый share, свой контур, без падения.
		loop_share = write_case("share-loop", {"v8project.local.yaml": LOCAL})
		(loop_share / ".dsh" / "1c").mkdir(parents=True, exist_ok=True)
		os.symlink("loop-owner", loop_share / "loop-owner")
		(loop_share / ".dsh" / "1c" / "db-share").write_text(
			str(loop_share / "loop-owner") + "\n", encoding="utf-8")
		info = contour_info(loop_share) or {}
		check("контур share-loop: test/locality (битый share не валит)",
		      info.get("kind") == "test" and info.get("source") == "locality",
		      f"{info!r}")

		# ── update_registry: атомарная запись под flock ──
		state = root / "state"
		ok, error = cp.update_registry(
			lambda data: data["projects"].update({"/p": {"path": "/p", "layout": "dsh"}}) or True,
			state_dir=state)
		check("реестр: запись создана", ok and error is None, str(error))
		data = json.loads((state / cp.REGISTRY).read_text(encoding="utf-8"))
		check("реестр: версия и запись на месте",
		      data["version"] == 1 and data["projects"]["/p"]["layout"] == "dsh",
		      str(data))
		ok, error = cp.update_registry(lambda data: False, state_dir=state)
		check("реестр: mutate False — файл не переписан", ok, str(error))
		(state / cp.REGISTRY).write_text("{not json", encoding="utf-8")
		ok, error = cp.update_registry(lambda data: True, state_dir=state)
		check("реестр: битый файл не чинится молча", not ok and "не читается" in (error or ""),
		      str((ok, error)))
		check("реестр: lock-файл не подменяется", (state / (cp.REGISTRY + ".lock")).is_file(), "")

		# ── правило адреса 1c-db (Г1, tickets/worktree-db-url/01-rule-address.md) ──
		# spec: docs/plans/worktree-db-url.md, Г1 и «Правило и термины».
		# Ожидаемые значения — realpath фикстур, url из их конфигов и записи
		# реестра, записанные тестом; матрица повторяет сценарии
		# tests/unit/delivery.spec.ts и добавляет входы Python-правила.
		rule_root = root / "rule"
		rule_root.mkdir()
		rule_desired = "http://127.0.0.1:6100/mcp"
		rule_fact = "http://127.0.0.1:6101/mcp"
		owner_desired = "http://127.0.0.1:6200/mcp"
		owner_fact = "http://127.0.0.1:6201/mcp"

		def rule_tree(name, contour_url=rule_desired, *, worktree=False,
		              marker=True, contour_present=True,
		              share=None, contour_bytes=None, local_bytes=None,
		              share_bytes=None, channel=None,
		              instances=None, instances_bytes=None):
			tree = rule_root / name
			tree.mkdir()
			if marker:
				(tree / "v8project.yaml").write_text("workPath: src\n",
				                                     encoding="utf-8")
			if contour_present:
				data = {"1c_db": {"url": contour_url}}
				if channel is not None:
					data["1c_db"]["channel"] = channel
				path = tree / ".dsh" / "1c" / "contour.json"
				path.parent.mkdir(parents=True, exist_ok=True)
				if contour_bytes is not None:
					path.write_bytes(contour_bytes)
				else:
					path.write_text(json.dumps(data), encoding="utf-8")
			if local_bytes is not None:
				path = tree / ".dsh" / "1c" / "contour.local.json"
				path.parent.mkdir(parents=True, exist_ok=True)
				path.write_bytes(local_bytes)
			if share is not None or share_bytes is not None:
				path = tree / ".dsh" / "1c" / "db-share"
				path.parent.mkdir(parents=True, exist_ok=True)
				if share_bytes is not None:
					path.write_bytes(share_bytes)
				else:
					path.write_text(share, encoding="utf-8")
			if instances is not None or instances_bytes is not None:
				path = tree / ".dsh" / "1c" / "db-instances.yaml"
				path.parent.mkdir(parents=True, exist_ok=True)
				if instances_bytes is not None:
					path.write_bytes(instances_bytes)
				else:
					path.write_text(instances, encoding="utf-8")
			if worktree:
				(tree / ".git").write_text("gitdir: /nonexistent\n",
				                            encoding="utf-8")
			return tree

		def with_local(tree, url, desired, root_tree=None, explicit_root=None):
			layer = {
				"url": url,
				"desired_url": desired,
				"root": str((explicit_root or root_tree or tree).resolve()),
			}
			path = tree / ".dsh" / "1c" / "contour.local.json"
			path.parent.mkdir(parents=True, exist_ok=True)
			path.write_text(json.dumps({"1c_db": layer}),
			                encoding="utf-8")

		def rule_state(name, records=()):
			path = rule_root / f"state-{name}"
			(path / "proxies").mkdir(parents=True, exist_ok=True)
			for port, owner, url in records:
				real = str(owner.resolve())
				key = hashlib.sha1(real.encode("utf-8")).hexdigest()[:8]
				(path / "proxies" / f"{port}.json").write_text(
					json.dumps({"root": real, "treeKey": key,
					            "pid": os.getpid(), "url": url}),
					encoding="utf-8")
			return path

		def outcome(tree, state_dir, explicit=None):
			return cp.resolve_db(tree, state_dir=state_dir, explicit=explicit)

		empty_state = rule_root / "state-empty"
		foreign = rule_tree("rule-foreign")
		rule_owner = rule_tree("rule-owner-main",
		                       contour_url=owner_desired)
		owner_fact_tree = rule_tree("rule-owner-fact-local",
		                            contour_url=owner_desired)
		with_local(owner_fact_tree, owner_fact, owner_desired)

		# own сильнее db-share
		own_share = rule_tree(
			"rule-own-share", worktree=True,
			share=f"{rule_owner.resolve()}\n")
		with_local(own_share, rule_fact, rule_desired)
		got = outcome(own_share, empty_state)
		check("правило own: свой факт сильнее db-share",
		      got == {"kind": "own", "url": rule_fact,
		              "desired": rule_desired, "channel": "default"},
		      str(got))

		# годный share: владелец с фактом
		share_owner_fact = rule_tree(
			"rule-share-owner-fact", worktree=True,
			share=f"{owner_fact_tree.resolve()}\n")
		got = outcome(share_owner_fact, empty_state)
		check("правило share: владелец с фактом — его фактический адрес",
		      got == {"kind": "share", "url": owner_fact,
		              "desired": rule_desired, "channel": "default",
		              "owner": str(owner_fact_tree.resolve())},
		      str(got))
		# годный share: канал берётся у владельца, а не у дерева
		owner_fact_channel = rule_tree(
			"rule-owner-fact-channel", contour_url=owner_desired,
			channel="owner-ch")
		with_local(owner_fact_channel, owner_fact, owner_desired)
		share_owner_channel = rule_tree(
			"rule-share-owner-channel", worktree=True,
			channel="wt-ch",
			share=f"{owner_fact_channel.resolve()}\n")
		got = outcome(share_owner_channel, empty_state)
		check("правило share: канал — владельца, не дерева",
		      got.get("kind") == "share"
		      and got.get("channel") == "owner-ch"
		      and got.get("url") == owner_fact, str(got))

		# годный share: владелец основное дерево без факта
		share_owner_main = rule_tree(
			"rule-share-owner-main", worktree=True,
			share=f"{rule_owner.resolve()}\n")
		got = outcome(share_owner_main, empty_state)
		check("правило share: основное дерево без факта — его желаемый адрес",
		      got == {"kind": "share", "url": owner_desired,
		              "desired": rule_desired, "channel": "default",
		              "owner": str(rule_owner.resolve())},
		      str(got))

		# владелец-ворктри без факта — отказ
		owner_worktree = rule_tree(
			"rule-owner-worktree", worktree=True,
			contour_url=owner_desired)
		share_owner_worktree = rule_tree(
			"rule-share-owner-worktree", worktree=True,
			share=f"{owner_worktree.resolve()}\n")
		got = outcome(share_owner_worktree, empty_state)
		check("правило share: владелец-ворктри без факта — отказ",
		      got["kind"] == "skip" and got["cause"] == "share-broken"
		      and got["owner"] == str(owner_worktree.resolve()),
		      str(got))

		# владелец-ворктри с фактом годен (нет цепочки, но свой факт есть)
		owner_worktree_fact = rule_tree(
			"rule-owner-worktree-fact", worktree=True,
			contour_url=owner_desired)
		with_local(owner_worktree_fact, owner_fact, owner_desired)
		share_owner_worktree_fact = rule_tree(
			"rule-share-owner-worktree-fact", worktree=True,
			share=f"{owner_worktree_fact.resolve()}\n")
		got = outcome(share_owner_worktree_fact, empty_state)
		check("правило share: владелец-ворктри с действительным фактом годен",
		      got.get("kind") == "share" and got.get("url") == owner_fact
		      and got.get("owner") == str(owner_worktree_fact.resolve()),
		      str(got))

		# битый и нечитаемый db-share — отказ независимо от дерева
		for name, worktree, files in (
			("rule-share-multiline-main", False,
			 {"share": f"{rule_owner.resolve()}\n{owner_desired}\n"}),
			("rule-share-relative-main", False, {"share": "../owner\n"}),
			("rule-share-empty-worktree", True, {"share": ""}),
			("rule-share-unreadable-main", False,
			 {"share_bytes": b"\xff\xfe\n"}),
			("rule-share-unreadable-worktree", True,
			 {"share_bytes": b"\xff\xfe\n"}),
		):
			tree = rule_tree(name, worktree=worktree, **files)
			got = outcome(tree, empty_state)
			check(f"правило db-share {name}: отказ независимо от дерева",
			      got["kind"] == "skip" and got["cause"] == "share-broken",
			      str(got))

		# ворктри без факта и без db-share — отказ
		worktree_bare = rule_tree("rule-worktree-bare", worktree=True)
		got = outcome(worktree_bare, empty_state)
		check("правило: ворктри без факта и без db-share — отказ",
		      got["kind"] == "skip" and got["cause"] == "no-stand"
		      and got["url"] == rule_desired and got["port"] == 6100,
		      str(got))

		# желаемый адрес основного дерева — только основному дереву
		main_tree = rule_tree("rule-main")
		got = outcome(main_tree, empty_state)
		check("правило: основное дерево без факта — желаемый адрес",
		      got == {"kind": "desired", "url": rule_desired,
		              "desired": rule_desired, "channel": "default"},
		      str(got))

		# отдельный проект (не-ворктри) тоже основное дерево
		separate = rule_tree("rule-separate-project",
		                     contour_url="http://127.0.0.1:6300/mcp")
		got = outcome(separate, empty_state)
		check("правило: отдельный проект без факта — свой желаемый адрес",
		      got.get("kind") == "desired"
		      and got.get("url") == "http://127.0.0.1:6300/mcp",
		      str(got))

		# чужой root: основное дерево — желаемым, ворктри с годным share —
		# адресом владельца
		main_foreign_local = rule_tree("rule-main-foreign-local")
		with_local(main_foreign_local, rule_fact, rule_desired,
		           explicit_root=foreign)
		got = outcome(main_foreign_local, empty_state)
		check("правило: чужой root в основном дереве — желаемый адрес",
		      got.get("kind") == "desired"
		      and got.get("url") == rule_desired, str(got))
		worktree_foreign_share = rule_tree(
			"rule-worktree-foreign-share", worktree=True,
			share=f"{rule_owner.resolve()}\n")
		with_local(worktree_foreign_share, rule_fact, rule_desired,
		           explicit_root=foreign)
		got = outcome(worktree_foreign_share, empty_state)
		check("правило: чужой root в ворктри с годным db-share — адрес владельца",
		      got.get("kind") == "share"
		      and got.get("url") == owner_desired
		      and got.get("owner") == str(rule_owner.resolve()),
		      str(got))

		# чужой живой порт — отказ
		worktree_port = rule_tree("rule-worktree-port", worktree=True)
		state_port = rule_state(
			"worktree-port",
			[(6100, foreign, rule_desired)])
		got = outcome(worktree_port, state_port)
		check("правило: желаемый порт занят живым чужим деревом — отказ",
		      got["kind"] == "skip" and got["cause"] == "port-foreign"
		      and got["owner"] == str(foreign.resolve()), str(got))
		own_port = rule_tree("rule-own-port", worktree=True)
		with_local(own_port, rule_fact, rule_desired)
		state_own_port = rule_state(
			"own-port", [(6101, foreign, rule_fact)])
		got = outcome(own_port, state_own_port)
		check("правило: порт своего факта занят чужим деревом — отказ",
		      got["kind"] == "skip" and got["cause"] == "port-foreign",
		      str(got))
		main_port = rule_tree("rule-main-port")
		state_main_port = rule_state(
			"main-port", [(6100, foreign, rule_desired)])
		got = outcome(main_port, state_main_port)
		check("правило: основное дерево не монтирует желаемый url чужого порта",
		      got["kind"] == "skip" and got["cause"] == "port-foreign",
		      str(got))

		# share раньше port-foreign; share с чужим local/портом владельца
		share_port = rule_tree(
			"rule-share-port", worktree=True,
			share=f"{rule_owner.resolve()}\n")
		state_share_port = rule_state(
			"share-port", [(6100, foreign, rule_desired)])
		got = outcome(share_port, state_share_port)
		check("правило: годный share раньше port-foreign своего желания",
		      got.get("kind") == "share"
		      and got.get("url") == owner_desired, str(got))

		owner_foreign = rule_tree(
			"rule-owner-foreign-local", contour_url=owner_desired)
		with_local(owner_foreign, owner_fact, owner_desired,
		           explicit_root=foreign)
		share_owner_foreign = rule_tree(
			"rule-share-owner-foreign", worktree=True,
			share=f"{owner_foreign.resolve()}\n")
		got = outcome(share_owner_foreign, empty_state)
		check("правило share: чужой local владельца — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "share-broken", str(got))
		third = rule_tree("rule-third")
		state_owner_port = rule_state(
			"owner-port",
			[(6201, third, owner_fact)])
		got = outcome(share_owner_fact, state_owner_port)
		check("правило share: порт фактического адреса владельца занят "
		      "третьим — отказ с фактическим адресом и портом",
		      got.get("kind") == "skip"
		      and got.get("cause") == "share-broken"
		      and got.get("owner") == str(third.resolve())
		      and got.get("url") == owner_fact
		      and got.get("port") == 6201, str(got))
		owner_worktree_unreadable_local = rule_tree(
			"rule-owner-worktree-unreadable-local", worktree=True,
			contour_url=owner_desired, local_bytes=b"\xff\xfe\n")
		share_owner_worktree_unreadable_local = rule_tree(
			"rule-share-owner-worktree-unreadable-local", worktree=True,
			share=f"{owner_worktree_unreadable_local.resolve()}\n")
		got = outcome(
			share_owner_worktree_unreadable_local, empty_state)
		check("правило share: нечитаемый local владельца-ворктри — отказ "
		      "с файлом и ошибкой в причине",
		      got.get("kind") == "skip"
		      and got.get("cause") == "share-broken"
		      and "contour.local.json" in (got.get("reason") or "")
		      and "не читается" in (got.get("reason") or ""), str(got))

		# share на несуществующего владельца, не проект, само дерево
		missing = rule_root / "missing-owner"
		share_missing = rule_tree(
			"rule-share-missing", worktree=True,
			share=f"{missing}\n")
		got = outcome(share_missing, empty_state)
		check("правило share: владельца нет — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "share-broken"
		      and got.get("owner") == str(missing.resolve()), str(got))
		not_project = rule_tree("rule-not-project", marker=False,
		                        contour_present=False)
		share_not_project = rule_tree(
			"rule-share-not-project", worktree=True,
			share=f"{not_project.resolve()}\n")
		got = outcome(share_not_project, empty_state)
		check("правило share: владелец не проект 1С — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "share-broken", str(got))
		share_self = rule_tree(
			"rule-share-self", worktree=True)
		(share_self / ".dsh" / "1c" / "db-share").write_text(
			f"{share_self.resolve()}\n", encoding="utf-8")
		got = outcome(share_self, empty_state)
		check("правило share: db-share на само дерево — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "share-broken"
		      and got.get("owner") == str(share_self.resolve()), str(got))

		# чужой local ворктри не мешает явному шарингу
		share_foreign_local = rule_tree(
			"rule-share-foreign-local", worktree=True,
			share=f"{owner_fact_tree.resolve()}\n")
		with_local(share_foreign_local, rule_fact, rule_desired,
		           explicit_root=foreign)
		got = outcome(share_foreign_local, empty_state)
		check("правило share: чужой local ворктри не мешает шарингу",
		      got.get("kind") == "share"
		      and got.get("url") == owner_fact, str(got))

		# foreign-факт у ворктри без share — отказ
		worktree_foreign_only = rule_tree(
			"rule-worktree-foreign-only", worktree=True)
		with_local(worktree_foreign_only, rule_fact, rule_desired,
		           explicit_root=foreign)
		got = outcome(worktree_foreign_only, empty_state)
		check("правило: чужой local ворктри без share — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "foreign-local", str(got))

		# нечитаемые contour.json / contour.local.json не дают чужого адреса
		unreadable_contour_worktree = rule_tree(
			"rule-unreadable-contour-worktree", worktree=True,
			contour_bytes=b"\xff\xfe\n")
		got = outcome(unreadable_contour_worktree, empty_state)
		check("правило: нечитаемый contour.json ворктри — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "input-unreadable"
		      and (got.get("reason") or "").count("contour.json") == 1,
		      str(got))
		unreadable_contour_main = rule_tree(
			"rule-unreadable-contour-main",
			contour_bytes=b"\xff\xfe\n")
		got = outcome(unreadable_contour_main, empty_state)
		check("правило: нечитаемый contour.json основного дерева — отказ "
		      "без молчаливого адреса по умолчанию",
		      got.get("kind") == "skip"
		      and got.get("cause") == "input-unreadable", str(got))
		unreadable_local = rule_tree(
			"rule-unreadable-local", worktree=True,
			local_bytes=b"\xff\xfe\n")
		got = outcome(unreadable_local, empty_state)
		check("правило: нечитаемый contour.local.json ворктри — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "no-stand", str(got))
		unreadable_local_main = rule_tree(
			"rule-unreadable-local-main", local_bytes=b"\xff\xfe\n")
		got = outcome(unreadable_local_main, empty_state)
		check("правило: нечитаемый local основного дерева не даёт чужого "
		      "факта — желаемый адрес",
		      got.get("kind") == "desired"
		      and got.get("url") == rule_desired, str(got))

		# явный адрес: совпавший и с чужим каналом; канал — эффективный
		explicit_main = rule_tree(
			"rule-explicit-main", channel="base2")
		got = outcome(explicit_main, empty_state, explicit=rule_desired)
		check("правило explicit: совпал по схеме, хосту, порту, пути и "
		      "каналу из contour.json; адрес получает эффективный канал",
		      got.get("kind") == "desired"
		      and got.get("url") == rule_desired + "?channel=base2"
		      and got.get("channel") == "base2", str(got))
		got = outcome(
			explicit_main, empty_state,
			explicit=rule_desired + "?channel=base2")
		check("правило explicit: query channel совпал с contour.json",
		      got.get("kind") == "desired"
		      and got.get("url") == rule_desired + "?channel=base2",
		      str(got))
		got = outcome(
			explicit_main, empty_state,
			explicit=rule_desired + "?channel=other")
		check("правило explicit: другой эффективный канал — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "explicit-channel", str(got))
		explicit_default = rule_tree("rule-explicit-default")
		got = outcome(
			explicit_default, empty_state,
			explicit=rule_desired + "?channel=default")
		check("правило explicit: отсутствующий канал считается default",
		      got.get("kind") == "desired", str(got))
		got = outcome(
			explicit_default, empty_state,
			explicit=rule_desired + "?channel=other")
		check("правило explicit: отдельного отсутствующего канала нет",
		      got.get("kind") == "skip"
		      and got.get("cause") == "explicit-channel", str(got))
		# каналы объявленных инстансов допустимы для дерева
		instance_yaml = (
			"instances:\n"
			"  inst2:\n"
			"    channel: ch2\n"
			"    connection: File=build/ib2\n"
			"    user: u\n"
			'    password: ""\n')
		explicit_instances = rule_tree(
			"rule-explicit-instances", instances=instance_yaml)
		got = outcome(
			explicit_instances, empty_state,
			explicit=rule_desired + "?channel=ch2")
		check("правило explicit: канал объявленного инстанса принят",
		      got.get("kind") == "desired"
		      and got.get("url") == rule_desired + "?channel=ch2"
		      and got.get("channel") == "ch2", str(got))
		got = outcome(
			explicit_instances, empty_state,
			explicit=rule_desired + "?channel=ch3")
		check("правило explicit: необъявленный канал — отказ",
		      got.get("kind") == "skip"
		      and got.get("cause") == "explicit-channel", str(got))
		got = outcome(
			explicit_instances, empty_state,
			explicit=rule_desired.replace(":6100", ":6199") + "?channel=ch2")
		check("правило explicit: канал инстанса не отменяет проверку "
		      "схемы/хоста/порта/пути",
		      got.get("kind") == "skip"
		      and got.get("cause") == "explicit-url", str(got))
		explicit_bad_instances = rule_tree(
			"rule-explicit-bad-instances",
			instances_bytes=b"\xff\xfe\n")
		got = outcome(
			explicit_bad_instances, empty_state,
			explicit=rule_desired + "?channel=ch2")
		check("правило explicit: нечитаемый db-instances.yaml прав на "
		      "канал не даёт",
		      got.get("kind") == "skip"
		      and got.get("cause") == "explicit-channel", str(got))
		for label, bad in (
			("схема", rule_desired.replace("http://", "https://")),
			("хост", rule_desired.replace("127.0.0.1", "127.0.0.2")),
			("порт", rule_desired.replace(":6100", ":6199")),
			("путь", rule_desired.replace("/mcp", "/other")),
		):
			got = outcome(explicit_default, empty_state, explicit=bad)
			check(f"правило explicit: другой {label} — отказ",
			      got.get("kind") == "skip"
			      and got.get("cause") == "explicit-url", str(got))
		got = outcome(
			worktree_bare, empty_state, explicit=rule_desired)
		check("правило explicit: не расширяет набор разрешённых адресов",
		      got.get("kind") == "skip"
		      and got.get("cause") == "no-stand", str(got))

	return summary()


if __name__ == "__main__":
	sys.exit(main())
