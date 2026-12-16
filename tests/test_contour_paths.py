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

	return summary()


if __name__ == "__main__":
	sys.exit(main())
