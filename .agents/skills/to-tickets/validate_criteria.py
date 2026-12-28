#!/usr/bin/env python3
"""Валидатор формы критериев приёмки юнита OntoShip.

Два режима: `--check` — форма, покрытие, рёбра и демо-путь, запись
`00-obligations.md` с отложенными тест-идами; `--closure` — то же плюс
статическая разрешимость тест-идов и существование непустого артефакта,
запись `00-closure.md`. Чисто — exit 0; нарушения — exit 1 и таблица
`| категория | место | утверждение |`; отказ контракта (нет спеки, нет
каталога тикетов, usage-ошибка) — именованный отказ: stderr, exit 2,
stdout пустой. Вывод в UTF-8 независимо от локали (идиома cli-utf8).
Гигиена «Критерии готовности» (Г5 dry-contract): пункт несёт одну строку
«Доказательство:»; процессное состояние или дата в утверждении — нарушение
категории «гигиена». Скобки — слой ссылок (пути, тест-иды, имена
артефактов), дата в них не утверждение о состоянии и не краснеет.
Валидатор проверяет форму и разрешимость, не истинность: ожидание
доказывает исполнение вместе с прочитанным артефактом.

spec: docs/plans/formal-convergence.md#Г4 — Г4: валидатор формы,
      покрытия, рёбер и демо-пути; записи гейтов, коды выхода
spec: docs/plans/formal-convergence.md#Г4 — разрешимость
      критерия, покрытие; машинное закрытие — непустой артефакт
spec: docs/plans/dry-contract.md#Г5 — Г5: гигиена «Критерии готовности» —
      процессное состояние/дата и одна строка «Доказательство:»
invariant: docs/plans/core-kb.md#критерии-готовности — движки метода только stdlib
target: cli-utf8 — вывод в UTF-8 независимо от локали
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

CRITERION_ID_RE = re.compile(r"К\d+\.\d+")
PYTEST_RE = re.compile(r"pytest\s+(\S+)::(\w+)")
PROBE_RE = re.compile(r"probe\s+(\S+)")
RUN_RE = re.compile(r"run\s+\S.*")
EVIDENCE_RE = re.compile(r"^(.+)/(\d{2})-evidence/.+")
LEAD_ID_RE = re.compile(r"^\s*[-*]\s+\*{0,2}Г(\d+)")
ISO_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
PAREN_RE = re.compile(r"\([^)]*\)")
QUOTED_RE = re.compile(r"«[^»]*»")
PROOF_KINDS = {
    "spec": ("падает на базовом коммите",),
    "invariant": ("зелёный на базе", "падает на мутационной пробе"),
    "target": ("падает на базовом коммите",),
    "strengthen": ("зелёный регресс", "падает на мутации ожидания"),
}
PROCESS_STATE_RE = re.compile(
    r"\bпринят[аоы]?\b"
    r"|исполнение (?:впереди|в работе)"
    r"|включается после"
    r"|следующий шаг"
    r"|нарезка (?:пройдена|впереди|позади)"
    r"|гейт пройден",
    re.IGNORECASE)
UI_SCENARIO_FILE_RE = re.compile(r"^\d+-ui-scenario\.md$")
UI_SCENARIO_HEADINGS = ("Окружение", "Пункты", "Принятые расхождения")
UI_SCENARIO_COLUMNS = ("Пункт", "Шаги", "Ожидание", "Недопустимо")


def force_utf8_output() -> None:
    """Идиома cli-utf8: UTF-8 на обоих потоках, неэнкодимое — эскейпами;
    поток без `reconfigure` (переопределён тестом) не трогается."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def _section(text: str, title: str) -> str | None:
    """Тело секции `## <title>` до следующего `## `; None — секции нет."""
    body: list[str] = []
    found = inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            if line.strip() == title:
                found = inside = True
            continue
        if inside:
            body.append(line)
    return "\n".join(body) if found else None


