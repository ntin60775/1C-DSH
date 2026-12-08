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

Фикстуры — временный git-репозиторий с основным деревом и настоящим
`git worktree`; ожидаемые пути берутся из раскладки фикстуры, не из кода
скрипта. Запуск: python3 tests/test_init_worktree.py
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "init_worktree.sh"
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


def run_init(worktree: Path, *args: str) -> subprocess.CompletedProcess:
	return subprocess.run(
		["bash", str(SCRIPT), str(worktree), *args],
		capture_output=True, text=True, cwd=str(worktree.parent),
		env=script_env())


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


def main() -> int:
	with tempfile.TemporaryDirectory(prefix="init-worktree-") as tmp:
		base = Path(tmp).resolve()
		case_file_base(base)
		case_srvr(base)
		case_external_file(base)
		case_quoted_comment(base)
		case_blank_comment_context(base)
		case_lowercase_file(base)
		case_existing_marker(base)
		case_empty_share(base)
		case_outside_v8project(base)
		case_outside_profile(base)
		case_share_base(base)
	return summary()


if __name__ == "__main__":
	sys.exit(main())