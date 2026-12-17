#!/usr/bin/env python3
"""Т12 «Хвосты: сообщение стартера, границы канона, индекс спек».

Цели:
  spec: tickets/e2e-client-lifecycle/T12-starter-index.md — критерии 2–3
        (границы канона `1c-db-data`, статусы индекса спек против `unit:` планов).
  invariant: канон не теряет границы применимости, найденные панелью Т11
        (проверка по базе видит и чужих клиентов; `embedded` — код-факт, не
        замер), а индекс спек не расходится с `unit:` планов: юнит,
        у которого в спеке `unit: done`, не может лежать в «Открытых».
  target (греп-носитель): базовое дерево b6d3e75 (main, Т11 принят) — в
        каноне нет границы чужих клиентов базы и оговорки `embedded`, индекс
        показывает «Т1–Т9 приняты; Т10», «Т1, Т3 приняты; дальше Т2…»,
        «Т1–Т5 приняты; дальше Т6–Т10»: краснота снята прогоном на базе —
        8 провалов из 12.

Критерий 4 тикета (линтер фронтматтера) отдельной проверки не заводит:
носитель — `tests/test_canon_release.py` (тот же линтер, глобальный прогон).

Запуск: python3 tests/test_ops_truth.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "1c-db-data" / "SKILL.md"
INDEX = ROOT / "docs" / "plans" / "README.md"
PLANS = ROOT / "docs" / "plans"
KILL_HEAD = "**Гашение — короткими командами с перепроверкой.**"
WARMUP_HEAD = "- **Прогрев обязателен"

# Прошлые срезы индекса: были в базовом дереве, не должны вернуться и в
# перефразированном виде (регулярка — «Т1–Т9 приняты; дальше/далее …»).
INDEX_STALE = (
	"Т1–Т9 приняты; Т10",
	"Т1, Т3 приняты; дальше Т2",
	"Т1–Т5 приняты; дальше Т6–Т10",
	"T1 слит 13.11, приёмка у оператора",
)
STALE_RE = re.compile(r"Т1[–-]Т\d+ приняты[;,]?\s+(?:дальше|далее)")
UPDATED_RE = re.compile(r"(?m)^updated:\s*(\d{4}-\d{2}-\d{2})\s*$")


def flat(text: str) -> str:
	"""Текст одной строкой: канон переносит фразы по ширине колонки."""
	return " ".join(text.split())


def paragraph(text: str, head: str) -> str:
	"""Абзац до пустой строки ("" — абзаца нет)."""
	start = text.find(head)
	if start < 0:
		return ""
	end = text.find("\n\n", start + len(head))
	return flat(text[start:] if end < 0 else text[start:end])


def bullet(text: str, head: str) -> str:
	"""Один пункт списка: от head до следующего «- **» ("" — пункта нет)."""
	start = text.find(head)
	if start < 0:
		return ""
	end = text.find("\n- **", start + len(head))
	return flat(text[start:] if end < 0 else text[start:end])


def part(text: str, head: str, stop: str) -> str:
	"""Кусок документа между двумя заголовками ("" — заголовка нет)."""
	start = text.find(head)
	if start < 0:
		return ""
	end = text.find(stop, start + len(head))
	return text[start:] if end < 0 else text[start:end]


def unit_of(path: Path) -> str:
	"""Значение поля `unit:` из frontmatter спеки ("" — поля нет)."""
	if not path.is_file():
		return ""
	found = re.search(r"(?m)^unit:\s*(\S+)\s*$", path.read_text(encoding="utf-8"))
	return found.group(1) if found else ""


def main() -> int:
	text = SKILL.read_text(encoding="utf-8") if SKILL.is_file() else ""
	kill_block = paragraph(text, KILL_HEAD)
	warm_block = bullet(text, WARMUP_HEAD)

	# ── критерий 2: границы канона после Т11/панели Т12
	check("2: правило гашения есть", bool(kill_block), str(SKILL))
	check("2: проверка называет класс — клиентов базы, включая чужих",
	      "клиентов базы" in kill_block and "мимо стартера" in kill_block,
	      kill_block[-400:])
	check("2: граница `--stop --base` на общей базе названа",
	      "--stop --base" in kill_block and "гасит всех" in kill_block,
	      kill_block[-400:])
	check("2: абзац прогрева есть", bool(warm_block), str(SKILL))
	check("2: embedded — код-факт с границей «не проверено»",
	      "embedded" in warm_block and "пробы Windows" in warm_block
	      and "не проверено" in warm_block, warm_block[-400:])

	# ── критерий 3: индекс спек сведён с `unit:` планов, без заморозки срезов
	index = INDEX.read_text(encoding="utf-8") if INDEX.is_file() else ""
	index_flat = flat(index)
	check("3: индекс спек есть", bool(index), str(INDEX))
	found = UPDATED_RE.search(index)
	check("3: updated не раньше 2026-11-16",
	      bool(found) and found.group(1) >= "2026-11-16", str(found and found.group(1)))
	stale = [s for s in INDEX_STALE if s in index_flat]
	if STALE_RE.search(index_flat):
		stale.append("Т1–ТN приняты; дальше/далее …")
	check("3: прошлых срезов в индексе нет", not stale,
	      "осталось: " + "; ".join(stale))

	closed = part(index, "## Завершённые", "\n## ")
	opened = part(index, "## Открытые", "\n## ")
	dsh_done = unit_of(PLANS / "dsh-contour.md") == "done"
	check("3: dsh-contour — в «Завершённых» (unit: done)",
	      dsh_done and "dsh-contour.md" in closed
	      and "dsh-contour.md" not in opened,
	      f"unit: done={dsh_done}")
	epf_done = unit_of(PLANS / "external-epf-loop.md") == "done"
	check("3: external-epf-loop — в «Завершённых» (unit: done)",
	      epf_done and "external-epf-loop.md" in closed
	      and "external-epf-loop.md" not in opened,
	      f"unit: done={epf_done}")
	suite_closed = unit_of(PLANS / "e2e-client-lifecycle.md") == "done"
	in_closed = "e2e-client-lifecycle.md" in closed
	check("3: #56 в секции по unit (unit: done — «Завершённые»)",
	      (suite_closed and in_closed) or (not suite_closed and not in_closed),
	      f"unit: done={suite_closed}, индекс закрыт={in_closed}")
	open_done = [
		path.name for path in sorted(PLANS.glob("*.md"))
		if path.name != "README.md" and unit_of(path) == "done"
		and path.name in opened
	]
	check("3: закрытые юниты не в «Открытых»", not open_done,
	      "в «Открытых»: " + ", ".join(open_done))

	return summary()


if __name__ == "__main__":
	sys.exit(main())