def _has_heading(text: str, title: str, level: int) -> bool:
    """Есть заголовок `#* <title>` ровно этого уровня."""
    pattern = rf"^{'#' * level}\s+{re.escape(title)}\s*$"
    return re.search(pattern, text, re.MULTILINE) is not None


def _interface_surfaces(boundary: str) -> str | None:
    """Значение поля «Интерфейсные поверхности» раздела «Граница»."""
    for line in boundary.splitlines():
        match = re.match(
            r"\s*[-*]?\s*Интерфейсные поверхности\s*:\s*(.*)$",
            line, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def _surfaces_absent(value: str) -> bool:
    """Значение «нет» с хвостом-комментарием означает отсутствие поверхностей."""
    return re.match(r"нет(?![0-9A-Za-zА-Яа-яЁё])", value.strip(),
                    re.IGNORECASE) is not None


def _table_columns(section: str) -> list[str]:
    """Ячейки первой строки таблицы раздела; пусто — таблицы нет."""
    for line in section.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip().replace("`", "")
                 for cell in stripped.strip("|").split("|")]
        return cells
    return []


def _ui_scenario_problems(text: str) -> list[str]:
    """Форма UI-сценария: разделы и колонки таблицы «Пункты»."""
    problems: list[str] = []
    for heading in UI_SCENARIO_HEADINGS:
        body = _section(text, f"## {heading}")
        if body is None or not body.strip():
            problems.append(f"нет раздела «{heading}»")
    columns = _table_columns(_section(text, "## Пункты") or "")
    for column in UI_SCENARIO_COLUMNS:
        if column not in columns:
            problems.append(f"в таблице «Пункты» нет колонки «{column}»")
    return problems


CRITERIA_HEADINGS = ("## Критерии готовности", "## Готово")


def _criteria_section(text: str) -> str | None:
    """Тело секции под новым или прежним именем: старые фикстуры и спеки
    сохраняют «Готово», проверяемая спека несёт «Критерии готовности»."""
    for heading in CRITERIA_HEADINGS:
        body = _section(text, heading)
        if body is not None:
            return body
    return None


def _gotovo_blocks(text: str) -> list[tuple[str | None, str]]:
    """Пункты «Критерии готовности»: ID с ведущей строки пункта (None — ID
    нет) и полный текст с переносами. Пустая строка внутри пункта не рвёт
    его, когда следующая строка — продолжение с отступом."""
    blocks: list[list[str]] = []
    current: list[str] = []
    lines = (_criteria_section(text) or "").splitlines()
    for index, line in enumerate(lines):
        if re.match(r"\s*[-*]\s", line):
            if current:
                blocks.append(current)
            current = [line]
        elif not line.strip():
            following = next((rest for rest in lines[index + 1:]
                              if rest.strip()), "")
            if current and following[:1].isspace():
                continue
            if current:
                blocks.append(current)
            current = []
        elif current:
            current.append(line)
    if current:
        blocks.append(current)
    items: list[tuple[str | None, str]] = []
    for block in blocks:
        match = LEAD_ID_RE.match(block[0])
        items.append((f"Г{match.group(1)}" if match else None,
                      "\n".join(block)))
    return items


def _spec_ids(text: str) -> tuple[list[str], list[str], list[str]]:
    """ID пунктов «Критерии готовности», дубли и пункты без ID."""
    ids: list[str] = []
    dups: list[str] = []
    missing: list[str] = []
    for gid, item in _gotovo_blocks(text):
        if gid is None:
            missing.append(item.splitlines()[0].strip()[:60])
        elif gid in ids:
            dups.append(gid)
        else:
            ids.append(gid)
    return ids, dups, missing


