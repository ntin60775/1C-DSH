#!/usr/bin/env python3
"""Инструмент сохранности контракта спеки: assertion-diff.

Базис «до» — эффективный контракт спеки на зафиксированном коммите:
разделы «Критерии готовности» (прежнее имя «Готово»), «Решения*», «Рамки»,
«Ограничения» плюс применённые
приписки (секции «Ревизия*» и абзацы-приписки внутри контрактной зоны).
«После» — тот же контракт в рабочем дереве. Единица — поведенческое
утверждение: пункт списка, строка таблицы решений, абзац-приписка.
Придатки «Носитель:/Доказательство:/даты» в единицу не входят: они
вырезаются до сравнения.

Сравнение — покрытие содержательных слов утверждения словами
действующего контракта: утверждение сохранено, когда не меньше
`--threshold` его слов встречаются в тексте «после». Отчёт `--details`
показывает пару «было → стало» и связность — покрытие лучшим одним
утверждением «после»; связность ниже покрытия означает, что норма
распределена по тексту, а не стоит одним утверждением, и её читает
человек. Потеря утверждения — exit 1; чисто — exit 0; отказ контракта
(нет коммита, нет спеки, кривой файл выведения, неприменимая строка
выведения) — stderr, exit 2.
Вывод в UTF-8 независимо от локали (идиома cli-utf8).

Выведение из базиса (`--subtract`) — строки `путь :: section :: <заголовок>`
(исключить секцию целиком) и `путь :: text :: <подстрока>` (исключить
утверждения, содержащие подстроку); комментарии — `#`. Строка, не
совпавшая ни с одной единицей, — отказ контракта: молчаливое выведение
ослабляло бы базис. `путь` — путь спеки как он передан в аргументах;
`*` — любая спека.

spec: docs/plans/dry-contract.md#Г7 — assertion-diff: базис «до» —
      эффективный контракт плюс применённые приписки минус
      суперсесированные клаузы; «после» — действующий текст; единица —
      утверждение контракта, придатки исключены
invariant: docs/plans/core-kb.md#критерии-готовности — инструменты метода только stdlib
target: cli-utf8 — вывод в UTF-8 независимо от локали
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

CONTRACT_HEADS = ("Критерии готовности", "Готово", "Решения", "Рамки",
                  "Ограничения")
ADDENDUM_HEADS = ("Ревизия",)
ISO_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
# Придатки доказательства: хвост утверждения после «— носитель:» и строка
# «Доказательство:»/«Носитель:» до конца единицы.
APPENDIX_RE = re.compile(
    r"(?:^|\s)[-—–]\s*(?:носител|доказательств)\w*\s*:"
    r"|(?:^|[\s(])(?:Носител|Доказательств|носител|доказательств)\w*\s*:",
    re.IGNORECASE)
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
MARK_RE = re.compile(r"(\*\*|__|\*|`|>)")
BULLET_RE = re.compile(r"^(?:[-*]|\d+\.)\s+")
SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+(?=[«\"(]*[А-ЯЁA-Z0-9])")
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
WORD_RE = re.compile(r"[a-zа-яё0-9_]+")
STOPWORDS = frozenset("""
а без более бы был была были было быть в вам вами вас весь во вот все всё
всего всей всем всеми всех вся вы где да даже для до его ее её ей ем ему
если есть еще ещё же за здесь и из или им ими их к как какая какие каким
каких кто куда ли либо мне много может можно мы на надо нам нами нас наш
не него нее неё ней нем нём нет ни них но ну о об однако он она они оно от
отсюда очень по под после при про раз с сам сама сами само себе себя себе
сейчас со так также такая такие таким таких там те тем теми то тоже той
только том тот ту тут ты у уже хотя чего чей чем через что чтоб чтобы чье
чья эта эти это этого этой этом этот эту я
the a an and or of to in for on with by as at from is are be this that
it its not no all any each per
""".split())
SUFFIXES = (
    "ами", "ями", "ыми", "ими", "ого", "его", "ому", "ему", "ая", "ое",
    "ые", "ий", "ый", "ой", "ей", "ом", "ем", "ах", "ях", "ам", "ям",
    "ов", "ев", "ью", "ия", "ии", "ть", "ся", "ы", "и", "а", "е", "о",
    "у", "ю", "я", "ь",
)


@dataclass
class Unit:
    """Одно утверждение контракта: секция, текст единицы, основы и слова."""
    section: str
    text: str
    tokens: frozenset[str]
    words: tuple[str, ...]


@dataclass
class Match:
    """Исход одного утверждения базиса."""
    unit: Unit
    coverage: float
    best: str
    best_coverage: float
    missing: list[str] = field(default_factory=list)


def force_utf8_output() -> None:
    """Идиома cli-utf8: UTF-8 на обоих потоках, неэнкодимое — эскейпами;
    поток без `reconfigure` (переопределён тестом) не трогается."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def split_sections(text: str) -> list[tuple[str, str]]:
    """Секции документа: заголовок `## ` (без `##`) и тело до следующей."""
    sections: list[tuple[str, list[str]]] = []
    current: list[str] | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            if current is not None:
                sections.append((current[0], "\n".join(current[1:])))
            current = [line[3:].strip()]
        elif current is not None:
            current.append(line)
    if current is not None:
        sections.append((current[0], "\n".join(current[1:])))
    return [(title, body) for title, body in sections]


