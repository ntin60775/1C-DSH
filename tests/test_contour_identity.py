#!/usr/bin/env python3
"""Идентификатор поставки контура: коммит, а не статичная версия.

Запуск: python3 tests/test_contour_identity.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BOOTSTRAP = ROOT / "skills" / "1c-project-bootstrap" / "SKILL.md"
INSTALL = ROOT / "docs" / "dsh-install.md"


def flat(path: Path) -> str:
	return " ".join(path.read_text(encoding="utf-8").split()) if path.is_file() else ""


def main() -> int:
	bootstrap = flat(BOOTSTRAP)
	check("формат носителя: коммит контура, не версия",
	      "dsh-1c-contour <коммит>" in bootstrap
	      and "dsh-1c-contour <версия>" not in bootstrap, str(BOOTSTRAP))
	check("коммит контура назван sha чекаута",
	      "rev-parse --short HEAD" in bootstrap and "dsh_1c_head" in bootstrap,
	      str(BOOTSTRAP))

	install = flat(INSTALL)
	check("ид поставки — коммит, а не package.json version",
	      "Идентификатор поставки — коммит чекаута контура" in install
	      and "rev-parse --short HEAD" in install, str(INSTALL))
	check("contour_version — снимок перевода, не текущая поставка",
	      "`contour_version` фиксирует версию на момент перевода" in install,
	      str(INSTALL))
	check("памятка по тегам: только внешняя поставка",
	      "Теги и SemVer — только для внешней поставки" in install
	      and "тег `vX.Y.Z` на tip `main`" in install, str(INSTALL))
	check("SemVer без реестра версий и гейта выпуска",
	      "MINOR — новая поверхность, PATCH — исправление, MAJOR — снятие"
	      in install and "Реестра версий и гейта выпуска нет" in install,
	      str(INSTALL))
	return summary()


if __name__ == "__main__":
	sys.exit(main())
