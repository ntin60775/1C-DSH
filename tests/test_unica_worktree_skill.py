#!/usr/bin/env python3
"""Тесты скилла 1c-unica-worktree: поставка и полнота канона.

spec: docs/plans/worktree-db-url.md, Г7 — маркеры правила адреса 1c-db в
каноне скилла; tickets/worktree-db-url/05-canon-init.md, К5.1.
Запуск: python3 tests/test_unica_worktree_skill.py
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "1c-unica-worktree"


def main() -> int:
	skill_md = SKILL_DIR / "SKILL.md"
	check("SKILL.md существует", skill_md.is_file(), str(SKILL_DIR))
	if not skill_md.is_file():
		return summary()
	text = skill_md.read_text(encoding="utf-8")

	# фронтматтер под слоты ZCode — тем же линтером, что в pre-commit
	lint = subprocess.run(
		[sys.executable, str(ROOT / "scripts" / "lint_skill_frontmatter.py"), str(SKILL_DIR)],
		capture_output=True, text=True)
	check("линтер фронтматтера чист", lint.returncode == 0, lint.stdout[:300])

	# deploy.json ушёл вместе с ZCode-поставкой (юнит DSH, Т1)

	# канон не выветрился: привязка — per-call мета, env-канала нет
	for marker in (
		"_meta",                             # канал воркспейса на каждый вызов
		"pro.ingvar/unica-dsh-workspace",    # имя канала плагина
		"The host did not supply workspace context",  # диагноз ошибочного вывода
		"workspaceRootOrigin",               # канал привязки смотрят unica.view
		"structuredContent",                 # данные не в content
		"init_worktree.sh",                  # инициализация воркспейса
		"действительный факт",               # правило адреса 1c-db (Г7)
		"db-share",                          # объявленная общая база
		"только самому основному дереву",   # желаемый адрес — не ворктри
		"эффективный канал",                 # явный адрес сверяется с каналом
		'bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" <корень>',
	):
		check(f"маркер канона: {marker}", marker in text, "")

	# канон не возвращает снятый env-канал
	check("env-канала привязки нет", "ZCODE_PROJECT_DIR" not in text
	      and "UNICA_GLOBAL_ROOT" not in text, "")

	# перекрёстные ссылки: карта контура и UNICA.md ведут в скилл
	contour = (ROOT / "skills" / "1c-contour" / "SKILL.md").read_text(encoding="utf-8")
	check("1c-contour ссылается на скилл", "1c-unica-worktree" in contour, "")
	unica_doc = (ROOT / "docs" / "UNICA.md").read_text(encoding="utf-8")
	check("docs/UNICA.md ссылается на скилл", "1c-unica-worktree" in unica_doc, "")

	return summary()


if __name__ == "__main__":
	sys.exit(main())