def is_contract_section(title: str) -> bool:
    lowered = title.lower()
    return any(lowered.startswith(head.lower()) for head in CONTRACT_HEADS)


def is_addendum_section(title: str) -> bool:
    lowered = title.lower()
    return any(lowered.startswith(head.lower()) for head in ADDENDUM_HEADS)


def _blocks(body: str) -> list[str]:
    """Блоки секции: пункт списка (с продолжениями), строка таблицы, абзац."""
    blocks: list[str] = []
    current: list[str] = []
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        starts_item = bool(BULLET_RE.match(stripped))
        is_table = stripped.startswith("|")
        if (starts_item or is_table) and current:
            blocks.append("\n".join(current))
            current = []
        current.append(stripped)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _table_decision(block: str) -> str | None:
    """Строка таблицы решений: вторая ячейка (первая — номер)."""
    cells = [cell.strip() for cell in CELL_SPLIT_RE.split(block.strip())]
    if cells and cells[0] == "":
        cells = cells[1:]
    if cells and cells[-1] == "":
        cells = cells[:-1]
    if len(cells) < 3:
        return None
    if not re.fullmatch(r"\d+", cells[0].replace("*", "").strip()):
        return None
    return cells[1]


def assertion_text(block: str) -> str:
    """Текст утверждения без разметки, придатков и дат."""
    text = _table_decision(block) or BULLET_RE.sub("", block)
    text = LINK_RE.sub(r"\1", text)
    text = APPENDIX_RE.split(text)[0]
    text = MARK_RE.sub("", text)
    text = ISO_DATE_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def stem(word: str) -> str:
    """Грубая основа слова: срезает частые русские окончания у длинных."""
    if len(word) <= 5:
        return word
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[:-len(suffix)]
    return word


def content_words(text: str) -> tuple[str, ...]:
    """Содержательные слова в порядке текста: без стоп-слов, уникальные."""
    lowered = text.lower().replace("ё", "е")
    return tuple(dict.fromkeys(
        word for word in WORD_RE.findall(lowered)
        if len(word) > 1 and word not in STOPWORDS))


def content_tokens(text: str) -> frozenset[str]:
    """Содержательные слова как основы: единица сравнения."""
    return frozenset(stem(word) for word in content_words(text))


def extract_units(text: str) -> list[Unit]:
    """Утверждения контрактной зоны и применённых приписок.

    Шапка таблицы и её разделитель утверждениями не являются; строки
    данных — являются (решение — вторая ячейка)."""
    units: list[Unit] = []
    for title, body in split_sections(text):
        if not (is_contract_section(title) or is_addendum_section(title)):
            continue
        previous_was_table = False
        for block in _blocks(body):
            flat = re.sub(r"\s+", "", block)
            is_table = block.lstrip().startswith("|")
            separator = bool(re.fullmatch(r"\|[:|-]+\|", flat))
            header = is_table and not previous_was_table
            if is_table and (separator or header):
                previous_was_table = True
                continue
            previous_was_table = is_table
            # Строка таблицы решений — одно утверждение; пункт списка и
            # абзац — набор утверждений-предложений.
            table_row = block.lstrip().startswith("|")
            for part in ([block] if table_row else SENTENCE_RE.split(block)):
                assertion = assertion_text(part)
                if not assertion or len(assertion) < 8:
                    continue
                units.append(Unit(section=title, text=assertion,
                                  tokens=content_tokens(assertion),
                                  words=content_words(assertion)))
    return [unit for unit in units if unit.tokens]


