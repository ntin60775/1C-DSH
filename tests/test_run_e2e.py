#!/usr/bin/env python3
"""Тесты run_e2e.sh --instance и адреса 1c-db.

target: мультистенд #37 — fail-loud без конфига и на чужом инстансе
(тихий фолбэк на main увёл бы свип в чужую базу), приоритет
флаг > env > поле профиля, свип получает --url с ?channel=, фактический
url из contour.local.json (drift Т6).

spec: docs/plans/worktree-db-url.md, Г2 — адрес 1c-db разрешается одним
правилом дерева (`contour_paths.resolve_db`): ворктри без действительного
факта и без годного db-share — exit 2 до pytest и свипа, сообщение
называет realpath корня и исполнимую команду подъёма; ворктри с db-share
получает адрес владельца, свой факт сильнее шаринга; основное дерево без
факта идёт желаемым адресом при свободном/своём порте; в моно-режиме свип
получает разрешённый адрес; отказ адреса у свипа (exit 4) — красный прогон,
а не WARN.

Скрипт вызывается из фейкового пакета (run_e2e.sh + contour_paths.py +
свип-заглушка рядом), корень проекта — каталог вызова: модель DSH
($DSH_1C_ROOT/scripts, проект не вендорит скрипты). Полный pytest-прогон
не нужен: TESTPILOT_PYTHON указывает на обёртку (import pytest → 0,
-m pytest → 0, остальное — настоящий python3, чтобы heredoc'ы скрипта
исполнились), а свип — заглушка рядом со скриптом (SWEEP резолвится от
каталога скрипта) и записывает полученный --url.
Запуск: python3 tests/test_run_e2e.py
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, script_env, summary  # noqa: E402
from test_e2e_sweep import FakeProxy  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
RUN = REPO / "scripts" / "run_e2e.sh"

INSTANCES = (
	"instances:\n"
	"  inst2:\n"
	"    channel: ch2\n"
	"    connection: File=build/ib2\n"
	"    user: u\n"
	'    password: ""\n'
	"    display: 98\n"
	"    publish_port: 6011\n"
	"  second:\n"
	"    connection: File=build/ib3\n"
	"    user: u\n"
	'    password: ""\n'
)


def make_proj(root: Path, *, instances=None, profile_instance=False, drift=False,
              worktree=False, contour_url="http://127.0.0.1:6999/mcp",
              channel=None, contour_bytes=None, local=None, local_bytes=None,
              share=None, share_bytes=None, real_sweep=False):
	(root / ".dsh" / "1c").mkdir(parents=True, exist_ok=True)
	(root / ".dsh" / "1c" / "testpilot").mkdir(parents=True, exist_ok=True)
	(root / "v8project.yaml").write_text("infobases:\n  origin:\n", encoding="utf-8")
	contour_path = root / ".dsh" / "1c" / "contour.json"
	if contour_bytes is not None:
		contour_path.write_bytes(contour_bytes)
	else:
		data = {"1c_db": {"url": contour_url}}
		if channel is not None:
			data["1c_db"]["channel"] = channel
		contour_path.write_text(json.dumps(data), encoding="utf-8")
	if local_bytes is not None:
		(root / ".dsh" / "1c" / "contour.local.json").write_bytes(local_bytes)
	elif local is not None or drift:
		layer = local if local is not None else {
			"url": "http://127.0.0.1:6998/mcp",
			"desired_url": contour_url,
			"root": str(root.resolve()),
		}
		(root / ".dsh" / "1c" / "contour.local.json").write_text(
			json.dumps({"1c_db": layer}), encoding="utf-8")
	if share is not None or share_bytes is not None:
		path = root / ".dsh" / "1c" / "db-share"
		if share_bytes is not None:
			path.write_bytes(share_bytes)
		else:
			path.write_text(share, encoding="utf-8")
	if worktree:
		(root / ".git").write_text("gitdir: /nonexistent\n", encoding="utf-8")
	(root / "tests" / "e2e").mkdir(parents=True, exist_ok=True)
	block = "    base: build/ib\n    password: p\n    desktop: isolated\n"
	if profile_instance:
		block += "    instance: inst2\n"
	(root / ".dsh" / "1c" / "testpilot" / "profiles.yaml").write_text(
		"profiles:\n  main:\n" + block, encoding="utf-8")
	if instances is not None:
		(root / ".dsh" / "1c" / "db-instances.yaml").write_text(instances, encoding="utf-8")
	# фейковый пакет контура: скрипт + общий модуль раскладок рядом
	sdir = root / ".pkg" / "scripts"
	sdir.mkdir(parents=True, exist_ok=True)
	shutil.copy(RUN, sdir / "run_e2e.sh")
	shutil.copy(REPO / "scripts" / "contour_paths.py", sdir / "contour_paths.py")
	if real_sweep:
		shutil.copy(REPO / "scripts" / "e2e_sweep.py", sdir / "e2e_sweep.py")
	else:
		# свип-заглушка: запоминает переданный --url, отчёт machine-readable;
		# FAKE_SWEEP_RC=4 моделирует отказ адреса у свипа
		(sdir / "e2e_sweep.py").write_text(
			"import os, sys, pathlib\n"
			"args = sys.argv\n"
			"u = args[args.index('--url') + 1] if '--url' in args else ''\n"
			"d = pathlib.Path(args[1]) / 'test-results'\n"
			"d.mkdir(parents=True, exist_ok=True)\n"
			"(d / 'sweep-url.txt').write_text(u, encoding='utf-8')\n"
			"with (d / 'sweep-urls.txt').open('a', encoding='utf-8') as f: f.write(u + '\\n')\n"
			"rc = int(os.environ.get('FAKE_SWEEP_RC', '0'))\n"
			"if rc == 4:\n"
			"    sys.stderr.write('✗ адрес 1c-db не разрешён: fake\\n')\n"
			"elif rc == 0:\n"
			"    print('{\"found_before\": 0, \"deleted\": 0, \"found_after\": 0}')\n"
			"sys.exit(rc)\n",
			encoding="utf-8")
	# обёртка python: import pytest и прогон фиктивны, heredoc'ы — настоящий python3
	py = root / "fakepy"
	py.write_text(
		"#!/bin/sh\n"
		'if [ "$1" = "-c" ] || { [ "$1" = "-m" ] && [ "$2" = "pytest" ]; }; then\n'
		"	exit 0\n"
		"fi\n"
		'exec python3 "$@"\n', encoding="utf-8")
	py.chmod(py.stat().st_mode | 0o755)
	return py


def run(root: Path, py: Path, *args: str, env_extra=None):
	env = script_env(TESTPILOT_PYTHON=str(py), **(env_extra or {}))
	if "DSH_1C_STATE_DIR" not in (env_extra or {}):
		env["DSH_1C_STATE_DIR"] = str(root.parent / "state-empty")
	if "ONEC_DB_URL" not in (env_extra or {}):
		env.pop("ONEC_DB_URL", None)
	return subprocess.run(
		["bash", str(root / ".pkg" / "scripts" / "run_e2e.sh"), *args],
		capture_output=True, text=True, cwd=str(root),
		env=env, timeout=120)


def swept(root: Path) -> str:
	f = root / "test-results" / "sweep-url.txt"
	return f.read_text(encoding="utf-8") if f.is_file() else ""


def refusal_ok(r, root: Path):
	"""Отказ адреса run_e2e: exit 2, корень и команда подъёма, свип не стартовал."""
	root_real = str(root.resolve())
	command = ('bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" '
	           + shlex.quote(root_real))
	return (r.returncode == 2 and root_real in r.stderr and command in r.stderr
	        and "E2E_SUMMARY_JSON" not in r.stdout and swept(root) == ""
	        and not (root / "test-results").exists())


def main() -> int:
	with tempfile.TemporaryDirectory() as tmp:
		base = Path(tmp)

		# моно (без инстанса вообще): свип получает разрешённый адрес
		proj = base / "mono"
		py = make_proj(proj)
		r = run(proj, py, "main", "tests/e2e")
		check("моно: прогон зелёный", r.returncode == 0, (r.stdout + r.stderr)[:300])
		check("моно: свип получил разрешённый адрес",
		      swept(proj) == "http://127.0.0.1:6999/mcp?channel=default", swept(proj))
		check("моно: сводка печатается", "E2E_SUMMARY_JSON" in r.stdout, r.stdout[-200:])

		# моно с переехавшим портом: свип идёт в фактический адрес
		proj = base / "mono-drift"
		py = make_proj(proj, drift=True)
		r = run(proj, py, "main", "tests/e2e")
		check("моно с переездом порта: свип в фактическом адресе",
		      r.returncode == 0
		      and swept(proj) == "http://127.0.0.1:6998/mcp?channel=default",
		      f"{swept(proj)!r} {(r.stdout + r.stderr)[:300]}")

		# spec: agent-display-sandbox T2 — критерий 1 (run_e2e exit 2)
		# T2: профиль без desktop: isolated останавливает прогон до pytest
		proj = base / "visible-profile"
		py = make_proj(proj)
		(proj / ".dsh" / "1c" / "testpilot" / "profiles.yaml").write_text(
			"profiles:\n  main:\n    base: build/ib\n    password: p\n",
			encoding="utf-8")
		r = run(proj, py, "main", "tests/e2e")
		check("T2: профиль без desktop — exit 2 до pytest",
		      r.returncode == 2
		      and all(part in (r.stdout + r.stderr)
		              for part in ("desktop", "main", "profiles.yaml")),
		      (r.stdout + r.stderr)[:400])
		check("T2: прогон не стартовал (нет сводки)",
		      "E2E_SUMMARY_JSON" not in r.stdout, r.stdout[-200:])

		# флаг --instance: свип уходит в канал инстанса
		proj = base / "flag"
		py = make_proj(proj, instances=INSTANCES)
		r = run(proj, py, "--instance", "inst2", "main", "tests/e2e")
		check("флаг: прогон зелёный", r.returncode == 0, (r.stdout + r.stderr)[:300])
		check("флаг: свип в канале инстанса",
		      swept(proj) == "http://127.0.0.1:6999/mcp?channel=ch2", swept(proj))
		check("флаг: канал назван в выводе",
		      "канал ch2" in r.stderr, r.stderr[:300])

		# поле instance профиля; флаг перекрывает профиль
		proj = base / "profile"
		py = make_proj(proj, instances=INSTANCES, profile_instance=True)
		r = run(proj, py, "main", "tests/e2e")
		check("профиль: свип в канале из поля instance",
		      swept(proj) == "http://127.0.0.1:6999/mcp?channel=ch2", swept(proj))
		r = run(proj, py, "--instance", "second", "main", "tests/e2e")
		check("флаг перекрывает поле профиля",
		      swept(proj) == "http://127.0.0.1:6999/mcp?channel=second", swept(proj))

		# env E2E_INSTANCE; фактический url — из local (drift Т6)
		proj = base / "envdrift"
		py = make_proj(proj, instances=INSTANCES, drift=True)
		r = run(proj, py, "main", "tests/e2e", env_extra={"E2E_INSTANCE": "second"})
		check("env: инстанс из E2E_INSTANCE",
		      swept(proj) == "http://127.0.0.1:6998/mcp?channel=second", swept(proj))
		check("drift: фактический порт из local-слоя", "6998" in swept(proj), swept(proj))

		# ── Г2: ворктри без действительного факта и без db-share ──
		proj = base / "wt-bare"
		py = make_proj(proj, worktree=True)
		r = run(proj, py, "main", "tests/e2e")
		check("ворктри без факта и db-share: exit 2 до pytest и свипа",
		      refusal_ok(r, proj), (r.stdout + r.stderr)[:500])
		check("ворктри без факта: сообщение называет причину",
		      "без своего стенда" in r.stderr, r.stderr[:500])

		# ворктри с годным db-share: адрес и канал владельца
		owner = base / "owner-share"
		make_proj(owner, contour_url="http://127.0.0.1:6101/mcp", channel="owner-ch")
		proj = base / "wt-share"
		py = make_proj(proj, worktree=True, channel="wt-ch",
		               share=str(owner.resolve()) + "\n")
		r = run(proj, py, "main", "tests/e2e")
		check("ворктри с годным db-share: прогон зелёный",
		      r.returncode == 0, (r.stdout + r.stderr)[:300])
		check("ворктри с годным db-share: свип в канале владельца",
		      swept(proj) == "http://127.0.0.1:6101/mcp?channel=owner-ch",
		      swept(proj))

		# канал инстанса заменяет query-канал базового адреса, а не дублирует
		proj = base / "instance-url-channel"
		py = make_proj(proj, instances=INSTANCES,
		               contour_url="http://127.0.0.1:6999/mcp?channel=old")
		r = run(proj, py, "--instance", "inst2", "main", "tests/e2e")
		check("канал инстанса заменяет query-канал адреса",
		      r.returncode == 0
		      and swept(proj) == "http://127.0.0.1:6999/mcp?channel=ch2"
		      and swept(proj).count("channel=") == 1,
		      f"{swept(proj)!r} {(r.stdout + r.stderr)[:300]}")

		# владелец db-share — ворктри без факта: отказ
		owner_wt = base / "owner-worktree"
		make_proj(owner_wt, worktree=True)
		proj = base / "wt-share-broken"
		py = make_proj(proj, worktree=True,
		               share=str(owner_wt.resolve()) + "\n")
		r = run(proj, py, "main", "tests/e2e")
		check("владелец-ворктри без факта: exit 2, свип не стартовал",
		      refusal_ok(r, proj) and str(owner_wt.resolve()) in r.stderr,
		      (r.stdout + r.stderr)[:500])

		# свой факт и db-share одновременно: свой факт сильнее
		proj = base / "wt-own-share"
		py = make_proj(proj, worktree=True, drift=True,
		               share=str(owner.resolve()) + "\n")
		r = run(proj, py, "main", "tests/e2e")
		check("свой факт и db-share: побеждает свой факт",
		      r.returncode == 0
		      and swept(proj) == "http://127.0.0.1:6998/mcp?channel=default",
		      f"{swept(proj)!r} {(r.stdout + r.stderr)[:300]}")

		# exit 4 свипа — красный прогон, не WARN
		proj = base / "sweep-refuse"
		py = make_proj(proj)
		r = run(proj, py, "main", "tests/e2e",
		        env_extra={"FAKE_SWEEP_RC": "4"})
		check("exit 4 свипа: красный прогон, не WARN",
		      r.returncode == 3
		      and "WARN: постпроверка" not in r.stderr
		      and "адрес 1c-db для постпроверки не разрешён" in r.stderr,
		      f"rc={r.returncode} {(r.stdout + r.stderr)[:500]}")

		# связка с настоящим свипом: --instance с каналом объявленного
		# инстанса доходит до прокси в этом канале
		with FakeProxy() as srv:
			threading.Thread(target=srv.serve_forever, daemon=True).start()
			url = f"http://127.0.0.1:{srv.server_address[1]}/mcp"
			srv.cleaned = True
			proj = base / "link-real-sweep"
			py = make_proj(proj, instances=INSTANCES, contour_url=url,
			               real_sweep=True)
			r = run(proj, py, "--instance", "inst2", "main", "tests/e2e")
			check("связка с настоящим свипом: --instance прошёл",
			      r.returncode == 0, (r.stdout + r.stderr)[:600])
			check("связка с настоящим свипом: запросы в канал инстанса",
			      any("channel=ch2" in p for p in srv.paths),
			      str(srv.paths[:5]))

		# Т1: чужой root факта в ворктри без share — отказ
		other = base / "other-tree"
		other.mkdir()
		proj = base / "foreign"
		py = make_proj(proj, instances=INSTANCES, worktree=True)
		(proj / ".dsh" / "1c" / "contour.local.json").write_text(json.dumps({
			"1c_db": {"url": "http://127.0.0.1:6998/mcp",
			          "desired_url": "http://127.0.0.1:6999/mcp",
			          "root": str(other.resolve())}}), encoding="utf-8")
		r = run(proj, py, "--instance", "second", "main", "tests/e2e")
		check("чужой root в local ворктри: exit 2, свип не стартовал",
		      refusal_ok(r, proj) and str(other.resolve()) in r.stderr,
		      (r.stdout + r.stderr)[:500])

		# чужой root в основном дереве: факт недействителен, идёт желаемый
		proj = base / "foreign-main"
		py = make_proj(proj)
		(proj / ".dsh" / "1c" / "contour.local.json").write_text(json.dumps({
			"1c_db": {"url": "http://127.0.0.1:6998/mcp",
			          "desired_url": "http://127.0.0.1:6999/mcp",
			          "root": str(other.resolve())}}), encoding="utf-8")
		r = run(proj, py, "main", "tests/e2e")
		check("чужой root в основном дереве: желаемый адрес",
		      r.returncode == 0
		      and swept(proj) == "http://127.0.0.1:6999/mcp?channel=default",
		      f"{swept(proj)!r} {(r.stdout + r.stderr)[:300]}")

		# Т1: порт факта держит живое чужое дерево (реестр) — отказ
		state = base / "state"
		(state / "proxies").mkdir(parents=True)
		proj = base / "portforeign"
		py = make_proj(proj, instances=INSTANCES, drift=True)
		(state / "proxies" / "6998.json").write_text(json.dumps({
			"root": str(other.resolve()), "treeKey": "deadbeef",
			"pid": os.getpid(), "url": "http://127.0.0.1:6998/mcp"}),
			encoding="utf-8")
		r = run(proj, py, "--instance", "second", "main", "tests/e2e",
		        env_extra={"DSH_1C_STATE_DIR": str(state)})
		check("порт факта занят чужим деревом: exit 2, свип не стартовал",
		      refusal_ok(r, proj) and str(other.resolve()) in r.stderr,
		      (r.stdout + r.stderr)[:500])

		# нечитаемые входы — отказ до pytest и свипа
		for name, kwargs in (
			("wt-bad-contour", {"worktree": True, "contour_bytes": b"\xff\xfe\n"}),
			("main-bad-contour", {"contour_bytes": b"\xff\xfe\n"}),
			("wt-bad-local", {"worktree": True, "local_bytes": b"\xff\xfe\n"}),
			("main-bad-share", {"share_bytes": b"\xff\xfe\n"}),
		):
			proj = base / name
			py = make_proj(proj, **kwargs)
			r = run(proj, py, "main", "tests/e2e")
			check(f"нечитаемый вход ({name}): exit 2, свип не стартовал",
			      refusal_ok(r, proj), (r.stdout + r.stderr)[:500])

		# fail-loud: профиль несёт instance, конфига нет — exit 2 до прогона
		proj = base / "nofile"
		py = make_proj(proj, profile_instance=True)
		r = run(proj, py, "main", "tests/e2e")
		check("нет конфига: exit 2 и ленивый инит",
		      r.returncode == 2 and "ленивый инит" in r.stderr, (r.stdout + r.stderr)[:300])

		# fail-loud: инстанса нет в файле
		proj = base / "ghost"
		py = make_proj(proj, instances=INSTANCES)
		r = run(proj, py, "--instance", "ghost", "main", "tests/e2e")
		check("чужой инстанс: exit 2 без фолбэка",
		      r.returncode == 2 and "фолбэка на main нет" in r.stderr,
		      (r.stdout + r.stderr)[:300])

		# fail-loud: канал вне набора (тулкит уведёт в default)
		proj = base / "badchan"
		py = make_proj(proj, instances="instances:\n  b2:\n    channel: два\n"
		                                 "    connection: File=x\n    user: u\n"
		                                 '    password: ""\n')
		r = run(proj, py, "--instance", "b2", "main", "tests/e2e")
		check("канал кириллицей: exit 2",
		      r.returncode == 2 and "default" in r.stderr, (r.stdout + r.stderr)[:300])

		# использование без профиля (аргумент опущен) не ломается флагом
		proj = base / "bare"
		py = make_proj(proj, instances=INSTANCES)
		r = run(proj, py, "--instance=inst2")
		check("--instance=X без позиционных: зелёный, канал инстанса",
		      r.returncode == 0 and swept(proj) == "http://127.0.0.1:6999/mcp?channel=ch2",
		      (r.stdout + r.stderr)[:300])

		# T5: второй инстанс/канал — свип в оба, оба адреса в выводе
		proj = base / "two-channels"
		py = make_proj(proj, instances=INSTANCES)
		r = run(proj, py, "--instance", "inst2", "--instance2", "second", "main", "tests/e2e")
		out = r.stdout + r.stderr
		check("T5: два инстанса — прогон зелёный", r.returncode == 0, out[:500])
		check("T5: оба канала названы", "инстанс inst2" in out and "инстанс second" in out, out[:600])
		check("T5: E2E_CHANNELS_JSON содержит оба адреса",
		      "E2E_CHANNELS_JSON" in out and "channel=ch2" in out and "channel=second" in out, out[:600])
		urls = (proj / "test-results" / "sweep-urls.txt").read_text(encoding="utf-8").split()
		check("T5: свип прошёл в оба канала",
		      any("channel=ch2" in u for u in urls) and any("channel=second" in u for u in urls), str(urls))
		check("T5: второй отчёт свипа создан", (proj / "test-results" / "e2e-sweep2.json").is_file(), "")

		proj = base / "second-missing"
		py = make_proj(proj, instances=INSTANCES)
		r = run(proj, py, "--instance2", "nope", "main", "tests/e2e")
		check("T5: неизвестный --instance2 — exit 2", r.returncode == 2, (r.stdout + r.stderr)[:400])

		return summary()


if __name__ == "__main__":
	sys.exit(main())