def _gotovo_hygiene(text: str) -> list[tuple[str, str, str]]:
    """Гигиена пункта «Критерии готовности» (Г5): одна строка «Доказательство:», без
    процессного состояния и даты в утверждении. Скобки — слой ссылок,
    поэтому дата в них состоянием не считается; маркер в «ёлочках» —
    упоминание правила, а не строка доказательства."""
    violations: list[tuple[str, str, str]] = []
    for gid, item in _gotovo_blocks(text):
        if gid is None:
            continue
        flat = re.sub(r"\s+", " ", item)
        prose = PAREN_RE.sub("", flat)
        date = ISO_DATE_RE.search(prose)
        if date:
            violations.append(("гигиена", gid,
                               f"дата в пункте «Критерии готовности»: {date.group(0)}"))
        states = [match.group(0) for match in PROCESS_STATE_RE.finditer(prose)]
        if states:
            violations.append(("гигиена", gid,
                               "процессное состояние в пункте «Критерии готовности»: "
                               f"{', '.join(states)}"))
        proofs = QUOTED_RE.sub("", flat).count("Доказательство:")
        if proofs != 1:
            violations.append(("гигиена", gid,
                               f"строк «Доказательство:» — {proofs}, "
                               "ожидается одна"))
    return violations


def _node_exists(path: Path, test: str) -> bool:
    """Статическая разрешимость тест-ида: файл есть и содержит `def <тест>(`."""
    try:
        return path.is_file() and re.search(
            rf"def {re.escape(test)}\(", path.read_text("utf-8")) is not None
    except (OSError, UnicodeDecodeError):
        return False


def _is_path(artifact: str) -> bool:
    """Артефакт-путь (а не названный вывод): содержит `/` или файловое
    расширение; только для пути проверяются каталог evidence и существование."""
    return "/" in artifact or artifact.endswith((".txt", ".md", ".log", ".json"))


def _norm_text(text: str) -> str:
    """Сверка фраз ожидания: регистр и переносы строк не значимы."""
    return re.sub(r"\s+", " ", text).casefold()


def _criteria_rows(table: str) -> list[list[str]]:
    """Строки таблицы, чья первая ячейка — ID критерия; кавычки сняты."""
    rows = []
    for line in table.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.split("|")]
        if cells and cells[0] == "":
            cells = cells[1:]
        if cells and cells[-1] == "":
            cells = cells[:-1]
        cells = [cell.replace("`", "").strip() for cell in cells]
        if cells and CRITERION_ID_RE.fullmatch(cells[0]):
            rows.append(cells)
    return rows