def _section_title_matches(title: str, needle: str) -> bool:
    """Секция совпадает по префиксу заголовка, а не целиком."""
    return title.lower().startswith(needle.strip().lower())


def parse_subtract(path: Path) -> list[tuple[str, str, str]]:
    """Строки выведения: (путь, вид, значение)."""
    rules: list[tuple[str, str, str]] = []
    for number, raw in enumerate(path.read_text("utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("::")]
        if len(parts) != 3 or parts[1] not in ("section", "text") or not parts[2]:
            raise ValueError(f"{path}:{number}: ожидается "
                             "«путь :: section|text :: значение»")
        rules.append((parts[0], parts[1], parts[2]))
    return rules


def apply_subtract(units: list[Unit], rules: list[tuple[str, str, str]],
                   spec: str) -> tuple[list[Unit], list[tuple[str, str, str]],
                                       list[str], int]:
    """База без выведенных единиц, применённые правила, неприменимые и
    число выведенных единиц (правило может снять несколько утверждений)."""
    dropped: set[int] = set()
    applied: list[tuple[str, str, str]] = []
    unused: list[str] = []
    for rule_spec, kind, value in rules:
        if rule_spec not in ("*", spec):
            continue
        hits: list[int] = []
        for index, unit in enumerate(units):
            if kind == "section":
                matched = _section_title_matches(unit.section, value)
            else:
                matched = value.lower() in unit.text.lower()
            if matched:
                hits.append(index)
        if not hits:
            # Правило «*» проверяется на неприменимость один раз на весь
            # прогон: в этой спеке ему просто нечего снимать.
            if rule_spec != "*":
                unused.append(f"{kind}: {value}")
            continue
        dropped.update(hits)
        applied.append((rule_spec, kind, value))
    kept = [unit for index, unit in enumerate(units) if index not in dropped]
    return kept, applied, unused, len(dropped)


def compare(base: list[Unit], live: list[Unit], threshold: float) -> list[Match]:
    """Покрытие каждого утверждения базиса словами действующего контракта."""
    live_tokens = [unit.tokens for unit in live]
    union = frozenset().union(*live_tokens) if live_tokens else frozenset()
    results: list[Match] = []
    for unit in base:
        hit = unit.tokens & union
        coverage = len(hit) / len(unit.tokens) if unit.tokens else 1.0
        best, best_hit = "", -1
        for other in live:
            overlap = len(unit.tokens & other.tokens)
            if overlap > best_hit:
                best, best_hit = other.text, overlap
        missing_stems = unit.tokens - union
        missing = sorted((word for word in unit.words
                          if stem(word) in missing_stems),
                         key=lambda word: (-len(word), word))
        results.append(Match(unit=unit, coverage=coverage, best=best,
                             best_coverage=max(best_hit, 0) / len(unit.tokens),
                             missing=missing))
    return results


def _excerpt(text: str, width: int = 78) -> str:
    """Короткая строка утверждения, безопасная в ячейке таблицы."""
    flat = re.sub(r"\s+", " ", text).strip().replace("|", "¦")
    return flat if len(flat) <= width else flat[:width - 1] + "…"


def _spec_paragraph(spec: str, results: list[Match], lost: list[Match],
                    applied: list[tuple[str, str, str]], details: bool,
                    live_texts: set[str], dropped_units: int) -> list[str]:
    changed = [match for match in results
               if match not in lost and match.unit.text not in live_texts]
    lines = [f"### {spec}", "",
             f"утверждений в базисе: {len(results)}; сохранено: "
             f"{len(results) - len(lost)}; потерь: {len(lost)}; "
             f"текст изменён: {len(changed)}; "
             f"выведено: {dropped_units} утверждений "
             f"({len(applied)} правил)", ""]
    if applied:
        lines += ["Выведено из базиса:", ""]
        lines += [f"- {kind}: {value}" for _, kind, value in applied]
        lines.append("")
    if lost:
        lines += ["| потерянное утверждение | покрытие | потерянные слова |",
                  "|---|---|---|"]
        for match in lost:
            words = ", ".join(match.missing[:6])
            lines.append(f"| {_excerpt(match.unit.text)} | "
                         f"{match.coverage:.2f} | {words} |")
        lines.append("")
    if details and changed:
        lines += ["| было | стало | покрытие | связность |",
                  "|---|---|---|---|"]
        for match in changed:
            lines.append(f"| {_excerpt(match.unit.text, 64)} | "
                         f"{_excerpt(match.best, 64)} | {match.coverage:.2f} | "
                         f"{match.best_coverage:.2f} |")
        lines.append("")
    return lines


def _git_show(ref: str, spec: str) -> str:
    result = subprocess.run(["git", "show", f"{ref}:{spec}"],
                            capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        raise RuntimeError(f"git show {ref}:{spec}: "
                           f"{detail[-1] if detail else 'ошибка git'}")
    return result.stdout


def main(argv: list[str] | None = None) -> int:
    force_utf8_output()
    parser = argparse.ArgumentParser(
        prog="assertion_diff",
        description="Сохранность контракта спеки: assertion-diff базы и "
                    "действующего текста.")
    parser.add_argument("--before", required=True,
                        help="коммит базиса «до» (эффективный контракт)")
    parser.add_argument("--subtract",
                        help="файл выведения клауз из базиса")
    parser.add_argument("--threshold", type=float, default=0.7,
                        help="порог покрытия утверждения, 0 < порог ≤ 1 "
                             "(по умолчанию 0.7)")
    parser.add_argument("--details", action="store_true",
                        help="таблица изменённых утверждений «было/стало»")
    parser.add_argument("--report",
                        help="записать markdown-отчёт по спекам в файл")
    parser.add_argument("specs", nargs="+", help="пути спек в рабочем дереве")
    args = parser.parse_args(argv)

    if not 0.0 < args.threshold <= 1.0:
        print(f"assertion_diff: порог покрытия вне (0, 1]: "
              f"{args.threshold}", file=sys.stderr)
        return 2
    rules: list[tuple[str, str, str]] = []
    if args.subtract:
        try:
            rules = parse_subtract(Path(args.subtract))
        except (OSError, UnicodeDecodeError, ValueError) as error:
            print(f"assertion_diff: файл выведения не читается: {error}",
                  file=sys.stderr)
            return 2

    known_specs = set(args.specs)
    for rule_spec, _kind, _value in rules:
        if rule_spec != "*" and rule_spec not in known_specs:
            print(f"assertion_diff: правило выведения адресовано спеке, "
                  f"которой нет в аргументах: {rule_spec}", file=sys.stderr)
            return 2
    report: list[str] = ["# assertion-diff — сохранность контракта", "",
                         f"базис: `{args.before}`; порог покрытия: "
                         f"{args.threshold}", ""]
    failed = False
    star_applied = False
    for spec in args.specs:
        try:
            before_text = _git_show(args.before, spec)
            live_text = Path(spec).read_text("utf-8")
        except (OSError, UnicodeDecodeError, RuntimeError) as error:
            print(f"assertion_diff: {error}", file=sys.stderr)
            return 2
        base = extract_units(before_text)
        base, applied, unused, dropped_units = apply_subtract(base, rules, spec)
        if unused:
            print(f"assertion_diff: {spec}: правило выведения не совпало "
                  f"ни с одной единицей: {unused[0]}", file=sys.stderr)
            return 2
        live = extract_units(live_text)
        results = compare(base, live, args.threshold)
        lost = [match for match in results if match.coverage < args.threshold]
        failed = failed or bool(lost)
        star_applied = star_applied or any(
            rule_spec == "*" for rule_spec, _kind, _value in applied)
        report += _spec_paragraph(spec, results, lost, applied, args.details,
                                  {unit.text for unit in live}, dropped_units)
        for match in lost:
            print(f"✗ {spec} :: {match.coverage:.2f} :: "
                  f"{_excerpt(match.unit.text, 100)}")
    if any(rule_spec == "*" for rule_spec, _kind, _value in rules) \
            and not star_applied:
        print("assertion_diff: правило «*» не совпало ни с одной единицей "
              "ни в одной спеке", file=sys.stderr)
        return 2
    if args.report:
        try:
            Path(args.report).write_text("\n".join(report) + "\n", "utf-8")
        except OSError as error:
            print(f"assertion_diff: отчёт не записан: {error}", file=sys.stderr)
            return 2
        print(f"отчёт: {args.report}")
    if failed:
        print("потери утверждений: есть")
        return 1
    print("потери утверждений: нет")
    return 0


if __name__ == "__main__":
    sys.exit(main())