#!/usr/bin/env python3
"""Канон testpilot: одна команда прогона pytest и один интерпретатор.

Цели (правило качества — .agents/skills/testing/references/quality-rule.md):
  spec: docs/plans/worktree-test-python.md — Г7 «Канон и документация»:
        pytest — только через run_e2e.sh; исполнимых примеров прямого
        pytest (включая голый pytest) и жёсткого пути venv как
        единственного способа нет; интерпретатор берётся правилом выбора;
        полное правило — в документации, остальные носители отсылают к ней;
        MCP-запись 1c-testpilot и pytest используют один интерпретатор;
        ключ 1c.testpilot.python — в JSON-форме, doctor проверяет его в
        одном пункте с ключом, шаблон показывает ключ пустым, секция
        AGENTS.md закрепляет команду прогона.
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

# Носители с короткой формулировкой/отсылкой: полное правило живёт в docs.
RULE_CARRIERS = (
	SKILL_CONTOUR, SKILL_WORKTREE, SKILL_BOOTSTRAP, SKILL_TESTPILOT,
	WF_AUTHOR, WF_RUN, AGENTS,
)

# Исполнимая строка прямого запуска pytest (включая голый pytest) и жёсткий
# путь venv testpilot как способ запуска. Запрет в прозе пишется без строки.
DIRECT_PYTEST = re.compile(r"\bpython3?\s+-m\s+pytest\b")
BARE_PYTEST = re.compile(
	r"^\s*(?:\$\s*)?(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*pytest"
	r"(?:\s+(?:--|tests/|[A-Za-z0-9_./*-])|\s*$)")
HARD_VENV = re.compile(r"\S*\.local/(?:venvs|pipx/venvs)/1c-testpilot")
SAME_INTERPRETER = re.compile(
	r"тем же интерпретатором|тот же интерпретатор|один интерпретатор",
	re.I)


def read(relative: str) -> str:
	path = ROOT / relative
	return path.read_text(encoding="utf-8") if path.is_file() else ""


def flat(text: str) -> str:
	"""Текст одной строкой: канон переносит фразы по ширине колонки."""
	return " ".join(text.split())


def sentences(text: str) -> list:
	return re.split(r"(?<=[.!?])\s+", flat(text))


def sentence_with(text: str, needle: str) -> str:
	"""Предложение, содержащее needle; пустая строка — нет такого."""
	for sentence in sentences(text):
		if needle in sentence:
			return sentence
	return ""


def numbered_item(text: str, needle: str) -> str:
	"""Пункт нумерованного списка markdown, содержащий needle."""
	lines = text.splitlines()
	for index, line in enumerate(lines):
		if needle not in line:
			continue
		start = index
		while start > 0 and not re.match(r"^\d+\.\s", lines[start]):
			start -= 1
		if not re.match(r"^\d+\.\s", lines[start]):
			continue
		end = start + 1
		while end < len(lines) and not re.match(
				r"^(\d+\.\s|#{1,6}\s)", lines[end]):
			end += 1
		return flat("\n".join(lines[start:end]))
	return ""


def executable_examples(text: str, relative: str) -> list:
	"""Строки исполнимых примеров: код-блоки, промпты workflow, inline-код."""
	examples = []
	if relative.endswith(".md"):
		for block in re.findall(r"```[^\n]*\n(.*?)```", text, re.S):
			examples.extend(block.splitlines())
		for span in re.findall(r"`([^`\n]+)`", text):
			if re.match(r"^\s*pytest\s+\S+", span):
				examples.append(span)
	elif relative.endswith(".ts"):
		for raw in re.findall(r'"(?:[^"\\]|\\.)*"', text, re.S):
			body = raw[1:-1].replace("\\n", "\n").replace('\\"', '"')
			examples.extend(body.splitlines())
	return examples


def bare_pytest_commands(text: str, relative: str) -> list:
	return [line for line in executable_examples(text, relative)
	        if BARE_PYTEST.match(line)]


def only_runner(text: str, runner: str = "run_e2e.sh") -> bool:
	"""Предложение о прогоне pytest называет runner только/единственным.

	Отрицание («не единственный», «не только») за положительное не считается.
	"""
	for sentence in sentences(text):
		if runner not in sentence \
				or not re.search(r"прогон|pytest", sentence, re.I):
			continue
		if re.search(r"\bне\b[^.!?]{0,30}(?:единственн|только|исключительно)",
		             sentence):
			continue
		if re.search(r"только|единственн|исключительно", sentence):
			return True
	return False


def same_interpreter(text: str) -> bool:
	"""Предложение связывает MCP 1c-testpilot, pytest и run_e2e.sh."""
	for sentence in sentences(text):
		if SAME_INTERPRETER.search(sentence) \
				and "1c-testpilot" in sentence \
				and "pytest" in sentence \
				and "run_e2e.sh" in sentence:
			return True
	return False


def ordered(text: str, parts: tuple) -> bool:
	positions = [text.find(part) for part in parts]
	return all(position >= 0 for position in positions) \
		and positions == sorted(positions)


def main() -> int:
	# ── навыки: один прогон и связь MCP/pytest с одним интерпретатором ──
	contour = read(SKILL_CONTOUR)
	contour_flat = flat(contour)
	check("1c-test-contour: run_e2e.sh — единственный прогон pytest",
	      only_runner(contour), contour_flat[:300])
	check("1c-test-contour: MCP-запись и pytest на одном интерпретаторе",
	      same_interpreter(contour), contour_flat[:300])
	check("1c-test-contour: отсылка к полному правилу",
	      "docs/dsh-install.md" in contour_flat
	      and "правилом выбора" in contour_flat, contour_flat[:300])
	check("1c-test-contour: PY получается из вывода doctor",
	      'PY="$(python3 "$DSH_1C_ROOT/scripts/doctor.py"' in contour_flat
	      and 'if s["name"] == "1c-testpilot"' in contour_flat,
	      contour_flat[:300])

	worktree = read(SKILL_WORKTREE)
	worktree_flat = flat(worktree)
	check("1c-unica-worktree: run_e2e.sh — единственный прогон pytest",
	      only_runner(worktree), worktree_flat[:300])
	check("1c-unica-worktree: MCP-запись и pytest на одном интерпретаторе",
	      same_interpreter(worktree), worktree_flat[:300])
	check("1c-unica-worktree: отсылка к полному правилу",
	      "docs/dsh-install.md" in worktree_flat, worktree_flat[:300])

	bootstrap = read(SKILL_BOOTSTRAP)
	bootstrap_flat = flat(bootstrap)
	step = numbered_item(bootstrap, "1c.testpilot.python")
	check("1c-project-bootstrap: ключ 1c.testpilot.python назван",
	      "1c.testpilot.python" in step, bootstrap_flat[:300])
	check("1c-project-bootstrap: ключ в JSON-форме",
	      '"1c": {"testpilot": {"python":' in step, step[:300])
	check("1c-project-bootstrap: doctor и интерпретатор в одном пункте с ключом",
	      "doctor" in step and "интерпретатор" in step
	      and "run_e2e.sh" in step, step[:300])
	check("1c-project-bootstrap: отсылка к полному правилу",
	      "docs/dsh-install.md" in bootstrap_flat, bootstrap_flat[:300])

	testpilot = read(SKILL_TESTPILOT)
	testpilot_flat = flat(testpilot)
	check("1c-testpilot: прямая передача pytest снята",
	      "передавать pytest напрямую" not in testpilot
	      and "--tc-client-scope" not in testpilot
	      and "клиент один на сеанс" not in testpilot, testpilot[:300])
	check("1c-testpilot: прогон через run_e2e.sh назван",
	      "run_e2e.sh" in testpilot, testpilot[:300])
	check("1c-testpilot: MCP-запись и pytest на одном интерпретаторе",
	      same_interpreter(testpilot), testpilot_flat[:300])
	row = sentence_with(testpilot, "опцию области клиента")
	check("1c-testpilot: область клиента без ложного обещания",
	      "run_e2e.sh" in row and "в пределах теста" in row, row[:300])
	check("1c-testpilot: отсылка к полному правилу",
	      "docs/dsh-install.md" in testpilot_flat, testpilot_flat[:300])

	# ── документация: полное правило, порядок, граница и связь ──
	for name, relative in (("dsh-install.md", DOC_INSTALL),
	                       ("contour-components.md", DOC_COMPONENTS)):
		text = read(relative)
		text_flat = flat(text)
		check(f"{name}: ключ 1c.testpilot.python назван",
		      "1c.testpilot.python" in text_flat, text_flat[:300])
		check(f"{name}: TESTPILOT_PYTHON назван",
		      "TESTPILOT_PYTHON" in text_flat, text_flat[:300])
		check(f"{name}: порядок источников — ключ, env, venv, pipx",
		      ordered(text_flat, ("1c.testpilot.python",
		                          "TESTPILOT_PYTHON", "venv", "pipx")),
		      text_flat[:300])
		check(f"{name}: стандартные пути venv и pipx названы",
		      "стандартные пути venv и pipx" in text_flat, text_flat[:300])
		check(f"{name}: run_e2e.sh назван прогоном pytest",
		      "run_e2e.sh" in text_flat and "pytest" in text_flat,
		      text_flat[:300])
		check(f"{name}: MCP 1c-testpilot и pytest — один интерпретатор",
		      same_interpreter(text), text_flat[:300])
		boundary = sentence_with(text, "видны только")
		check(f"{name}: граница видимости переменных названа",
		      "1c.testpilot.python" in boundary
		      and "TESTPILOT_PYTHON" in boundary
		      and "DSH_1C_TESTPILOT" in boundary, boundary[:300])
		if relative == DOC_INSTALL:
			check("dsh-install.md: скрипт testpilot передаётся аргументом",
			      "скрипт testpilot передаётся аргументом" in text_flat,
			      text_flat[:300])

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
	agents_flat = flat(agents)
	check("templates/agents-section.md: run_e2e.sh закреплён прогоном",
	      only_runner(agents), agents_flat[:300])
	check("templates/agents-section.md: MCP и pytest на одном интерпретаторе",
	      same_interpreter(agents), agents_flat[:300])
	check("templates/agents-section.md: отсылка к полному правилу",
	      "docs/dsh-install.md" in agents_flat, agents_flat[:300])

	# ── workflow: нет жёсткого venv и предложения прямого pytest ──
	for name, relative in (("1c-e2e-author.dwf.ts", WF_AUTHOR),
	                       ("1c-e2e-run.dwf.ts", WF_RUN)):
		text = read(relative)
		text_flat = flat(text)
		check(f"{name}: жёсткого пути venv нет",
		      not HARD_VENV.search(text), text[:300])
		check(f"{name}: исполнимого прямого pytest нет",
		      not DIRECT_PYTEST.search(text)
		      and not bare_pytest_commands(text, relative), text[:300])
		check(f"{name}: run_e2e.sh назван прогоном",
		      "run_e2e.sh" in text, text[:300])
		check(f"{name}: MCP 1c-testpilot и pytest — один интерпретатор",
		      same_interpreter(text), text_flat[:300])
		check(f"{name}: отсылка к полному правилу",
		      "docs/dsh-install.md" in text_flat, text_flat[:300])

	# ── запреты по всем носителям Г7 ──
	for relative in CARRIERS:
		text = read(relative)
		check(f"{relative}: нет исполнимой команды прямого pytest",
		      not DIRECT_PYTEST.search(text)
		      and not bare_pytest_commands(text, relative), text[:300])
		check(f"{relative}: нет жёсткого пути venv как способа запуска",
		      not HARD_VENV.search(text), text[:300])

	# ── полное правило выбора — только в документации ──
	for relative in RULE_CARRIERS:
		text = read(relative)
		check(f"{relative}: полное правило не дублируется",
		      "TESTPILOT_PYTHON" not in text
		      and ("1c.testpilot.python" not in text
		           or relative == SKILL_BOOTSTRAP), text[:300])

	return summary()


if __name__ == "__main__":
	sys.exit(main())