def validate(spec_text: str, tickets_dir: Path, root: Path,
             closure: bool) -> tuple[list, list, list, dict, dict]:
    """Нарушения, отложенные тест-иды, ID спеки, покрытие и артефакты."""
    violations: list[tuple[str, str, str]] = []
    deferred: list[tuple[str, str]] = []
    spec_ids, dups, missing = _spec_ids(spec_text)
    if not spec_ids:
        violations.append(("форма", "спека", "нет пунктов «Критерии готовности» с ID Г<n>"))
    for gid in dups:
        violations.append(("форма", "спека", f"дубль ID пункта {gid}"))
    for item in missing:
        violations.append(("форма", "спека",
                           f"пункт «Критерии готовности» без ID Г<n>: {item}"))
    violations.extend(_gotovo_hygiene(spec_text))
    ramki = _section(spec_text, "## Рамки") or ""
    for title in ("Архитектурные границы", "Интерфейсные поверхности"):
        if not _has_heading(ramki, title, 3):
            violations.append((
                "граница", "спека",
                f"нет вложенного раздела «{title}» в «Рамках»"))
    spec_set = set(spec_ids)
    try:
        prefix = tickets_dir.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        prefix = tickets_dir.name
    coverage: dict[str, list[str]] = {gid: [] for gid in spec_ids}
    artifacts: dict[str, str] = {}

    tickets = []
    for path in sorted(tickets_dir.glob("*.md")):
        if UI_SCENARIO_FILE_RE.fullmatch(path.name):
            # UI-сценарий — отдельный артефакт тикета, не тикет: иначе
            # одинаковый номер даёт дубль тикета.
            continue
        match = re.match(r"(\d+)", path.name)
        # Gate records (00-*) are not tickets: ticket numbers start at 01.
        if match and int(match.group(1)) > 0:
            tickets.append((int(match.group(1)), path))
    tickets.sort()
    # The ticket number is what follows the leading digits: 001 and 01 are the
    # same ticket. Two files with one number make the blocker edges and the
    # evidence directory ambiguous, so the duplicate is a named violation, not
    # a silent last-one-wins.
    by_number: dict[int, list[str]] = {}
    for number, path in tickets:
        by_number.setdefault(number, []).append(path.name)
    for number, names in sorted(by_number.items()):
        if len(names) > 1:
            violations.append(("форма", f"тикет {number:02d}",
                               f"дубль номера тикета: {', '.join(names)}"))
    numbers = {number for number, _ in tickets}
    ticket_blockers: dict[int, list[int]] = {}
    seen_ids: set[str] = set()

    for number, path in tickets:
        place = f"тикет {number:02d}"
        try:
            text = path.read_text("utf-8")
        except (OSError, UnicodeDecodeError) as e:
            violations.append(("форма", place, f"тикет не читается: {e}"))
            ticket_blockers[number] = []
            continue
        boundary = _section(text, "## Граница")
        if boundary is None or not boundary.strip():
            violations.append(("граница", place, "нет раздела «Граница»"))
        else:
            surfaces = _interface_surfaces(boundary)
            number_prefix = re.match(r"(\d+)", path.name).group(1)
            scenario_path = tickets_dir / f"{number_prefix}-ui-scenario.md"
            if surfaces is None:
                violations.append((
                    "граница", place,
                    "раздел «Граница» не называет «Интерфейсные поверхности»"))
            elif _surfaces_absent(surfaces):
                if scenario_path.exists():
                    violations.append((
                        "граница", place,
                        f"UI-сценарий у неинтерфейсного тикета: "
                        f"{scenario_path.name}"))
            elif not scenario_path.is_file():
                violations.append((
                    "граница", place,
                    f"интерфейсный тикет без UI-сценария: "
                    f"{scenario_path.name}"))
            else:
                try:
                    scenario_text = scenario_path.read_text("utf-8")
                except (OSError, UnicodeDecodeError) as e:
                    violations.append((
                        "граница", scenario_path.name,
                        f"UI-сценарий не читается: {e}"))
                else:
                    for problem in _ui_scenario_problems(scenario_text):
                        violations.append((
                            "граница", scenario_path.name, problem))
        blockers: list[int] = []
        line_match = re.search(r"^Блокеры:[ \t]*(.*)$", text, re.MULTILINE)
        if line_match:
            value = line_match.group(1).strip()
            # «нет» may carry a prose comment: «нет (базовый коммит).»
            if value and not re.match(r"нет\b", value, re.IGNORECASE):
                digits = re.findall(r"\d+", value)
                if digits:
                    blockers = sorted({int(d) for d in digits})
                else:
                    violations.append(("ребро", place,
                                       "строка «Блокеры»: ни номеров, ни «нет»"))
        ticket_blockers[number] = blockers
        for blocker in blockers:
            if blocker not in numbers:
                violations.append(("блокер", place,
                                   f"блокер {blocker:02d} не существует"))
        demo = _section(text, "## Демо-путь")
        if demo is None or not demo.strip():
            violations.append(("демо-путь", place, "демо-путь отсутствует или пуст"))
        table = _section(text, "## Критерии приёмки")
        if table is None:
            violations.append(("форма", place, "нет секции «Критерии приёмки»"))
            rows = []
        else:
            rows = _criteria_rows(table)
            if not rows:
                violations.append(("форма", place, "таблица критериев пуста"))
            for line in table.splitlines():
                cells = [cell.strip().replace("`", "")
                         for cell in line.strip().strip("|").split("|")]
                if cells and cells[0].startswith("К") \
                        and not CRITERION_ID_RE.fullmatch(cells[0]):
                    violations.append(
                        ("форма", place,
                         f"строка критерия с кривым ID: {cells[0][:20]}"))
        for cells in rows:
            cid = cells[0]
            if cid in seen_ids:
                violations.append(("форма", cid, "дубль ID критерия в юните"))
            seen_ids.add(cid)
            if len(cells) != 6:
                violations.append(("форма", cid,
                                   f"ячеек {len(cells)}, ожидается 6"))
                continue
            _, checks, kind, artifact, check, expect = cells
            refs = [token.strip() for token in checks.split(",")]
            if not checks or any(not re.fullmatch(r"Г\d+", t) for t in refs):
                violations.append(("форма", cid,
                                   "поле «проверяет»: ожидается Г<n> через запятую"))
            else:
                for gid in refs:
                    if gid in spec_set:
                        coverage[gid].append(cid)
                    else:
                        violations.append(("сирота", cid,
                                           f"проверяет несуществующий пункт {gid}"))
            if not artifact:
                violations.append(("артефакт", cid, "поле «артефакт» пусто"))
            elif _is_path(artifact):
                evidence = EVIDENCE_RE.match(artifact)
                if (not evidence or evidence.group(1) != prefix
                        or int(evidence.group(2)) != number):
                    violations.append(
                        ("артефакт", cid,
                         f"артефакт-путь не в {prefix}/<NN>-evidence/: "
                         f"{artifact}"))
            artifacts[cid] = artifact
            if not expect:
                violations.append(("ожидание", cid, "поле «ожидание» пусто"))
            if kind not in PROOF_KINDS:
                why = "вид доказательства пуст" if not kind else \
                    f"неизвестный вид доказательства: {kind}"
                violations.append(("вид", cid, why))
            else:
                text = _norm_text(expect)
                for phrase in PROOF_KINDS[kind]:
                    if phrase not in text:
                        violations.append(
                            ("вид", cid,
                             f"вид {kind}: ожидание не содержит «{phrase}»"))
            pytest_match = PYTEST_RE.fullmatch(check)
            run_match = RUN_RE.fullmatch(check)
            if not pytest_match and not PROBE_RE.fullmatch(check) \
                    and not run_match:
                violations.append(("форма", cid,
                                   "проверка не формы pytest <путь>::<тест> "
                                   f"либо probe <путь> или run <команда>: "
                                   f"{check}"))
            elif pytest_match:
                test_path, test_name = pytest_match.groups()
                if not _node_exists(root / test_path, test_name):
                    if closure:
                        violations.append(("тест-ид", cid,
                                           f"тест-узел не разрешается: {check}"))
                    else:
                        deferred.append((cid, check))
            if closure and artifact:
                if not _is_path(artifact):
                    violations.append(
                        ("закрытие", cid,
                         f"артефакт не путь, evidence не проверить: {artifact}"))
                else:
                    artifact_path = root / artifact
                    if not artifact_path.is_file() \
                            or artifact_path.stat().st_size == 0:
                        violations.append(
                            ("закрытие", cid,
                             f"артефакт не существует или пуст: {artifact}"))

    for gid in spec_ids:
        if not coverage[gid]:
            violations.append(("покрытие", gid, "пункт не покрыт ни одним критерием"))
    # Cycle detection (Kahn) over the existing blocker edges only.
    edges: dict[int, list[int]] = {n: [] for n in numbers}
    indeg = {n: 0 for n in numbers}
    for number, blockers in ticket_blockers.items():
        for blocker in blockers:
            if blocker in numbers:
                edges[blocker].append(number)
                indeg[number] += 1
    queue = [n for n in sorted(numbers) if indeg[n] == 0]
    resolved = 0
    while queue:
        node = queue.pop(0)
        resolved += 1
        for follower in edges[node]:
            indeg[follower] -= 1
            if indeg[follower] == 0:
                queue.append(follower)
    if resolved != len(numbers):
        stuck = ", ".join(f"{n:02d}" for n in sorted(numbers) if indeg[n] > 0)
        violations.append(("ребро", "граф блокеров", f"цикл рёбер: тикеты {stuck}"))
    return violations, deferred, spec_ids, coverage, artifacts


