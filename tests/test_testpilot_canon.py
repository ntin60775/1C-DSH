#!/usr/bin/env python3
"""Канон testpilot: одна команда прогона pytest и один интерпретатор.

Цели (правило качества — .agents/skills/testing/references/quality-rule.md):
  spec: docs/plans/worktree-test-python.md — Г7 «Канон и документация»:
        pytest — только через run_e2e.sh; исполнимых примеров прямого
        pytest и жёсткого пути venv как единственного способа нет;
        интерпретатор берётся правилом выбора; MCP-запись 1c-testpilot и
        pytest используют один интерпретатор; ключ 1c.testpilot.python —
        в JSON-форме, doctor проверяет его, шаблон показывает ключ пустым,
        секция AGENTS.md закрепляет команду прогона.
        tickets/worktree-test-python/04-canon-single-runner.md — К4.1.

Краснота на базовом коммите cbce4df: в 1c-unica-worktree нет run_e2e.sh,
в 1c-project-bootstrap — ключа, JSON-формы и проверки doctor и стоит
прямой pytest, в 1c-testpilot — прямая передача pytest, в документации нет
правила выбора, в шаблоне contour.json нет ключа, в секции AGENTS.md нет
команды прогона, в workflow и навыках — жёсткий путь venv.
Запуск: python3 tests/test_testpilot_canon.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

SKILL_CONTOUR = "skills/1c-test-contour/SKILL.md"
SKILL_WORKTREE = "skills/1c-unica-worktree/SKILL.md"
SKILL_BOOTSTRAP = "skills/1c-project-bootstrap/SKILL.md"
SKILL_TESTPILOT = "skills/1c-testpilot/SKILL.md"
WF_AUTHOR = "workflows/1c-e2e-author.dwf.ts"
WF_RUN = "workflows/1c-e2e-run.dwf.ts"
AGENTS = "templates/agents-section.md"
CONTOUR_TEMPLATE = "templates/contour.json"
DOC_INSTALL = "docs/dsh-install.md"
DOC_COMPONENTS = "docs/reference/contour-components.md"

CARRIERS = (
	SKILL_CONTOUR, SKILL_WORKTREE, SKILL_BOOTSTRAP, SKILL_TESTPILOT,
	WF_AUTHOR, WF_RUN, AGENTS, CONTOUR_TEMPLATE, DOC_INSTALL, DOC_COMPONENTS,
)

# Исполнимая строка прямого запуска pytest и жёсткий путь venv testpilot
# как способ запуска. Запрет в прозе пишется без этой строки.
DIRECT_PYTEST = re.compile(r"\bpython3?\s+-m\s+pytest\b")
HARD_VENV = re.compile(r"\S*\.local/(?:venvs|pipx/venvs)/1c-testpilot")


def read(relative: str) -> str:
	path = ROOT / relative
	return path.read_text(encoding="utf-8") if path.is_file() else ""


def flat(text: str) -> str:
	"""Текст одной строкой: канон переносит фразы по ширине колонки."""
	return " ".join(text.split())


def only_runner(text: str, runner: str = "run_e2e.sh") -> bool:
	"""Предложение о прогоне pytest называет runner только/единственным."""
	for sentence in re.split(r"(?<=[.!?])\s+", flat(text)):
		if runner in sentence \
				and re.search(r"прогон|pytest", sentence, re.I) \
				and re.search(r"только|единственн|исключительно", sentence):
			return True
	return False


def main() -> int:
	# ── положительные утверждения Г7 по носителям ──
	contour = read(SKILL_CONTOUR)
	check("1c-test-contour: run_e2e.sh — единственный прогон pytest",
	      only_runner(contour), flat(contour)[:300])
	check("1c-test-contour: интерпретатор — по правилу выбора",
	      "1c.testpilot.python" in contour
	      and "TESTPILOT_PYTHON" in contour, flat(contour)[:300])

	worktree = read(SKILL_WORKTREE)
	check("1c-unica-worktree: run_e2e.sh — единственный прогон pytest",
	      only_runner(worktree), flat(worktree)[:300])
	check("1c-unica-worktree: интерпретатор — по правилу выбора",
	      "1c.testpilot.python" in worktree
	      and "TESTPILOT_PYTHON" in worktree, flat(worktree)[:300])

	bootstrap = read(SKILL_BOOTSTRAP)
	bootstrap_flat = flat(bootstrap)
	check("1c-project-bootstrap: ключ 1c.testpilot.python назван",
	      "1c.testpilot.python" in bootstrap_flat, bootstrap_flat[:300])
	check("1c-project-bootstrap: ключ в JSON-форме",
	      '"1c": {"testpilot": {"python":' in bootstrap_flat,
	      bootstrap_flat[:300])
	check("1c-project-bootstrap: проверка doctor названа",
	      "doctor" in bootstrap_flat and "интерпретатор" in bootstrap_flat
	      and "run_e2e.sh" in bootstrap_flat, bootstrap_flat[:300])

	testpilot = read(SKILL_TESTPILOT)
	check("1c-testpilot: прямая передача pytest снята",
	      "передавать pytest напрямую" not in testpilot
	      and "--tc-client-scope" not in testpilot, testpilot[:300])
	check("1c-testpilot: прогон через run_e2e.sh назван",
	      "run_e2e.sh" in testpilot, testpilot[:300])

	# ── документация: правило выбора и один интерпретатор ──
	for name, relative in (("dsh-install.md", DOC_INSTALL),
	                       ("contour-components.md", DOC_COMPONENTS)):
		text = read(relative)
		text_flat = flat(text)
		check(f"{name}: ключ 1c.testpilot.python назван",
		      "1c.testpilot.python" in text_flat, text_flat[:300])
		check(f"{name}: TESTPILOT_PYTHON назван",
		      "TESTPILOT_PYTHON" in text_flat, text_flat[:300])
		check(f"{name}: run_e2e.sh назван прогоном pytest",
		      "run_e2e.sh" in text_flat and "pytest" in text_flat,
		      text_flat[:300])
		check(f"{name}: MCP 1c-testpilot и pytest — один интерпретатор",
		      "один интерпретатор" in text_flat
		      and "1c-testpilot" in text_flat, text_flat[:300])

	# ── шаблоны: ключ с пустым значением и команда прогона ──
	try:
		contour_json = json.loads(read(CONTOUR_TEMPLATE))
	except ValueError:
		contour_json = {}
	section = ((contour_json.get("1c") or {}).get("testpilot") or {}) \
		if isinstance(contour_json, dict) else {}
	check("templates/contour.json: ключ 1c.testpilot.python есть",
	      "python" in section, str(section))
	check("templates/contour.json: пустое значение — авто",
	      section.get("python") == "", str(section.get("python")))

	agents = read(AGENTS)
	check("templates/agents-section.md: run_e2e.sh закреплён прогоном",
	      only_runner(agents), flat(agents)[:300])

	# ── workflow: нет жёсткого venv и предложения прямого pytest ──
	for name, relative in (("1c-e2e-author.dwf.ts", WF_AUTHOR),
	                       ("1c-e2e-run.dwf.ts", WF_RUN)):
		text = read(relative)
		check(f"{name}: жёсткого пути venv нет",
		      not HARD_VENV.search(text), text[:300])
		check(f"{name}: прямого вызова pytest нет",
		      not DIRECT_PYTEST.search(text), text[:300])
		check(f"{name}: run_e2e.sh назван прогоном",
		      "run_e2e.sh" in text, text[:300])
		check(f"{name}: интерпретатор — по правилу выбора",
		      "1c.testpilot.python" in text
		      and "TESTPILOT_PYTHON" in text, text[:300])

	# ── запреты по всем носителям Г7 ──
	for relative in CARRIERS:
		text = read(relative)
		check(f"{relative}: нет исполнимой команды прямого pytest",
		      not DIRECT_PYTEST.search(text), text[:300])
		check(f"{relative}: нет жёсткого пути venv как способа запуска",
		      not HARD_VENV.search(text), text[:300])

	return summary()


if __name__ == "__main__":
	sys.exit(main())
