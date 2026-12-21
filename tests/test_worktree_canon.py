#!/usr/bin/env python3
"""Канон адреса 1c-db: скиллы и справка называют правило дерева.

spec: docs/plans/worktree-db-url.md, Г7 — `skills/1c-db-data/SKILL.md`
`skills/1c-unica-worktree/SKILL.md`, `skills/1c-test-contour/SKILL.md` и
`docs/reference/contour-components.md` называют правило Г1: свой
действительный факт или объявленный `db-share`; основное дерево как
источник — только самому основному дереву; явный адрес проверяется вместе
с каналом; отказ называет исполнимую команду подъёма.
tickets/worktree-db-url/05-canon-init.md, К5.1.
invariant: в четырёх файлах нет безусловного совета читать `1c_db.url` из
`contour.json`, а слова правила и команда подъёма присутствуют.
target: базовый коммит 4e0c128 — REST-раздел `1c-db-data` называет порт из
`1c_db.url` в `contour.json` или `contour.local.json`, правило Г1 и команда
подъёма не названы — тест красный.
Запуск: python3 tests/test_worktree_canon.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

CANON_FILES = (
	("1c-db-data", "skills/1c-db-data/SKILL.md"),
	("1c-unica-worktree", "skills/1c-unica-worktree/SKILL.md"),
	("1c-test-contour", "skills/1c-test-contour/SKILL.md"),
	("contour-components", "docs/reference/contour-components.md"),
)
COMMAND = 'bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" <корень>'
OLD_UNCONDITIONAL = (
	"`1c_db.url` в `contour.json` или `contour.local.json`",
	"Адрес сервера `1c-db` — из `.dsh/1c/contour.json`",
)


def flat(text: str) -> str:
	"""Текст одной строкой: канон переносит фразы по ширине колонки."""
	return " ".join(text.split())


def section(text: str, head: str) -> str:
	"""Раздел до следующего заголовка второго уровня ("" — раздела нет)."""
	start = text.find(head)
	if start < 0:
		return ""
	end = text.find("\n## ", start + len(head))
	return text[start:] if end < 0 else text[start:end]


def main() -> int:
	for name, relative in CANON_FILES:
		path = ROOT / relative
		check(f"{name}: файл есть", path.is_file(), str(path))
		if not path.is_file():
			continue
		raw = path.read_text(encoding="utf-8")
		text = flat(raw)
		lower = text.lower()
		for marker in (
			"действительный факт",
			"годный `db-share`",
			"только самому основному дереву",
			"явный адрес",
			"эффективный канал",
		):
			check(f"{name}: слова правила Г1 — {marker}", marker in lower, "")
		check(f"{name}: исполнимая команда подъёма", COMMAND in text,
		      text[:300])
		for old in OLD_UNCONDITIONAL:
			check(f"{name}: снят безусловный совет адреса", old not in text,
			      old)

	db_data = (ROOT / "skills" / "1c-db-data" / "SKILL.md") \
		.read_text(encoding="utf-8")
	rest = flat(section(db_data, "## REST-fallback"))
	check("1c-db-data: REST-раздел есть", bool(rest), str(ROOT))
	for marker in ("действительный факт", "db-share",
	               "только самому основному дереву", "канал"):
		check(f"1c-db-data REST: правило — {marker}",
		      marker in rest.lower(), rest[:300])
	check("1c-db-data REST: команда подъёма", COMMAND in rest,
	      rest[:300])
	check("1c-db-data REST: нет старого совета читать 1c_db.url",
	      OLD_UNCONDITIONAL[0] not in rest
	      and "Порт — фактический: из" not in rest, rest[:400])

	return summary()


if __name__ == "__main__":
	sys.exit(main())
