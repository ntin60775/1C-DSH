#!/usr/bin/env python3
"""Тесты ограничений поверхности Unica в скилле, документации и шаблоне.

spec: docs/plans/unica-surface-limits.md#Г1 — тексты ограничений и рецептов
spec: docs/plans/unica-surface-limits.md#Г2 — состояние ишью, очереди и индекса
spec: docs/plans/unica-surface-limits.md#Г3 — якорный тест

Запуск: python3 tests/test_unica_surface_limits.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "1c-contour" / "SKILL.md"
DOC = ROOT / "docs" / "UNICA.md"
TEMPLATE = ROOT / "templates" / "agents-section.md"
ISSUES = ROOT / "issues"

RECIPE_MARKERS = [
	("CommandModule.bsl", "not_found / logical module owner descriptor is absent"),
	("ProgressBarField", "ПолеИндикатора", "Ext/Form.xml"),
	("FormNavigationPanelGoTo", "NavigationPanelOrdinary", "Group"),
	("SubsystemsVisibility", "Ext/CommandInterface.xml"),
	("CommonCommand", "Delete File", "Configuration.xml"),
	("HorizontalStretch", "AutoMaxWidth"),
]

DOC_FORBIDDEN = (
	"unica-gate-escalations.txt",
	"CommandModule.bsl",
	"Ext/Form.xml",
	"Ext/CommandInterface.xml",
	"Configuration.xml",
)

TEMPLATE_FORBIDDEN = DOC_FORBIDDEN + (
	"CommandModule",
	"ProgressBarField",
	"SubsystemsVisibility",
	"CommonCommand",
)

ISSUE_PROJECTIONS = (
	("07-unica-commandmodule-bsl.md", "IngvarConsulting/unica/issues/3763"),
	("08-unica-command-group.md", "IngvarConsulting/unica/issues/3763"),
	("09-unica-subsystem-visibility.md", "IngvarConsulting/unica/issues/3763"),
	("10-unica-progressbar-field.md", "IngvarConsulting/unica/issues/3764"),
	("11-unica-commoncommand.md", "IngvarConsulting/unica/issues/3765"),
	("19-unica-form-group-stretch.md", "IngvarConsulting/unica/issues/3770"),
)


def section(text: str, heading: str) -> str | None:
	lines = text.splitlines()
	start = next((i for i, line in enumerate(lines) if line.strip() == heading), None)
	if start is None:
		return None
	level = len(lines[start]) - len(lines[start].lstrip("#"))
	chunk = [lines[start]]
	for line in lines[start + 1:]:
		stripped = line.lstrip()
		if stripped.startswith("#"):
			line_level = len(stripped) - len(stripped.lstrip("#"))
			if line_level <= level:
				break
		chunk.append(line)
	return "\n".join(chunk)


def recipes(section_text: str) -> list[str]:
	parts = re.split(r"(?m)^(?=\d+\.\s)", section_text)
	return [part for part in parts if re.match(r"\d+\.\s", part)]


def flat(text: str) -> str:
	return " ".join(text.split())


def main() -> int:
	for path in (SKILL, DOC, TEMPLATE):
		check(f"файл существует: {path.name}", path.is_file(), str(path))
	if not all(path.is_file() for path in (SKILL, DOC, TEMPLATE)):
		return summary()

	skill_text = SKILL.read_text(encoding="utf-8")
	doc_text = DOC.read_text(encoding="utf-8")
	template_text = TEMPLATE.read_text(encoding="utf-8")

	invariants = section(skill_text, "## Инварианты (исполняются гейтами)") or ""
	channel = ""
	for part_text in invariants.split("\n\n"):
		if "Эскалация открывает только файловые инструменты" in part_text:
			channel = part_text
			break
	check("правило эскалации называет канал", bool(channel), "")
	if channel:
		for marker in ("`write`/`edit`/`apply_patch`", "bash", "`sed -i`"):
			check(f"канал эскалации назван: {marker}", marker in channel, "")

	limits = section(skill_text, "## Ограничения поверхности Unica")
	check("раздел ограничений в скилле есть", limits is not None, "")
	if limits is not None:
		limits_flat = flat(limits)
		for marker in (
			"not_found / logical module owner descriptor is absent",
			"CommandModule.bsl",
			"ProgressBarField",
			"ПолеИндикатора",
			"FormNavigationPanelGoTo",
			"NavigationPanelOrdinary",
			"SubsystemsVisibility",
			"CommonCommand",
			"Group",
			"Ext/Form.xml",
			"Ext/CommandInterface.xml",
			"Configuration.xml",
			"Delete File",
			".dsh/1c/unica-gate-escalations.txt",
		):
			check(f"маркер раздела: {marker}", marker in limits, "")
		check("правило снять строку после правки",
		      "После правки убрать строку" in limits_flat, "")
		check("фраза о поставщике и сроке",
		      "Фикс — у поставщика Unica; контур срок не обещает." in limits_flat, "")
		check("условие снятия ограничения",
		      "Ограничение снимается после закрытия ишью Unica и повторения сценария на выпущенной версии." in limits_flat,
		      "")
		found = recipes(limits)
		check("в разделе шесть рецептов", len(found) == 6, str(len(found)))
		for number, item in enumerate(found, 1):
			check(f"рецепт {number} ссылается на эскалацию",
			      "эскалац" in item.lower(), item[:120])
			if number <= len(RECIPE_MARKERS):
				for marker in RECIPE_MARKERS[number - 1]:
					check(f"рецепт {number}: {marker}", marker in item, "")

	doc_section = section(doc_text, "### Ограничения поверхности Unica, ждущие фикса")
	check("подраздел docs есть", doc_section is not None, "")
	if doc_section is not None:
		doc_flat = flat(doc_section)
		for marker in (
			"../issues/07-unica-commandmodule-bsl.md",
			"../issues/08-unica-command-group.md",
			"../issues/09-unica-subsystem-visibility.md",
			"../issues/10-unica-progressbar-field.md",
			"../issues/11-unica-commoncommand.md",
			"../issues/19-unica-form-group-stretch.md",
			"#3763",
			"#3764",
			"#3765",
			"#3770",
		):
			check(f"ссылка docs: {marker}", marker in doc_section, "")
		check("фраза о поставщике и сроке в docs",
		      "Фикс — у поставщика Unica; контур срок не обещает." in doc_flat, "")
		for marker in DOC_FORBIDDEN:
			check(f"в docs нет рецепта: {marker}", marker not in doc_section, "")
		check("в docs нет корня «эскалац»", "эскалац" not in doc_section.lower(), "")

	template_section = section(template_text, "### Поверхность Unica")
	check("раздел шаблона есть", template_section is not None, "")
	if template_section is not None:
		check("шаблон ссылается на раздел скилла",
		      "Ограничения поверхности Unica" in template_section
		      and "1c-contour" in template_section, "")
		for marker in TEMPLATE_FORBIDDEN:
			check(f"в шаблоне нет рецепта: {marker}", marker not in template_section, "")

	for name, projection in ISSUE_PROJECTIONS:
		path = ISSUES / name
		check(f"ишью существует: {name}", path.is_file(), str(path))
		if not path.is_file():
			continue
		head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:10])
		check(f"ишью {name[:2]}: статус open", "Статус: open" in head, "")
		check(f"ишью {name[:2]}: проекция {projection}", projection in head, "")

	issues_readme = (ISSUES / "README.md").read_text(encoding="utf-8")
	queue = "\n".join(line for line in issues_readme.splitlines() if "Ждёт Unica" in line)
	check("очередь «Ждёт Unica» есть", "Ждёт Unica" in queue, "")
	for token in ("07", "08", "09", "10", "11", "#3763", "#3764", "#3765"):
		check(f"очередь: {token}", token in queue, "")
	check("строки о черновике нет", "Черновик контурной части" not in issues_readme, "")

	plans_readme = (ROOT / "docs" / "plans" / "README.md").read_text(encoding="utf-8")
	spec_text = (ROOT / "docs" / "plans" / "unica-surface-limits.md").read_text(encoding="utf-8")
	unit = re.search(r"(?m)^unit:\s*(\S+)\s*$", spec_text)
	unit_value = unit.group(1) if unit else ""
	index_section = section(plans_readme, "## Завершённые" if unit_value == "done" else "## Открытые")
	check(f"спека в индексе по unit: {unit_value}",
	      index_section is not None and "unica-surface-limits.md" in index_section, "")

	docstring = __doc__ or ""
	anchors = re.findall(r"spec: docs/plans/unica-surface-limits\.md#(\S+)", docstring)
	check("трассировка spec в docstring", len(anchors) >= 2, str(anchors))
	missing_anchors = [anchor for anchor in anchors if f"**{anchor}" not in spec_text]
	check("якоря spec есть в спеке", not missing_anchors, str(missing_anchors))

	return summary()


if __name__ == "__main__":
	sys.exit(main())