def _violations_block(violations: list) -> str:
    if not violations:
        return "нарушений нет"
    lines = ["| категория | место | утверждение |", "|---|---|---|"]
    lines += [f"| {cat} | {place} | {statement} |"
              for cat, place, statement in violations]
    return "\n".join(lines)


def write_obligations(out: Path, spec_path: Path, tickets_dir: Path,
                      violations: list, deferred: list, spec_ids: list,
                      coverage: dict) -> Path:
    lines = ["# 00-obligations — валидатор критериев (--check)", "",
             f"спека: {spec_path}", f"тикеты: {tickets_dir}", "",
             "## Нарушения", "", _violations_block(violations), "",
             "## Отложенные тест-иды", ""]
    lines += [f"отложено: {cid} → {check}" for cid, check in deferred] \
        or ["отложенных нет"]
    lines += ["", "## Покрытие", "", "| пункт | критерии |", "|---|---|"]
    lines += [f"| {gid} | {', '.join(coverage[gid]) or '—'} |" for gid in spec_ids]
    path = out / "00-obligations.md"
    path.write_text("\n".join(lines) + "\n", "utf-8")
    return path


def write_closure(out: Path, spec_ids: list, coverage: dict, artifacts: dict,
                  violations: list) -> Path:
    lines = ["# 00-closure — закрытие юнита (--closure)", "",
             "## Закрытие пунктов", "",
             "| пункт | критерий | артефакт |", "|---|---|---|"]
    for gid in spec_ids:
        cids = coverage[gid]
        arts = [artifacts.get(cid) or "—" for cid in cids]
        lines.append(f"| {gid} | {', '.join(cids) or '—'} | {', '.join(arts) or '—'} |")
    lines += ["", "## Нарушения", "", _violations_block(violations)]
    path = out / "00-closure.md"
    path.write_text("\n".join(lines) + "\n", "utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    force_utf8_output()
    parser = argparse.ArgumentParser(
        prog="validate_criteria",
        description="Валидатор формы критериев приёмки юнита.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true",
                      help="форма, покрытие, рёбра, демо-путь; 00-obligations.md")
    mode.add_argument("--closure", action="store_true",
                      help="то же плюс тест-иды и артефакты; 00-closure.md")
    parser.add_argument("--spec", required=True, help="путь к спеке юнита")
    parser.add_argument("--tickets", required=True, help="каталог тикетов юнита")
    parser.add_argument("--root", default=".",
                        help="корень относительных путей артефактов и тестов")
    parser.add_argument("--out",
                        help="каталог записи гейта (по умолчанию каталог тикетов)")
    args = parser.parse_args(argv)

    spec_path = Path(args.spec)
    tickets_dir = Path(args.tickets)
    if not spec_path.is_file():
        print(f"validate_criteria: спека не существует: {str(spec_path)!r}",
              file=sys.stderr)
        return 2
    if not tickets_dir.is_dir():
        print(f"validate_criteria: каталог тикетов не существует: "
              f"{str(tickets_dir)!r}", file=sys.stderr)
        return 2
    try:
        spec_text = spec_path.read_text("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"validate_criteria: спека не читается: {e}", file=sys.stderr)
        return 2

    violations, deferred, spec_ids, coverage, artifacts = validate(
        spec_text, tickets_dir, Path(args.root), args.closure)
    out = Path(args.out) if args.out else tickets_dir
    try:
        out.mkdir(parents=True, exist_ok=True)
        if args.check:
            report = write_obligations(out, spec_path, tickets_dir, violations,
                                       deferred, spec_ids, coverage)
        else:
            report = write_closure(out, spec_ids, coverage, artifacts,
                                   violations)
    except OSError as e:
        print(f"validate_criteria: запись гейта не удалась: {e}",
              file=sys.stderr)
        return 2
    if violations:
        for cat, place, statement in violations:
            print(f"✗ {cat} | {place} | {statement}")
        print(f"нарушений: {len(violations)}")
        return 1
    print("нарушений нет")
    print(f"запись: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
