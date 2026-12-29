#!/usr/bin/env python3
"""doctor.py — проверка установки контура 1С на DSH и самого проекта.

Разделы (в `--json` — одноимённые поля):
  bundle  — пакет `dsh-1c-contour` стоит в профиле DSH, строка его патча
            (хост-плагин гейтов и доставки) применена, сборка `lib/` на месте;
  delivery — доставка хост-плагином поверх любого пресета: пресета-копии
            `preset-1c` в патче нет; умолчание `1c` — миграционный хвост (WARN);
  skills  — 16 контурных скиллов и 3 команды в пакете, пользовательских
            копий-затенений нет;
  mcp     — плагин Unica в профиле, `1c-testpilot`, `1c-db` (+ инстансы),
            `1c-kd` из проектных входов и их живость; факт url
            (`contour.local.json`: свой root/чужой/без root) и объявленный
            `db-share` (владелец, realpath, git-ignore);
  layout  — раскладка проекта: канон `.dsh/1c` и промежуточная `.dsh`;
  project — `v8project.yaml`, платформа, обязательный минимум топологии,
            `build/out`, движок стиля, запись в реестре проектов;
  state   — корень состояния контура, замки инфобаз, журнал гейтов.

С `--fix` после проверок применяется механическая конвергенция проекта к
эталону чистой установки (раздел `fix`): унаследованный local в git-ворктри,
пины ibcmd, раскладка build/out, просроченные замки, остановка
дизайнер-агентов и осиротевших DESIGNER в границах проекта, публикация
ibsrv. Без `--fix` doctor read-only.

Реестр проектов (`projects.json` в корне состояния) ведётся при переводе
парка; doctor сверяет запись с фактом и дописывает в неё свой результат.

Выход: 0 — FAIL нет (WARN допустимы), 1 — есть FAIL. `--json` печатает
только JSON: у каждого раздела есть `status` (`ok`/`warn`/`fail`) и `code`
(`bundle.missing`, `mcp.db-down` и т. п.) — по ним проверка машинная.

Запуск: python3 doctor.py [project-root] [--json] [--no-ping] [--profile NAME]
        [--fix]
"""
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contour_paths import (  # noqa: E402
	INPUTS,
	LAYOUT_DIRS,
	REGISTRY,
	actual_db_url,
	channel_url,
	contour_of,
	db_effective_url,
	db_share_of,
	find_input,
	is_worktree,
	kd_url,
	load_json,
	local_fact,
	parse_instances_at,
	parse_profiles,
	read_text,
	resolve_db,
	resolve_db_share,
	resolve_testpilot_python,
	state_root,
	TESTPILOT_INSTALL_HINT,
	TESTPILOT_MODULES,
	update_registry,
)
import mcp_channel  # noqa: E402
from unica_versions import load as load_unica_versions  # noqa: E402
import ib_lock  # noqa: E402
import topology_fix  # noqa: E402
import unica_bundle  # noqa: E402

BUNDLE = "dsh-1c-contour"
PLUGIN_ROW = "1c-contour"
PRESET_ROW = "preset-1c"  # пресет-копия старой архитектуры: её наличие — FAIL
LEGACY_PRESET = "1c"
# Версии поставки Юники — unica.yaml в корне пакета (scripts/unica_versions.py).
# Скиллов в бандле плагина Unica — 50: неполный корпус означает недопоставку.
UNICA_SKILLS = 50

# Контурные скиллы пакета: состав — доставка контура; 16-й, `1c-bsp-api`,
# добавлен юнитом bsp-api-index (Т5 нёс 15).
CONTOUR_SKILLS = {
	"1c-bsl-review-standards", "1c-bsp-api", "1c-contour", "1c-db-data",
	"1c-ibcmd-delivery", "1c-ibsrv-publish", "1c-kd-rules",
	"1c-project-bootstrap", "1c-project-layout", "1c-test-contour",
	"1c-testpilot", "1c-unica-artifacts", "1c-unica-worktree",
	"kd2-exchange-pitfalls", "kd2-rules-build", "kd3-rules",
}
CONTOUR_COMMANDS = {"1c-bootstrap", "1c-doctor", "1c-test"}
SECTION_ORDER = ("bundle", "delivery", "skills", "mcp", "layout", "project", "state")
TAGS = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}


def parse_version(text: str):
	parts = []
	for chunk in text.replace("-", ".").split("."):
		if chunk.isdigit():
			parts.append(int(chunk))
		else:
			break
	return parts or [0]


def version_ge(a: str, b: str) -> bool:
	pa, pb = parse_version(a), parse_version(b)
	length = max(len(pa), len(pb))
	pa += [0] * (length - len(pa))
	pb += [0] * (length - len(pb))
	return pa >= pb


class Report:
	"""Сбор разделов: человеческие строки и машинный отчёт одного вида."""

	def __init__(self, as_json: bool):
		self.as_json = as_json
		self.status = "ok"
		self.sections = {
			name: {"status": "ok", "code": f"{name}.ok", "message": "", "messages": []}
			for name in SECTION_ORDER
		}

	def _add(self, level: str, name: str, message: str, code=None, **fields):
		section = self.sections.setdefault(
			name, {"status": "ok", "code": f"{name}.ok", "message": "", "messages": []})
		# FAIL старше WARN: код раздела — за первой серьёзной причиной,
		# а WARN не перебивает уже названный FAIL.
		was = section["status"]
		if level == "fail":
			section["status"] = "fail"
		elif level == "warn" and was == "ok":
			section["status"] = "warn"
		if code and (level == "fail" and was != "fail" or level == "warn" and was == "ok"):
			section["code"] = code
			section["message"] = message
		elif section["code"] == f"{name}.ok":
			# Строка без проблемы: сводка обновляется, причина WARN/FAIL — нет.
			section["message"] = message
		section["messages"].append(message)
		section.update(fields)
		if not self.as_json:
			print(f"{TAGS[level]} {name}: {message}")

	def ok(self, name: str, message: str, code=None, **fields):
		self._add("ok", name, message, code, **fields)

	def warn(self, name: str, message: str, code=None, **fields):
		self._add("warn", name, message, code, **fields)

	def fail(self, name: str, message: str, code=None, **fields):
		self._add("fail", name, message, code, **fields)

	def _names(self):
		"""Разделы отчёта: `fix` добавляется только прогоном с --fix."""
		names = list(SECTION_ORDER)
		if "fix" in self.sections:
			names.append("fix")
		return names

	def verdict(self):
		"""`(status, exit)` по разделам: FAIL старше WARN, WARN старше ok."""
		statuses = [self.sections[name]["status"] for name in self._names()]
		if "fail" in statuses:
			return "fail", 1
		if "warn" in statuses:
			return "warn", 0
		return "ok", 0

	def finish(self, root: Path, dsh_home: Path) -> int:
		status, code = self.verdict()
		self.status = status
		names = self._names()
		statuses = [self.sections[name]["status"] for name in names]
		failed = sum(1 for item in statuses if item == "fail")
		warned = sum(1 for item in statuses if item == "warn")
		if self.as_json:
			payload = {
				"root": str(root),
				"dshHome": str(dsh_home),
				"status": status,
				"exit": code,
				**{name: self.sections[name] for name in names},
			}
			print(json.dumps(payload, ensure_ascii=False, indent=2))
		else:
			print()
			if code:
				print(f"итог: {failed} FAIL, {warned} WARN")
			else:
				print(f"итог: зелёный ({warned} WARN)")
		return code


# ── патч-файлы профиля и bundle ─────────────────────────────────────────────

def patch_rows(text: str) -> dict:
	"""Строки patch-файла: `id` → текст блока.

	Cordis-патч — YAML-список, но doctor читает только идентификаторы
	строк и скаляры в них; полноценный YAML-разбор тут не нужен и тянет
	зависимость. Блок кончается на строке с отступом не глубже заголовка.
	"""
	rows: dict = {}
	current_id, base_indent, in_config, lines = None, 0, False, []
	for line in text.splitlines():
		match = re.match(r"^(\s*)-\s+id:\s*['\"]?([^'\"\s#]+)", line)
		indent = len(line) - len(line.lstrip())
		# Вложенная строка `- id:` в `config:` — ребенок текущей строки,
		# а не новая строка патча (у пресета так объявлены плагины).
		if match and not (in_config and indent > base_indent):
			if current_id is not None:
				rows[current_id] = "\n".join(lines)
			current_id = match.group(2)
			base_indent = len(match.group(1))
			in_config = False
			lines = [line]
			continue
		if current_id is None:
			continue
		if re.match(r"^\s+(insert|config):\s*$", line):
			in_config = True
		lines.append(line)
	if current_id is not None:
		rows[current_id] = "\n".join(lines)
	return rows


def config_block(block: str) -> str:
	"""Текст под `config:` строки патча (пусто — ключа нет)."""
	lines = block.splitlines()
	for index, line in enumerate(lines):
		if re.match(r"^\s+config:\s*$", line):
			return "\n".join(lines[index + 1:])
	return ""


def scalar(text: str, key: str) -> str:
	"""Скаляр верхнего уровня блока: кавычки и inline-комментарий сняты."""
	match = re.search(rf"(?m)^\s*{re.escape(key)}:\s*(.+)$", text)
	if not match:
		return ""
	raw = match.group(1).strip()
	if raw[:1] in ("'", '"'):
		end = raw.find(raw[0], 1)
		return raw[1:end] if end > 0 else raw[1:]
	return raw.split("#", 1)[0].strip()


def profile_rows(dsh_home: Path) -> list:
	"""Профили DSH: манифест, зависимости и состав bundle."""
	base = Path(dsh_home) / "profiles"
	if not base.is_dir():
		return []
	rows = []
	for path in sorted(base.iterdir()):
		if not path.is_dir() or path.name == "node_modules":
			continue
		manifest, manifest_error = load_json(path / "package.json")
		manifest = manifest or {}
		dependencies = manifest.get("dependencies")
		dependencies = dependencies if isinstance(dependencies, dict) else {}
		profile = (manifest.get("dsh") or {}).get("profile") or {}
		bundles = profile.get("bundles") if isinstance(profile, dict) else []
		bundles = bundles if isinstance(bundles, list) else []
		rows.append({
			"name": path.name,
			"dir": path,
			"dependency": BUNDLE in dependencies,
			"bundle": BUNDLE in bundles,
			"bundles": [str(item) for item in bundles],
			"error": manifest_error,
		})
	return rows


def patch_selected_default(dsh_home: Path, profile_dir: Path):
	"""Пресет по умолчанию для новых сессий: `selectedDefault` реестра.

	Настройка живёт в patch-документе профиля (его правит редактор
	конфигурации), home-слой применяется последним. Нет строки — `None`.
	"""
	selected = None
	for path in (Path(profile_dir) / "cordis.patch.yml", Path(dsh_home) / "cordis.patch.yml"):
		text = read_text(path)
		if text is None:
			continue
		block = patch_rows(text).get("agent-preset-registry")
		if block is None:
			continue
		value = scalar(config_block(block), "selectedDefault")
		if value:
			selected = value
	return selected


# ── 1. bundle ───────────────────────────────────────────────────────────────

def check_bundle(report: Report, dsh_home: Path, profile_arg: str):
	"""Пакет в профиле, строки патча, сборка. Возвращает основной пакет."""
	rows = profile_rows(dsh_home)
	if not rows:
		report.fail("bundle", f"профили DSH не найдены: {Path(dsh_home) / 'profiles'} — "
		            "проверь DSH_HOME или установку DSH", code="bundle.no-profiles")
		return {}
	candidates = rows
	if profile_arg:
		candidates = [row for row in rows if row["name"] == profile_arg]
		if not candidates:
			report.fail("bundle", f"профиль {profile_arg} не найден: есть "
			            + ", ".join(row["name"] for row in rows), code="bundle.no-profile")
			return {}
	for row in candidates:
		if row.get("error"):
			report.fail("bundle", f"профиль {row['name']}: манифест не читается "
			            f"({row['error']}) — состав bundle неизвестен",
			            code="bundle.manifest")
	installed = [row for row in candidates if row["dependency"] or row["bundle"]]
	if not installed:
		where = f"профиле {profile_arg}" if profile_arg else "ни одном профиле"
		report.fail("bundle", f"{BUNDLE} не установлен в {where} "
		            f"({', '.join(row['name'] for row in candidates)}) — ставится "
		            "install_bundle плагин-менеджера", code="bundle.missing")
		return {}
	primary = {}
	for row in installed:
		if not row["bundle"]:
			report.fail("bundle", f"профиль {row['name']}: {BUNDLE} в зависимостях, но "
			            "не в dsh.profile.bundles — патч bundle не применён "
			            "(переустанови bundle)", code="bundle.not-enabled")
			continue
		package = row["dir"] / "node_modules" / BUNDLE
		if not package.is_dir():
			report.fail("bundle", f"профиль {row['name']}: {BUNDLE} в bundles, но пакет "
			            f"не установлен ({package})", code="bundle.unresolved")
			continue
		package = package.resolve()
		manifest, manifest_error = load_json(package / "package.json")
		if manifest_error:
			report.fail("bundle", f"{BUNDLE} ({package}): манифест не читается "
			            f"({manifest_error}) — пакет битый", code="bundle.manifest")
			continue
		manifest = manifest or {}
		version = str(manifest.get("version") or "0")
		patch_rel = (manifest.get("dsh") or {}).get("bundle") or {}
		patch_rel = patch_rel.get("patch") if isinstance(patch_rel, dict) else None
		patch_path = package / str(patch_rel) if patch_rel else None
		patch_text = read_text(patch_path) if patch_path is not None else None
		if patch_text is None:
			report.fail("bundle", f"{BUNDLE} {version} ({package}): патч bundle не найден "
			            f"({patch_path or 'dsh.bundle.patch не объявлен'})",
			            code="bundle.no-patch")
			continue
		ids = sorted(patch_rows(patch_text))
		missing = [row_id for row_id in (PLUGIN_ROW,) if row_id not in ids]
		unbuilt = [str(item.relative_to(package)) for item in
		           (package / "lib" / "index.js", package / "lib" / "delivery" / "index.js")
		           if not item.is_file()]
		if missing:
			report.fail("bundle", f"{BUNDLE} {version}: в патче нет строк "
			            f"{', '.join(missing)} — плагин или пресет не поднимется",
			            code="bundle.row-missing")
		if unbuilt:
			report.fail("bundle", f"{BUNDLE} {version}: сборка не выполнена — нет "
			            f"{', '.join(unbuilt)} (pnpm build)", code="bundle.unbuilt")
		if not missing and not unbuilt:
			report.ok("bundle", f"{BUNDLE} {version} — профиль {row['name']}; строки "
			          f"{', '.join(ids)}; пакет {package}")
		if not primary:
			primary = {
				"profile": row["name"],
				"profileDir": row["dir"],
				"package": package,
				"version": version,
				"patch": patch_path,
				"rows": ids,
			}
	if primary:
		report.sections["bundle"].update({
			"profile": primary["profile"],
			"version": primary["version"],
			"dir": str(primary["package"]),
			"rows": primary["rows"],
			"profiles": [row["name"] for row in installed],
		})
	return primary


# ── 2. delivery ─────────────────────────────────────────────────────────────

def check_delivery(report: Report, dsh_home: Path, bundle: dict):
	"""Доставка хост-плагином: пресета-копии нет, умолчание не требуется."""
	if not bundle:
		report.fail("delivery", "доставка не проверена: пакет bundle не найден — "
		            "сначала установи bundle", code="delivery.unchecked")
		return
	rows = patch_rows(read_text(bundle["patch"]) or "")
	if PRESET_ROW in rows:
		report.fail("delivery", f"патч bundle всё ещё объявляет {PRESET_ROW} — "
		            "пресет-копия старой архитектуры; поставка host-delivery несёт "
		            "одну хост-строку 1c-contour (обнови бандл и пересобери lib/)",
		            code="delivery.preset-copy")
		return
	selected = patch_selected_default(dsh_home, bundle["profileDir"])
	report.sections["delivery"].update({
		"row": PLUGIN_ROW,
		"default": selected,
	})
	if selected == LEGACY_PRESET:
		report.warn("delivery", f"умолчание профиля {LEGACY_PRESET} — хвост старой "
		            "архитектуры: доставка теперь хост-плагин поверх любого пресета "
		            "и умолчания не требует; сними строку agent-preset-registry "
		            "или верни умолчание профиля", code="delivery.stale-default")
	else:
		report.ok("delivery", "доставка хост-плагином 1c-contour: любой пресет "
		          "в cwd 1С-проекта получает скиллы и MCP; пресета-копии нет")


# ── 3. skills ───────────────────────────────────────────────────────────────

def check_skills(report: Report, dsh_home: Path, bundle: dict, root: Path):
	"""16 контурных скиллов, 3 команды и затенения в пользовательских корнях."""
	if not bundle:
		report.fail("skills", "скиллы не проверены: пакет bundle не найден",
		            code="skills.unchecked")
		return
	package = bundle["package"]
	skills_dir = package / "skills"
	found = {path.name for path in skills_dir.iterdir()
	         if (path / "SKILL.md").is_file()} if skills_dir.is_dir() else set()
	missing = sorted(CONTOUR_SKILLS - found)
	extra = sorted(found - CONTOUR_SKILLS)
	report.sections["skills"].update({
		"expected": len(CONTOUR_SKILLS),
		"found": len(found),
		"missing": missing,
		"extra": extra,
	})
	if not found:
		report.fail("skills", f"контурных скиллов нет: каталог {skills_dir} пуст или "
		            "не собран — сессия 1С-проекта останется без знания контура",
		            code="skills.none")
	elif missing:
		report.fail("skills", f"нет контурных скиллов: {', '.join(missing)} — "
		            f"в пакете {len(found)} из {len(CONTOUR_SKILLS)}", code="skills.incomplete")
	elif extra:
		report.warn("skills", f"сверх состава {len(CONTOUR_SKILLS)} в каталоге: "
		            f"{', '.join(extra)} — проверь, что это намеренно",
		            code="skills.extra")
	else:
		report.ok("skills", f"{len(found)} контурных скиллов — состав совпадает")

	commands_dir = package / "commands"
	commands = {path.stem for path in commands_dir.glob("*.md")} if commands_dir.is_dir() else set()
	commands_missing = sorted(CONTOUR_COMMANDS - commands)
	report.sections["skills"]["commands"] = len(commands)
	if commands_missing:
		report.warn("skills", f"нет команд /{', /'.join(commands_missing)} — "
		            f"в пакете {len(commands)} из {len(CONTOUR_COMMANDS)}",
		            code="skills.commands")
	else:
		report.ok("skills", f"{len(commands)} команды /1c-* на месте")

	shadows = []
	for user_root in (Path(dsh_home) / "skills", Path.home() / ".agents" / "skills",
	                  Path(root) / ".dsh" / "skills", Path(root) / ".agents" / "skills"):
		for name in sorted(CONTOUR_SKILLS):
			if (user_root / name / "SKILL.md").is_file():
				shadows.append(str(user_root / name))
	report.sections["skills"]["shadows"] = shadows
	if shadows:
		report.fail("skills", "копии контурных скиллов затеняют пакетные "
		            f"(пользовательские или проектные): {', '.join(shadows)} — удали "
		            "(поставщик — bundle)", code="skills.shadowed")


# ── 4. mcp ──────────────────────────────────────────────────────────────────

def masked_contour(info: dict) -> dict:
	"""Контур для вывода: строка подключения без Usr/Pwd (quote-aware).

	Маска — `ib_lock.without_credentials`, тот же носитель правила, что у
	стартера и гейта: `;` внутри кавычек сегмент не режет, хвост пароля не
	печатается ни в `--json`, ни в тексте.
	"""
	result = dict(info)
	connection = result.get("connection")
	if isinstance(connection, str) and connection:
		result["connection"] = ib_lock.without_credentials(connection)
	return result


def read_project(root: Path) -> dict:
	"""Проектные входы MCP-записей: contour, local-слой, инстансы."""
	problems = []

	def read_layout_json(relative: str):
		hit = find_input(root, relative)
		if hit is None:
			return {}, None, None
		path, label = hit
		data, error = load_json(path)
		if error:
			return {}, path, f"{label}: {error}"
		return data or {}, path, None

	contour, contour_path, contour_error = read_layout_json("contour.json")
	local, local_path, local_error = read_layout_json("contour.local.json")
	problems.extend(item for item in (contour_error, local_error) if item)
	# Привязка дерева читается этими же файлами (ib_lock): не-UTF8 вход —
	# причина вердикта, а не traceback и не молчаливое «база не объявлена».
	for name in ("v8project.local.yaml", "v8project.yaml"):
		path = root / name
		if path.is_file() and read_text(path) is None:
			problems.append(f"{name}: не читается (UTF-8)")
	instances, instances_path = [], None
	hit = find_input(root, "db-instances.yaml")
	if hit is not None:
		instances_path = hit[0]
		try:
			instances = parse_instances_at(hit[0])
		except (OSError, ValueError) as error:
			problems.append(str(error))
	decision = resolve_db(root)
	db_url = None if decision.get("kind") == "skip" \
		else db_effective_url(decision)
	return {
		"contour": contour,
		"contourPath": contour_path,
		"local": local,
		"localPath": local_path,
		# Битый local уже назван в mcp.records; вердикты по нему не
		# выдумываются — файл не прочитан, root неизвестен.
		"localUnreadable": local_error is not None,
		"share": db_share_of(root),
		"instances": instances,
		"instancesPath": instances_path,
		"problems": problems,
		# Адрес — типизированный исход правила дерева (contour_paths.resolve_db):
		# отказ правила даёт None, остальные выходы MCP-записей не строятся.
		"dbDecision": decision,
		"dbUrl": db_url,
		"kdUrl": kd_url(contour),
		# Правило контура читается тем же зеркалом, что гейт и стартер (Т4):
		# вердикты doctor по нему — Т5; в выводе — только факт, с маской
		# учётных данных.
		"contourInfo": masked_contour(contour_of(root)),
	}


SHARE_RELATIVE = f"{LAYOUT_DIRS[0]}/db-share"
PROJECT_MARKERS = ("v8project.yaml", "v8project.local.yaml",
                   "v8project.test.local.yaml")


def _is_project_root(root: Path) -> bool:
	"""Корень — сам проект 1С, а не каталог внутри чужого (resolveProject).

	Зеркало `resolveProject` (src/paths.ts): канон `.dsh/1c/contour.json`,
	маркер `v8project*` либо пара `.dsh` + `src`. Шаринг на каталог внутри
	проекта недействителен: владельцем объявляется корень дерева.
	"""
	if (root / LAYOUT_DIRS[0] / "contour.json").is_file():
		return True
	if any((root / marker).is_file() for marker in PROJECT_MARKERS):
		return True
	return (root / ".dsh").is_dir() and (root / "src").is_dir()


def _git(root: Path, *args: str):
	"""git в корне проекта; `None` — git не запустился (нет бинаря/таймаут)."""
	try:
		return subprocess.run(["git", "-C", str(root), *args],
		                      capture_output=True, text=True, timeout=10)
	except (OSError, subprocess.TimeoutExpired):
		return None


def _git_share_state(root: Path, relative: str):
	"""`(tracked, ignored)` для `db-share`: True/False/None (не проверить).

	Носитель правила git-ignore — git, как в `init_worktree.sh`
	(`check-ignore`); вне репозитория или без git возвращается `None`, и
	doctor честно предупреждает вместо догадки по тексту `.gitignore`.
	"""
	tracked_result = _git(root, "ls-files", "--error-unmatch", "--", relative)
	tracked = tracked_result is not None and tracked_result.returncode == 0
	ignored_result = _git(root, "check-ignore", "-q", relative)
	ignored = None if ignored_result is None \
		or ignored_result.returncode not in (0, 1) \
		else ignored_result.returncode == 0
	return tracked, ignored


def check_contour_local(report: Report, root: Path, project: dict) -> None:
	"""Вердикты `contour.local.json` по идентичности дерева.

	Свой root — ok (факт проверен); чужой — FAIL `contour.foreign-local` с
	обоими путями и рецептом; без root в ворктри — FAIL
	`contour.local-no-root` (унаследованная копия), в основном дереве —
	WARN: до перезапуска стенда факт недействителен, доставка монтирует
	желаемый url. В `project.local` уходит `{root, verified}` для `--json`.
	"""
	present = project.get("localPath") is not None \
		and not project.get("localUnreadable")
	fact = local_fact(root, project.get("local") or {}, present)
	project["localInfo"] = {"root": fact["root"],
	                        "verified": fact["verified"]}
	if fact["kind"] == "absent":
		return
	path = project.get("localPath")
	tree = str(Path(root).resolve())
	if fact["kind"] == "foreign":
		recipe = (f"перезапусти стенд в этом дереве (scripts/start_1c_db.sh "
		          f"{tree}) — стартер перепишет факт с root")
		if is_worktree(root):
			recipe += "; унаследованную копию удаляет doctor --fix"
		report.fail(
			"mcp",
			f"local принадлежит другому дереву ({path}): root в local — "
			f"{fact['root']}, корень дерева — {tree}; {recipe}",
			code="contour.foreign-local")
	elif fact["kind"] == "no-root":
		if is_worktree(root):
			report.fail(
				"mcp",
				f"local без root — унаследованная копия ({path}); факт "
				f"недействителен: подними стенд в этом дереве "
				f"(scripts/start_1c_db.sh {tree}) или удали файл: "
				f"doctor --fix",
				code="contour.local-no-root")
		else:
			report.warn(
				"mcp",
				f"local без root ({path}) — факт недействителен до "
				f"перезапуска стенда: доставка монтирует желаемый url; "
				f"перезапусти стенд — стартер перепишет факт с root",
				code="contour.local-no-root")
	else:
		# root совпал — ещё не факт: url обязан быть, а desired_url —
		# совпадать с желанием дерева (действительный факт Г1).
		actual = actual_db_url(project.get("contour") or {},
		                       project.get("local") or {}, root)
		decision = project.get("dbDecision") or {}
		if actual["kind"] == "own" and decision.get("cause") != "input-unreadable":
			report.ok("mcp", f"local: свой факт url (root {fact['root']} "
			          "совпал с деревом)", code="contour.local-ok")
		else:
			if actual["kind"] == "port-foreign":
				local_detail = (f"порт занят живым стендом дерева "
				                f"{actual.get('owner')}")
			elif actual["kind"] == "own":
				local_detail = "контур не читается — желаемый адрес не определить"
			else:
				local_detail = "url не записан или desired_url не совпал с желаемым"
			reason = decision.get("reason") or "адрес не разрешён"
			if decision.get("kind") == "skip":
				detail = reason if decision.get("cause") == "input-unreadable" \
					else f"{reason}; локальный факт: {local_detail}"
			else:
				detail = local_detail
			if is_worktree(root):
				if decision.get("kind") == "skip":
					next_step = (
						f"адрес 1c-db не разрешён — следующий шаг: подними "
						f"стенд своего дерева: bash "
						f'"$DSH_1C_ROOT/scripts/start_1c_db.sh" '
						f"{shlex.quote(tree)}")
				else:
					next_step = (
						f"адрес 1c-db разрешён другим источником — следующий "
						f"шаг: подними стенд в этом дереве: bash "
						f'"$DSH_1C_ROOT/scripts/start_1c_db.sh" '
						f"{shlex.quote(tree)}")
				report.fail(
					"mcp",
					f"local с root дерева недействителен ({path}): "
					f"{detail}; {next_step}",
					code="contour.local-stale")
			else:
				if decision.get("kind") == "skip":
					text = (
						f"local с root дерева недействителен ({path}): "
						f"{detail}; адрес 1c-db не разрешён — следующий шаг: "
						f"устрани причину отказа и перезапусти стенд — "
						f"стартер перепишет факт")
				elif decision.get("kind") == "desired":
					text = (
						f"local с root дерева недействителен ({path}): "
						f"{detail} — до перезапуска стенда доставка идёт "
						f"желаемым адресом; перезапусти стенд — стартер "
						f"перепишет факт")
				else:
					text = (
						f"local с root дерева недействителен ({path}): "
						f"{detail} — до перезапуска стенда доставка идёт "
						f"адресом {decision.get('url')}; перезапусти стенд — "
						f"стартер перепишет факт")
				report.warn("mcp", text, code="contour.local-stale")


def check_db_share(report: Report, root: Path, project: dict) -> None:
	"""Вердикты `.dsh/1c/db-share`: владелец, realpath, git-ignore.

	Владелец — существующий корень проекта 1С (не каталог внутри чужого),
	его факт или желание резолвится; битый/чужой/нерезолвящий share —
	FAIL с причиной. Строка принимается через realpath: путь по симлинку
	валиден, `root` в `--json` — realpath владельца. Git-ignore проверяется
	тем же `git check-ignore`, что в init: не покрыт — WARN с готовой
	строкой; файл уже в индексе git — FAIL (машино-локальный вход уехал в
	репозиторий).
	"""
	info = project.get("share") or {}
	project["shareInfo"] = {"kind": info.get("kind"), "root": info.get("root"),
	                        "line": info.get("line"), "tracked": False,
	                        "ignored": None}
	if info.get("kind") == "absent":
		return
	if info.get("kind") == "broken":
		report.fail(
			"mcp",
			f"db-share: {info.get('reason')} ({info.get('path')}); ожидалась "
			"одна абсолютная строка realpath корня дерева-владельца",
			code="contour.db-share-broken")
		return
	owner = info["root"]
	if owner == str(Path(root).resolve()):
		report.fail("mcp", f"db-share: владелец {owner} — само дерево; "
		            "шаринг объявляется на другое дерево",
		            code="contour.db-share-owner")
		return
	owner_path = Path(owner)
	if not owner_path.is_dir():
		report.fail("mcp", f"db-share: владелец {owner} не существует "
		            f"({info.get('path')})", code="contour.db-share-owner")
		return
	if not _is_project_root(owner_path):
		report.fail(
			"mcp",
			f"db-share: {owner} не проект 1С — нет .dsh/1c/contour.json и "
			f"v8project*.yaml в корне ({info.get('path')})",
			code="contour.db-share-owner")
		return
	try:
		owner_project = read_project(owner_path)
	except (OSError, UnicodeError, ValueError, RuntimeError) as error:
		# Нечитаемый вход владельца (включая не-UTF8 v8project.yaml) —
		# контурный вердикт, а не traceback диагностики.
		report.fail(
			"mcp",
			f"db-share: входы владельца {owner} не читаются: "
			f"{type(error).__name__}: {error}",
			code="contour.db-share-broken")
		return
	if owner_project["problems"]:
		report.fail(
			"mcp",
			f"db-share: входы владельца {owner} не читаются: "
			f"{'; '.join(owner_project['problems'])}",
			code="contour.db-share-broken")
		return
	# Годность владельца — типизированный исход общего правила, а не
	# собственный разбор факта владельца.
	share_decision = resolve_db_share(root)
	if share_decision.get("kind") != "share":
		reason = share_decision.get("reason") or "db-share не резолвится"
		if "владелец-ворктри" in reason:
			reason += (
				f"; подними стенд владельца: bash "
				f'"$DSH_1C_ROOT/scripts/start_1c_db.sh" {shlex.quote(owner)}')
			code = "contour.db-share-owner"
		elif share_decision.get("kind") == "absent":
			reason, code = "db-share не объявлен", "contour.db-share-broken"
		else:
			code = "contour.db-share-owner"
		report.fail("mcp", reason, code=code)
		return
	fact = actual_db_url(owner_project["contour"], owner_project["local"],
	                     owner_path)
	tracked, ignored = _git_share_state(root, SHARE_RELATIVE)
	project["shareInfo"].update({"tracked": tracked, "ignored": ignored})
	how = "факт" if fact["kind"] == "own" else "желание"
	message = (f"db-share: владелец {owner} — проект 1С, {how} резолвится "
	           f"({share_decision.get('url')})")
	path = info.get("path")
	if tracked:
		report.fail(
			"mcp",
			f"{message}; но файл {path} уже в git — машино-локальный вход "
			f"закоммичен: убери из индекса (git rm --cached) и добавь в "
			f".gitignore строку {SHARE_RELATIVE}",
			code="contour.db-share-tracked")
	elif ignored is True:
		report.ok("mcp", f"{message}; {path} покрыт git-ignore",
		          code="contour.db-share-ok")
	elif ignored is False:
		report.warn(
			"mcp",
			f"{message}; {path} не покрыт git-ignore — добавь строку в "
			f".gitignore: {SHARE_RELATIVE}",
			code="contour.db-share-not-ignored")
	else:
		report.warn(
			"mcp",
			f"{message}; git-ignore не проверен (нет git или проект не "
			f"git-репозиторий) — добавь строку в .gitignore: "
			f"{SHARE_RELATIVE}",
			code="contour.db-share-not-ignored")


def check_db_address(report: Report, root: Path, project: dict) -> None:
	"""Вердикт адреса 1c-db по типизированному исходу резолвера Г1.

	FAIL и `dbUrl: null` определяет отсутствие разрешённого дереву адреса,
	а не отсутствие `contour.local.json`. Отказ называет `realpath` корня
	и исполнимую команду подъёма своего стенда.
	"""
	decision = project.get("dbDecision") or {}
	if decision.get("kind") != "skip":
		return
	tree = str(Path(root).resolve())
	reason = decision.get("reason") or "адрес не разрешён"
	report.fail(
		"mcp",
		f"адрес 1c-db не разрешён для {tree}: {reason}; MCP-записи "
		f"1c-db* и пробы по ним не строятся; подними стенд своего дерева: "
		f'bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" {shlex.quote(tree)}',
		code="contour.db-address")


def migration_summary(report: Report, root: Path) -> None:
	"""Сколько деревьев/проектов ждут перезапуска стенда (local без root).

	Считаются текущее дерево и записи реестра проектов; строка одна, в
	разделе project. Это миграционная сводка парка после обновления:
	перезапуск стенда переписывает факт с root, до него local
	недействителен.
	"""
	roots = [str(Path(root).resolve())]
	data, error = load_json(registry_path())
	if error is None and isinstance(data, dict) \
			and isinstance(data.get("projects"), dict):
		roots.extend(item for item in data["projects"] if Path(item).is_dir())
	seen, waiting, broken = set(), [], []
	for item in roots:
		resolved = str(Path(item).resolve())
		if resolved in seen:
			continue
		seen.add(resolved)
		hit = find_input(resolved, "contour.local.json")
		if hit is None:
			continue
		local, error = load_json(hit[0])
		if error is not None or local is None:
			# Битый local парка не выпадает молча: он считается отдельно и
			# называется своим путём — иначе миграция врёт «ноль».
			broken.append(str(Path(hit[0]).resolve()))
			continue
		if local_fact(resolved, local, True)["kind"] == "no-root":
			waiting.append(resolved)
	wait = " — нет" if not waiting else f" — {', '.join(waiting)}"
	bad = "" if not broken else f" — {', '.join(broken)}"
	message = (f"миграция: ждут перезапуска стенда (local без root): "
	           f"{len(waiting)}{wait}; local не читается: "
	           f"{len(broken)}{bad}")
	if waiting or broken:
		report.warn("project", message + "; стартер перепишет факт с root "
		            "при подъёме стенда", code="project.migration-local")
	else:
		report.ok("project", message)


def http_alive(url: str, timeout: float = 3.0):
	"""Проба HTTP: (жив, подробность). 406 — норма для MCP на голом GET."""
	try:
		with urllib.request.urlopen(url, timeout=timeout) as response:
			return True, f"HTTP {response.status}"
	except urllib.error.HTTPError as error:
		# 400/405/406 — норма для MCP Streamable HTTP на голом GET (нет
		# Accept): сервер жив. 5xx — сервер сломан, а не «отвечает».
		if error.code < 500:
			return True, f"HTTP {error.code}" + (" (406 на GET без Accept — норма)"
			                                     if error.code == 406 else "")
		return False, f"HTTP {error.code}"
	except Exception as error:  # noqa: BLE001 — любая причина = «не отвечает»
		return False, type(error).__name__


def probe_channels(report: Report, project: dict) -> list:
	"""Каналы прокси: main и инстансы `db-instances.yaml`.

	Ответ 200 с `last_seen_at: null` — прокси жив, клиент 1С канал не
	опрашивает: вызов висит до 60 с, поэтому WARN `mcp.db-no-client`.
	Эндпоинт не прокси тулкита — проверка канала пропускается молча:
	вердикт живости не меняется.
	"""
	targets = [("1c-db", mcp_channel.main_channel(project["dbUrl"], project["contour"]))]
	targets.extend((f"1c-db-{instance['name']}",
	                instance["channel"] or instance["name"])
	               for instance in project["instances"])
	probed = []
	for server, channel in targets:
		payload = mcp_channel.probe(project["dbUrl"], channel)
		if payload is None or "last_seen_at" not in payload:
			# Эндпоинт общий для всех каналов: не прокси тулкита — проверка
			# канала пропускается целиком, doctor не ждёт таймаут на каждом.
			break
		last_seen = payload["last_seen_at"]
		probed.append({"server": server, "channel": channel,
		               "last_seen_at": last_seen})
		if last_seen is None:
			report.warn("mcp", f"{server}: канал {channel} — прокси жив, клиент 1С "
			            "канал не опрашивает: тулы есть, вызовы повиснут до "
			            "подключения клиента 1С (scripts/start_1c_db.sh)",
			            code="mcp.db-no-client")
	return probed


def check_unica_runtime_artifacts(report: Report, manifest: dict, cache: Path) -> None:
	"""Кэш рантаймов против манифеста бандла: каталог версии+sha, файлы и .ready.json.

	Старые версии в кэше не засчитываются: резолв Unica строгий по манифесту.
	"""
	artifacts = manifest.get("artifacts")
	artifacts = artifacts if isinstance(artifacts, dict) else {}
	target = unica_bundle.target()
	missing = []
	not_ready = []
	ready_names = []
	for name in ("unica", "bsl-analyzer", "v8-runner"):
		spec = artifacts.get(name)
		spec = spec if isinstance(spec, dict) else {}
		version = str(spec.get("version") or "")
		targets = spec.get("targets")
		tspec = targets.get(target) if isinstance(targets, dict) else None
		tspec = tspec if isinstance(tspec, dict) else {}
		asset = tspec.get("asset")
		asset_sha = str(asset.get("sha256") or "") if isinstance(asset, dict) else ""
		if not version or not asset_sha:
			# Неполную запись манифеста уже назвала проверка mcp.unica-version.
			continue
		base = cache / name / f"{version}--{asset_sha}" / target
		if not base.is_dir():
			missing.append(f"{name} {version} ({target}) — нет каталога {base}")
			continue
		problems = []
		files = tspec.get("files")
		for entry in files if isinstance(files, list) else []:
			rel = str(entry.get("path") or "") if isinstance(entry, dict) else ""
			if rel and not (base / rel).is_file():
				problems.append(f"нет файла {rel}")
		ready_path = base / ".ready.json"
		ready = None
		if ready_path.is_file():
			try:
				loaded = json.loads(ready_path.read_text(encoding="utf-8"))
				ready = loaded if isinstance(loaded, dict) else None
			except (OSError, ValueError):
				ready = None
		if ready is None:
			problems.append("нет читаемого .ready.json")
		else:
			wrong = [field for field, want in (("version", version), ("target", target),
			                                   ("assetSha256", asset_sha))
			         if str(ready.get(field) or "") != want]
			if wrong:
				problems.append(".ready.json не совпадает с манифестом ("
				                + ", ".join(wrong) + ")")
		if problems:
			not_ready.append(f"{name} {version}: " + "; ".join(problems))
		else:
			ready_names.append(f"{name} {version}")
	hint = ("поставь недостающие компоненты через unica.dependencies.install "
	        "{components: [...]} (скилл 1c-unica-artifacts, docs/UNICA.md)")
	if missing:
		report.fail("mcp", "артефакты Unica отсутствуют в кэше манифеста: "
		            + "; ".join(missing + not_ready) + " — " + hint,
		            code="mcp.unica-artifact-missing")
	elif not_ready:
		report.fail("mcp", "артефакты Unica в кэше не готовы: "
		            + "; ".join(not_ready) + " — " + hint,
		            code="mcp.unica-artifact-not-ready")
	elif ready_names:
		report.ok("mcp", f"кэш рантаймов Unica готов по манифесту "
		           f"({', '.join(ready_names)}): {cache}")


def check_unica_liveness(report: Report, root: Path, no_ping: bool, bundle: dict) -> dict:
	"""Плагин Unica в профиле: манифест, bootstrap, скиллы, кэш и живой ping."""
	server = {"name": "unica", "transport": "stdio", "state": "ok"}
	profile_dir = bundle.get("profileDir") if bundle else None
	if profile_dir is None:
		report.fail("mcp", "MCP unica не проверен: пакет контура не установлен — "
		            "сначала установи bundle", code="mcp.unica-plugin-missing")
		server.update({"state": "missing", "detail": ""})
		return server
	profile = str(bundle.get("profile") or "")
	plugin = unica_bundle.bundle_path(profile_dir)
	if not plugin.is_dir():
		report.fail("mcp", f"плагин Unica не установлен в профиле {profile or '?'} "
		            f"({plugin}) — ставится в профиль DSH (docs/UNICA.md)",
		            code="mcp.unica-plugin-missing")
		server.update({"state": "missing", "detail": str(plugin)})
		return server
	try:
		expected = load_unica_versions()
	except RuntimeError as error:
		report.fail("mcp", str(error), code="mcp.unica-config")
		expected = None
	try:
		manifest = unica_bundle.manifest(plugin)
	except RuntimeError as error:
		report.fail("mcp", str(error), code="mcp.unica-plugin-missing")
		server.update({"state": "missing", "detail": str(plugin)})
		return server
	if expected is not None:
		release = manifest.get("release")
		tag = str(release.get("tag") or "") if isinstance(release, dict) else ""
		if tag != expected["tag"]:
			report.fail("mcp", f"release.tag: контур ожидает {expected['tag']} "
			            f"(unica.yaml), в манифесте {tag or 'нет'} — плагин собран не "
			            "из того релиза", code="mcp.unica-version")
		artifacts = manifest.get("artifacts")
		artifacts = artifacts if isinstance(artifacts, dict) else {}
		for name in ("unica", "bsl-analyzer", "v8-runner"):
			spec = artifacts.get(name)
			got = str(spec.get("version") or "") if isinstance(spec, dict) else ""
			if got != expected[name]:
				report.fail("mcp", f"артефакт {name}: контур ожидает {expected[name]} "
				            f"(unica.yaml), в манифесте {got or 'нет'} — обновление не "
				            "завершено; процедура: docs/UNICA.md", code="mcp.unica-version")
		unica_spec = artifacts.get("unica")
		unica_version = str(unica_spec.get("version") or "") if isinstance(unica_spec, dict) else ""
		if unica_version and not version_ge(unica_version, expected["min"]):
			report.fail("mcp", f"Unica {unica_version} < минимальной {expected['min']} "
			            "(unica.yaml) — плагин требует свежий рантайм",
			            code="mcp.unica-version")
	try:
		entry = unica_bundle.bootstrap(plugin)
	except RuntimeError as error:
		report.fail("mcp", str(error), code="mcp.unica-plugin-missing")
		server.update({"state": "missing", "detail": str(plugin)})
		return server
	skills_dir = unica_bundle.skills(plugin)
	entries = skills_dir.iterdir() if skills_dir.is_dir() else ()
	found = sum(1 for path in entries
	            if path.is_dir() and (path / "SKILL.md").is_file())
	report.sections["mcp"]["unicaSkills"] = found
	if found == UNICA_SKILLS:
		report.ok("mcp", f"скиллы Unica в бандле: {found}")
	else:
		report.warn("mcp", f"скиллы Unica в бандле: {found} из {UNICA_SKILLS} — поставка "
		            f"неполная ({skills_dir})", code="mcp.unica-skills")
	cache = unica_bundle.runtime_cache()
	if cache.is_dir():
		check_unica_runtime_artifacts(report, manifest, cache)
	else:
		report.warn("mcp", "кэш рантаймов Unica не создан — первый вызов скачает "
		            "рантаймы ядра; если компонент не появится, поставь его через "
		            "unica.dependencies.install (скилл 1c-unica-artifacts)",
		            code="mcp.unica-runtimes-missing")
	if no_ping:
		report.ok("mcp", f"unica: плагин {plugin} (ping пропущен: --no-ping)")
		server["detail"] = str(entry)
		return server
	ping = Path(__file__).resolve().parent / "unica_ping.py"
	command = [sys.executable, str(ping), "--timeout=180", "--json",
	           f"--project={root}", f"--profile={profile}"]
	try:
		done = subprocess.run(command, capture_output=True, text=True, timeout=200)
	except subprocess.TimeoutExpired:
		report.warn("mcp", "unica ping превысил общий таймаут — вероятно, первый старт "
		            "качает рантаймы; повтори проверку позже", code="mcp.unica-ping")
		server["state"] = "unknown"
		return server
	try:
		result = json.loads((done.stdout or "").strip() or "{}")
	except json.JSONDecodeError:
		result = {}
	if not isinstance(result, dict):
		result = {}
	code = result.get("code")
	message = str(result.get("message") or (done.stdout or "")[:160])
	if code == 0:
		live_version = str(result.get("version") or "")
		if expected is not None and live_version != expected["unica"]:
			report.fail("mcp", f"плагин Unica отдаёт {live_version or '?'} вместо "
			            f"{expected['unica']} (unica.yaml): манифест и рантайм "
			            "разошлись — переустанови бандл", code="mcp.unica-version")
			server.update({"state": "stale", "detail": message})
		else:
			report.ok("mcp", f"MCP unica жив: {message}")
			server["detail"] = message
	elif code == 2:
		report.warn("mcp", f"unica ping: {message}", code="mcp.unica-ping")
		server["state"] = "unknown"
	else:
		report.fail("mcp", f"unica MCP: {message or 'ping не ответил'}",
		            code="mcp.unica-ping")
		server.update({"state": "down", "detail": message})
	return server


def _check_profile_bases(report: Report, path: Path) -> None:
	"""`base` и `desktop` профилей testpilot.

	`base`: относительный — от каталога файла; каталог обязан существовать.
	`desktop`: профиль с файловой базой обязан нести `desktop: isolated` —
	иначе testpilot поднимает клиент на видимом экране (T2). Серверные
	профили и профили без base не проверяются: GUI-клиента у них нет.
	Нечитаемый файл — WARN с причиной: doctor не падает.
	"""
	path = Path(path).resolve()
	try:
		text = path.read_text(encoding="utf-8")
	except (OSError, UnicodeDecodeError) as error:
		report.warn(
			"mcp",
			f"profiles testpilot не прочитан ({type(error).__name__}): {path} — "
			"base и desktop не проверены",
			code="mcp.testpilot-profiles-unreadable", profiles=str(path))
		return
	bad, bad_desktop = [], []
	for entry in parse_profiles(text):
		name, base, server = entry["name"], entry["base"], entry["server"]
		if not base or server or "\\" in base:
			continue
		target = Path(base).expanduser()
		if not target.is_absolute():
			target = (path.parent / target).resolve()
		if not target.is_dir():
			bad.append({"profile": name, "base": base, "resolved": str(target)})
		desktop = entry["desktop"]
		if desktop != "isolated":
			bad_desktop.append({"profile": name,
			                    "desktop": desktop or "нет ключа"})
	if bad:
		message = "; ".join(
			f"«{item['profile']}»: «{item['base']}» → {item['resolved']}"
			for item in bad)
		report.fail(
			"mcp",
			f"профили testpilot: base не резолвится в каталог — {message}; "
			"относительный base считается от каталога profiles.yaml "
			"(образец — templates/profiles.example.yaml). "
			"В ворктри база не переносится: убери профиль или скопируй "
			"каталог базы",
			code="mcp.testpilot-base", profiles=bad)
	if bad_desktop:
		message = "; ".join(
			f"«{item['profile']}»: {item['desktop']}" for item in bad_desktop)
		report.fail(
			"mcp",
			f"профили testpilot: desktop не isolated — {message}; "
			f"добавь `desktop: isolated` в {path} (иначе тест-клиент "
			"поднимается на видимом экране)",
			code="mcp.testpilot-desktop", profiles=bad_desktop)


def _display_live(number: int) -> bool:
	"""Живой X на номере: lock-файл с живым pid либо ответ xdpyinfo."""
	if not (Path("/tmp/.X11-unix") / f"X{number}").exists():
		return False
	lock = Path(f"/tmp/.X{number}-lock")
	try:
		pid = int(lock.read_text(encoding="utf-8").split()[0])
		if ib_lock._stand_owner_alive(pid):
			return True
	except (OSError, ValueError, IndexError):
		pass
	if shutil.which("xdpyinfo"):
		try:
			return subprocess.run(
				["xdpyinfo", "-display", f":{number}"],
				capture_output=True, timeout=2).returncode == 0
		except (OSError, subprocess.TimeoutExpired):
			pass
	return False


def _live_displays() -> list:
	return sorted(number for number in range(0, 200)
	              if _display_live(number))


def check_visible_display(report: Report, root: Path) -> None:
	"""`1c.display.visible`: ключ объявлен — адрес обязан быть живым.

	Значение ищется в машино-локальном `contour.local.json` (канон T1);
	старый `contour.json` — WARN с просьбой перенести. Ключа нет — WARN:
	ритуал первой базы потребует его явно, старт без `--visible` работает.
	"""
	value, source = "", ""
	found = find_input(root, "contour.local.json")
	if found:
		data, error = load_json(found[0])
		if error:
			report.warn("mcp", f"{found[1]}: {error} — 1c.display.visible не проверен",
			            code="mcp.display-visible-unreadable")
			return
		section = data.get("1c") if isinstance(data, dict) else {}
		display = section.get("display") if isinstance(section, dict) else {}
		value = display.get("visible") if isinstance(display, dict) else ""
		source = str(found[0])
	if not value:
		found = find_input(root, "contour.json")
		if found:
			data, error = load_json(found[0])
			if not error and isinstance(data, dict):
				section = data.get("1c") or {}
				display = section.get("display") if isinstance(section, dict) else {}
				legacy = display.get("visible") if isinstance(display, dict) else ""
				if legacy:
					report.warn(
						"mcp", f"1c.display.visible в {found[1]} — ключ "
						f"машино-локальный: перенеси в contour.local.json")
					value, source = legacy, str(found[0])
	if not value:
		report.warn("mcp", "1c.display.visible не задан — ритуал первой базы "
		            "потребует адрес явно (contour.local.json)")
		return
	if not isinstance(value, str) or not re.fullmatch(r":[0-9]+", value):
		report.fail("mcp", f"{source}: 1c.display.visible={value!r} — нужен "
		            "адрес вида «:N»", code="mcp.display-visible", display=value)
		return
	number = int(value[1:])
	if _display_live(number):
		report.ok("mcp", f"1c.display.visible: {value} жив")
		return
	live = _live_displays()
	report.fail(
		"mcp",
		f"{source}: 1c.display.visible={value} не жив — ритуал первой базы "
		f"не покажет окно; живые дисплеи: "
		f"{', '.join(f':{n}' for n in live) or 'нет'}",
		code="mcp.display-visible", display=value,
		live=[f":{n}" for n in live])


TESTPILOT_PROBE_TIMEOUT = 30


def _testpilot_script() -> tuple:
	"""Путь и источник скрипта testpilot: env, ~/.local/bin, затем PATH."""
	configured = os.environ.get("DSH_1C_TESTPILOT") or ""
	if configured:
		return Path(configured), "DSH_1C_TESTPILOT"
	default = Path.home() / ".local" / "bin" / "1c-testpilot"
	if os.path.lexists(str(default)):
		return default, "~/.local/bin/1c-testpilot"
	found = shutil.which("1c-testpilot")
	if found:
		return Path(found), "PATH"
	return default, "~/.local/bin/1c-testpilot"


def _readable_file(path: Path) -> bool:
	"""Файл читается: не каталог, права чтения не отказывают."""
	try:
		if not path.is_file():
			return False
		with open(path, "rb") as handle:
			handle.read(1)
	except OSError:
		return False
	return True


def _testpilot_missing_modules(python: str):
	"""Недостающие модули выбранного интерпретатора: `(missing, exec_error)`."""
	missing = []
	for module in TESTPILOT_MODULES:
		try:
			result = subprocess.run(
				[python, "-c", f"import {module}"],
				capture_output=True, text=True,
				timeout=TESTPILOT_PROBE_TIMEOUT)
		except subprocess.TimeoutExpired:
			missing.append((module, f"проверка импорта не уложилась в "
			                       f"{TESTPILOT_PROBE_TIMEOUT} с"))
			continue
		except OSError as error:
			return None, f"интерпретатор не запускается: {error}"
		if result.returncode != 0:
			lines = (result.stderr or result.stdout or "").strip().splitlines()
			missing.append((module, lines[-1] if lines else
			                f"импорт завершился с кодом {result.returncode}"))
	return missing, None


def _testpilot_script_problem(python: str, script: Path):
	"""Причина отказа пробного запуска `python <скрипт> --help` либо None."""
	try:
		result = subprocess.run(
			[python, str(script), "--help"],
			capture_output=True, text=True,
			timeout=TESTPILOT_PROBE_TIMEOUT)
	except subprocess.TimeoutExpired:
		return (f"пробный --help не уложился в {TESTPILOT_PROBE_TIMEOUT} с")
	except OSError as error:
		return f"не запускается: {error}"
	if result.returncode == 0:
		return None
	detail = (result.stderr or result.stdout or "").strip()
	suffix = f": {detail[-300:]}" if detail else ""
	return f"--help завершился с кодом {result.returncode}{suffix}"


def check_testpilot(report: Report, root: Path) -> dict:
	"""Интерпретатор, импорты и скрипт testpilot, профили e2e.

	Интерпретатор выбирается тем же резолвером, что у доставки и
	`run_e2e.sh`; отказ резолвера — FAIL с путём, источником и причиной.
	Импорты модулей testpilot (`TESTPILOT_MODULES`) и пробный `--help` скрипта
	запускаются выбранным Python; готовность — OK с путём, источником и
	готовой командой прогона.
	"""
	# Скрипт: env-подмена, глобальная установка ~/.local/bin, PATH — только
	# без подмены. PATH хоста может не содержать ~/.local/bin.
	script, script_source = _testpilot_script()
	server = {"name": "1c-testpilot", "transport": "stdio", "state": "ok"}
	script_ready = False
	if not script.is_file():
		report.fail("mcp", f"MCP 1c-testpilot не поднимется: скрипт не найден "
		            f"({script}, источник: {script_source}); ставит "
		            f"{TESTPILOT_INSTALL_HINT}", code="mcp.testpilot-missing")
		server.update({"state": "missing", "detail": str(script)})
	elif not _readable_file(script):
		report.fail("mcp", f"скрипт testpilot не читается: {script} "
		            f"(источник: {script_source})",
		            code="mcp.testpilot-script-unreadable")
		server.update({"state": "missing", "detail": str(script)})
	else:
		script_ready = True
		server["detail"] = str(script)

	resolved = resolve_testpilot_python(root, env=os.environ)
	python = resolved["python"] or ""
	source = resolved["source"] or ""
	server.update({"python": python, "pythonSource": source})
	environment_ready = bool(resolved["ok"])
	if not environment_ready:
		reason = resolved["reason"] or "отказ резолвера"
		hint = "" if TESTPILOT_INSTALL_HINT in reason \
			else f"; поставь окружение: {TESTPILOT_INSTALL_HINT}"
		report.fail("mcp", f"интерпретатор testpilot: {python} ({source}) — "
		            f"{reason}{hint}", code="mcp.testpilot-python")
		if server["state"] == "ok":
			server["state"] = "missing"
	else:
		missing, exec_error = _testpilot_missing_modules(python)
		if exec_error:
			report.fail("mcp", f"интерпретатор testpilot: {python} ({source}) — "
			            f"{exec_error}", code="mcp.testpilot-python-run")
			environment_ready = False
			server["state"] = "down"
		elif missing:
			names = ", ".join(item[0] for item in missing)
			details = "; ".join(
				f"{module}: {detail}" for module, detail in missing)
			report.fail(
				"mcp", f"интерпретатор testpilot: {python} ({source}) — нет "
				f"модулей: {names} ({details}); поставь окружение: "
				f"{TESTPILOT_INSTALL_HINT}",
				code="mcp.testpilot-python-imports")
			environment_ready = False
			server["state"] = "missing"
		if environment_ready and script_ready:
			problem = _testpilot_script_problem(python, script)
			if problem is not None:
				report.fail(
					"mcp", f"скрипт testpilot {script} (источник: "
					f"{script_source}) не запускается выбранным Python "
					f"{python} ({source}): {problem}",
					code="mcp.testpilot-script")
				script_ready = False
				server["state"] = "down"

	hit = find_input(root, "testpilot/profiles.yaml")
	if hit is None:
		report.fail("mcp", "MCP 1c-testpilot не стартует: нет testpilot/profiles.yaml "
		            f"ни в одном каталоге раскладки ({', '.join(LAYOUT_DIRS)}) — "
		            "профили проекта не заданы", code="mcp.testpilot-profiles")
		server["state"] = "missing"
	elif environment_ready and script_ready:
		run_e2e = (Path(__file__).resolve().parent / "run_e2e.sh").resolve()
		command = (f'cd "{root}" && bash "{run_e2e}" [профиль] [TESTS…]')
		report.ok("mcp", f"1c-testpilot: {script}, профили {hit[1]}; "
		          f"интерпретатор {python} ({source}); импорт "
		          f"{', '.join(TESTPILOT_MODULES)} — ok; запуск: {command}")
	if hit is not None:
		_check_profile_bases(report, hit[0])
	return server


def check_instances(report: Report, project: dict) -> list:
	"""Коллизии каналов/дисплеев/портов инстансов 1c-db и состав записей."""
	instances = project["instances"]
	records = []
	if not instances:
		report.ok("mcp", "1c-db: инстансов нет — моно-режим (штатно)")
		return records
	main_port = str(((project["contour"].get("1c") or {}).get("publish") or {}).get("port")
	                or "8414")
	channels, displays, ports = {}, {}, {}
	bad = 0
	for instance in instances:
		name = instance["name"]
		channel = instance["channel"] or name
		if channel == "default":
			report.fail("mcp", f"инстанс {name}: канал default — совпадает с каналом main",
			            code="mcp.instances")
			bad += 1
		if channel in channels:
			report.fail("mcp", f"канал {channel} объявлен дважды ({channels[channel]} и "
			            f"{name})", code="mcp.instances")
			bad += 1
		else:
			channels[channel] = name
		seen = instance.get("_seen") or set()
		for field in ("connection", "user", "password"):
			if field not in seen:
				hint = ' (пустое значение валидно: password: "")' if field == "password" else ""
				report.fail("mcp", f"инстанс {name}: нет поля {field}{hint} — старт "
				            "стенда откажет", code="mcp.instances")
				bad += 1
		for field in ("connection", "user"):
			if field in seen and not (instance.get(field) or "").strip():
				report.fail("mcp", f"инстанс {name}: пусто поле {field} — старт стенда "
				            "откажет", code="mcp.instances")
				bad += 1
		display = instance.get("display") or ""
		if display:
			if not display.isdigit():
				report.fail("mcp", f"инстанс {name}: display {display!r} не число — "
				            "номер X-дисплея без двоеточия (98, 99)", code="mcp.instances")
				bad += 1
			elif display in displays:
				report.fail("mcp", f"дисплей :{display} объявлен дважды "
				            f"({displays[display]} и {name}) — стенды схлопнутся",
				            code="mcp.instances")
				bad += 1
			else:
				displays[display] = name
		port = instance.get("publish_port") or ""
		if port:
			if not port.isdigit():
				report.fail("mcp", f"инстанс {name}: publish_port {port!r} не число",
				            code="mcp.instances")
				bad += 1
			elif port in ports:
				report.fail("mcp", f"publish_port {port} объявлен дважды "
				            f"({ports[port]} и {name})", code="mcp.instances")
				bad += 1
			elif port == main_port:
				report.fail("mcp", f"publish_port {port} инстанса {name} совпадает с "
				            f"портом main ({main_port})", code="mcp.instances")
				bad += 1
			else:
				ports[port] = name
		if project.get("dbUrl") is not None:
			records.append({
				"name": f"1c-db-{name}",
				"transport": "streamable-http",
				"url": channel_url(project["dbUrl"], channel),
				"state": "ok",
			})
	if instances and not bad:
		report.ok("mcp", "1c-db: инстансы " + ", ".join(item["name"] for item in instances)
		          + " — коллизий каналов/дисплеев/портов нет")
	return records


def check_mcp(report: Report, root: Path, no_ping: bool, bundle: dict) -> dict:
	"""Записи пресета и живость серверов."""
	project = read_project(root)
	for problem in project["problems"]:
		# Битый вход останавливает чтение: MCP-записи взяли бы умолчания
		# молча, а прод-адрес оказался бы чужим (fail-closed Т6).
		report.fail("mcp", f"MCP-записи не прочитаны: {problem}", code="mcp.records")
	# Вердикты контура до живости серверов: их коды — первые причины раздела.
	check_contour_local(report, root, project)
	check_db_share(report, root, project)
	check_db_address(report, root, project)
	servers = []
	records = [
		{"name": "unica", "transport": "stdio"},
		{"name": "1c-testpilot", "transport": "stdio"},
	]
	if project["dbUrl"] is not None:
		records.append({"name": "1c-db", "transport": "streamable-http",
		                "url": project["dbUrl"]})
	records.append({"name": "1c-kd", "transport": "streamable-http",
	                "url": project["kdUrl"]})
	servers.append(check_unica_liveness(report, root, no_ping, bundle))
	servers.append(check_testpilot(report, root))
	records.extend(check_instances(report, project))

	channels = []
	if project["dbUrl"] is not None:
		alive, detail = http_alive(project["dbUrl"])
		if alive:
			report.ok("mcp", f"1c-db отвечает: {project['dbUrl']} ({detail})")
			servers.append({"name": "1c-db", "transport": "streamable-http",
			                "url": project["dbUrl"], "state": "ok", "detail": detail})
			channels = probe_channels(report, project)
		else:
			report.warn("mcp", f"1c-db не отвечает ({project['dbUrl']}, {detail}) — "
			            "тулы 1c-db появятся сами, когда прокси поднимется: HTTP-строки "
			            "доставки несут политику реконнекта ≈57 мин (120 попыток, "
			            "потолок 30 с), после бюджета — рестарт хоста",
			            code="mcp.db-down")
			servers.append({"name": "1c-db", "transport": "streamable-http",
			                "url": project["dbUrl"], "state": "down", "detail": detail})

	station = Path(os.environ.get("KD_RULES_STATION")
	               or Path.home() / ".local" / "share" / "1c-dsh" / "kd-rules-mcp")
	server = {"name": "1c-kd", "transport": "streamable-http", "url": project["kdUrl"]}
	if not (station / "pyproject.toml").is_file():
		report.warn("mcp", f"1c-kd: станция правил обмена не установлена ({station}) — "
		            "скиллы kd недоступны; scripts/install_kd_rules.sh",
		            code="mcp.kd-station")
		server["state"] = "missing"
	else:
		alive, detail = http_alive(project["kdUrl"])
		if alive:
			report.ok("mcp", f"1c-kd отвечает: {project['kdUrl']} ({detail})")
			server.update({"state": "ok", "detail": detail})
		else:
			report.warn("mcp", f"1c-kd: станция есть, сервер не отвечает "
			            f"({project['kdUrl']}, {detail}) — scripts/start_kd_rules.sh",
			            code="mcp.kd-down")
			server.update({"state": "down", "detail": detail})
	servers.append(server)
	check_visible_display(report, root)
	report.sections["mcp"].update({"servers": servers, "records": records,
	                               "problems": project["problems"],
	                               "channels": channels,
	                               "dbUrl": project["dbUrl"]})
	return project


# ── 5. layout ───────────────────────────────────────────────────────────────

def check_layout(report: Report, root: Path) -> None:
	"""Раскладки DSH (канон `.dsh/1c`, промежуточная `.dsh`): что найдено."""
	found = {}
	for relative in INPUTS:
		for name in LAYOUT_DIRS:
			path = root / name / relative
			if not path.is_file():
				continue
			found.setdefault(relative, f"{name}/{relative}")
			break
	layout = {"found": found, "missing": [rel for rel in INPUTS if rel not in found],
	          "canon": len(found), "dir": None}
	if "contour.json" not in found:
		report.warn("layout", "проектные входы не найдены: ни .dsh/1c/contour.json, ни "
		            ".dsh — контур не развёрнут (команда /1c-bootstrap)",
		            code="layout.missing")
	else:
		layout["dir"] = ".dsh/1c"
		report.ok("layout", f"раскладка .dsh/1c: {len(found)} входов из {len(INPUTS)} "
		          f"({', '.join(sorted(found))})")
	report.sections["layout"].update(layout)


# ── 6. project ──────────────────────────────────────────────────────────────

def section_keys(text: str, section: str) -> list:
	"""Ключи верхнего уровня внутри секции (line-парсер, без PyYAML)."""
	keys, inside = [], False
	for line in text.splitlines():
		if re.match(rf"^{re.escape(section)}\s*:", line):
			inside = True
			continue
		if inside:
			if line[:1] not in (" ", "\t"):
				break
			match = re.match(r"^  ([A-Za-z0-9_.-]+)\s*:", line)
			if match:
				keys.append(match.group(1))
	return keys


def section_values(text: str, section: str) -> dict:
	"""Пары ключ-значение секции: кавычки и inline-комментарий снимаются."""
	values, inside = {}, False
	for line in text.splitlines():
		if re.match(rf"^{re.escape(section)}\s*:", line):
			inside = True
			continue
		if inside:
			if line[:1] not in (" ", "\t"):
				break
			match = re.match(r"^  ([A-Za-z0-9_.-]+)\s*:\s*(.*)$", line)
			if match:
				value = re.sub(r"\s+#.*$", "", match.group(2)).strip()
				values[match.group(1)] = value.strip("'\"")
	return values


def platform_fields(text: str) -> dict:
	"""Поля блока `tools.platform`: `path`, `version`, `strict`.

	Значение `path` — любой путь: пин вправе указывать внутрь проекта, и
	разбор по префиксу `/opt/1cv8/` такой пин молча терял. Кавычки и
	inline-комментарий снимаются — иначе хвост комментария уезжает в путь.
	"""
	if not text:
		return {}
	fields = {}
	inside_tools = False
	inside_platform = False
	for line in text.splitlines():
		if re.match(r"^tools\s*:\s*$", line):
			inside_tools = True
			inside_platform = False
			continue
		if inside_tools and line and not line.startswith((" ", "\t")):
			inside_tools = False
			inside_platform = False
		if not inside_tools:
			continue
		if re.match(r"^\s+platform\s*:\s*$", line):
			inside_platform = True
			continue
		if not inside_platform:
			continue
		match = re.match(r"^\s{4,}([A-Za-z0-9_.-]+)\s*:\s*(.*)$", line)
		if match:
			value = re.sub(r"\s+#.*$", "", match.group(2)).strip().strip("'\"")
			fields[match.group(1)] = value
	return fields


def platform_path(text: str) -> str:
	"""Путь `tools.platform.path`."""
	return platform_fields(text).get("path", "")


def check_v8project(report: Report, v8text: str, local_text: str) -> None:
	"""Отказы схемы v8-runner 0.15: вопрос правки файла, не установки."""

	def infobase_names(text: str) -> list:
		return section_keys(text, "infobases")

	for name, text in (("v8project.yaml", v8text),
	                   ("v8project.local.yaml", local_text)):
		if not text:
			continue
		for key, reason in (
			("builder", "ключ builder отвергается схемой 0.15 — исполнителя "
			            "задавай per-operation providers"),
			("basePath", "ключ basePath не входит в контракт v8-runner 0.15"),
			("execution_timeout", "общего execution_timeout в 0.15 нет — "
			                      "лимиты живут в tools/tests"),
		):
			if re.search(rf"(?m)^{key}\s*:", text):
				report.fail("project", f"{name}: {reason}", code="project.schema")
		if re.search(r"(?m)^\s*partialLoadThreshold\s*:", text):
			report.fail("project", f"{name}: ключ partialLoadThreshold отвергается "
			            "v8-runner 0.15 — удали строку, полная загрузка запрашивается "
			            "push full:true", code="project.schema")
		if re.search(r"(?m)^connection\s*:", text):
			report.fail("project", f"{name}: верхнеуровневый connection не "
			            "использовать — связь базы живёт в "
			            "infobases.origin.connection", code="project.schema")
		has_infobase = bool(re.search(r"(?m)^infobase\s*:", text))
		has_infobases = bool(re.search(r"(?m)^infobases\s*:", text))
		if has_infobase and has_infobases:
			report.fail("project", f"{name}: infobase и infobases в одном файле — "
			            "0.15 отвергает смесь", code="project.schema")
		extra = [item for item in infobase_names(text) if item != "origin"]
		if extra:
			report.fail("project", f"{name}: именованные базы {', '.join(extra)} — "
			            "адаптер Unica 0.15 поддерживает только origin; лишние убери",
			            code="project.schema")
		if has_infobase:
			report.warn("project", f"{name}: infobase — одноцикловый синоним "
			            "infobases.origin; канон 0.15 — infobases.origin.connection "
			            "в v8project.local.yaml", code="project.schema-legacy")
		if name == "v8project.yaml" and has_infobases:
			report.warn("project", "v8project.yaml: infobases читается 0.15, но канон — "
			            "v8project.local.yaml (машинная привязка, не общая для проекта)",
			            code="project.schema-legacy")
		if name == "v8project.yaml" and re.search(r"(?m)^build\s*:", text):
			report.warn("project", "v8project.yaml: build — прежнее имя push, "
			            "принимается один цикл; перенеси настройки в push",
			            code="project.schema-legacy")
		legacy_providers = {"build", "dump", "init", "load", "infobase.configuration.export"}
		found_legacy = sorted(set(section_keys(text, "providers")) & legacy_providers)
		if found_legacy:
			report.warn("project", f"{name}: providers.{', providers.'.join(found_legacy)} "
			            "— прежние имена операций, принимаются один цикл; перейди на "
			            "push/pull/infobase.create/upload/download",
			            code="project.schema-legacy")
	if local_text and re.search(r"(?m)^infobases\s*:", local_text):
		report.ok("project", "привязка базы в local-слое (канон 0.15)")
	# Канон маршрутизации: run-операции исполняет только ibcmd (инвариант 8
	# навыка 1c-contour). Пины живут в local-слое; launch не пинится.
	# Канон маршрутизации зависит от типа ИБ: ibcmd не реализует
	# push/pull/download/dump/restore/extensions на кластерной базе
	# (валидация раннера), у infobase.create там единственный
	# исполнитель пина нет.
	expected = topology_fix.expected_pins(local_text or "")
	pins = section_values(local_text, "providers") if local_text else {}
	missing = [key for key in expected if key not in pins]
	foreign = sorted(f"{key}={pins[key]}" for key in pins
	                 if key in expected and pins[key] != expected[key])
	if foreign:
		report.fail("project", "v8project.local.yaml: providers "
		            f"{', '.join(foreign)} — канон контура: "
		            f"{', '.join(f'{key}={value}' for key, value in sorted(expected.items()))}",
		            code="project.providers-policy")
	elif missing:
		report.warn("project", "v8project.local.yaml: нет пинов providers "
		            f"{', '.join(missing)} — исполнитель выберется цепочкой "
		            "раннера; дописывает механически: python3 "
		            "$DSH_1C_ROOT/scripts/topology_fix.py <проект> "
		            "(шаблон — 1c-project-layout)",
		            code="project.providers-pins")
	elif pins:
		if topology_fix.is_cluster_infobase(local_text or ""):
			report.ok("project", "run-операции запинены каноном кластерной ИБ "
			          "(agent на push/pull/download/dump/restore/extensions, "
			          "make — ibcmd, без infobase.create)")
		else:
			report.ok("project", "run-операции запинены на ibcmd (канон контура)")


def check_platform(report: Report, root: Path, v8text: str, local_text: str,
                   contour: dict) -> None:
	"""Платформа: заявленная из local-слоя, v8project.yaml или contour.json."""
	local_platform = platform_path(local_text)
	declared = (local_platform or platform_path(v8text)
	            or str(((contour.get("1c") or {}).get("platform") or {}).get("path") or ""))
	# Относительный пин читается от корня проекта: так же его читает раннер и
	# Unica, и так же он не зависит от каталога вызова doctor.
	declared_path = Path(declared)
	if declared and not declared_path.is_absolute():
		declared_path = root / declared_path
	if declared and declared_path.exists():
		source = ("локальный оверлей" if local_platform
		          else "v8project.yaml" if platform_path(v8text)
		          else "contour.json")
		report.ok("project", f"платформа на месте ({source}): {declared}")
	elif declared:
		base = Path("/opt/1cv8/x86_64")
		# Подсказка называет каталог установки: пин на файл `1cv8`
		# не разбирается как версия ни справкой, ни раннером.
		found = sorted(str(path.parent) for path in base.glob("*/1cv8")) \
			if base.is_dir() else []
		if not found:
			report.fail("project", f"платформа не найдена: {declared}, и в "
			            "/opt/1cv8/x86_64/ платформ нет — установи нужную версию",
			            code="project.platform-missing")
		elif len(found) == 1:
			report.warn("project", f"заявленная платформа не найдена: {declared}; "
			            f"установлена одна — {found[0]}. Пропиши её в "
			            "v8project.local.yaml: tools: path: " + found[0]
			            + " (каталог установки, не файл 1cv8)",
			            code="project.platform-drift")
		else:
			report.warn("project", f"заявленная платформа не найдена: {declared}; "
			            "установлено несколько — выбери с владельцем: "
			            + "; ".join(found), code="project.platform-drift")
	else:
		report.warn("project", "платформа не объявлена ни в local-слое, ни в "
		            "v8project.yaml, ни в contour.json — прогоны уйдут в дефолт "
		            "платформы", code="project.platform-drift")


PLATFORM_VERSION_NAME = re.compile(r"^\d+\.\d+\.\d+\.\d+$")


def check_platform_pin(report: Report, root: Path, v8text: str,
                       local_text: str) -> None:
	"""Пин `tools.platform.path` обязан называть установку платформы.

	Пин отменяет обход стандартных корней: `unica.docs` берёт его как
	каталог установки, а имя каталога обязано разбираться как версия, иначе
	справка платформы отвечает `not-configured`; v8-runner выводит версию из
	того же каталога и без неё отказывает `no exact version is known`, а
	Unica показывает этот отказ как «could not confirm login». Молча
	сломанный пин поэтому не виден ни в отчёте, ни в выводе инструмента.
	"""
	local = platform_fields(local_text)
	project = platform_fields(v8text)
	fields = local if local.get("path") else project
	raw = fields.get("path") or ""
	if not raw:
		return
	source = "v8project.local.yaml" if local.get("path") else "v8project.yaml"
	pin = Path(raw)
	if not pin.is_absolute():
		pin = root / pin
	if not pin.exists():
		report.fail("project", f"{source}: tools.platform.path = {raw} не существует; "
		            "пин отменяет обход /opt, поэтому ни справка платформы, ни раннер "
		            "установку не найдут", code="project.platform-pin-missing")
		return
	if not pin.is_dir():
		report.fail("project", f"{source}: tools.platform.path = {raw} — файл, а пин "
		            "обязан быть каталогом установки (имя каталога — версия) или его "
		            "`bin`: unica.docs версию из файла не выводит",
		            code="project.platform-pin-shape")
		return
	candidate = pin.parent if pin.name == "bin" else pin
	if not PLATFORM_VERSION_NAME.match(candidate.name):
		report.fail("project", f"{source}: каталог пина {pin} не назван версией; "
		            "ожидается каталог установки вида 8.3.27.1859 или его bin. "
		            "С таким именем unica.docs ответит «установка платформы не "
		            "разрешена для рабочего пространства», а v8-runner — «no exact "
		            "version is known», и Unica покажет это как «could not confirm "
		            "login»", code="project.platform-pin-shape")
		return
	version = fields.get("version") or project.get("version") or ""
	if version and version != "sources":
		exact = PLATFORM_VERSION_NAME.match(version)
		matches = candidate.name == version if exact else candidate.name.startswith(version)
		if not matches:
			report.fail("project", f"{source}: пин {pin} — установка "
			            f"{candidate.name}, а объявлена версия {version}; пин "
			            "заменяет обход корней, поэтому docs и раннер ищут ровно "
			            "объявленную версию", code="project.platform-pin-version")
			return
	binary = next((pin / name for name in ("1cv8", "1cv8.exe")
	               if (pin / name).is_file()), None)
	if candidate != pin:
		binary = binary or next((bin_dir / name
		                         for bin_dir in (pin / "bin", candidate / "bin")
		                         for name in ("1cv8", "1cv8.exe")
		                         if (bin_dir / name).is_file()), None)
	if binary is None:
		report.fail("project", f"{source}: в каталоге пина {pin} нет 1cv8 — "
		            "установка не найдена", code="project.platform-pin-missing")
		return
	if version and version != "sources" and fields.get("strict", "").lower() \
			not in ("true", "yes", "on"):
		report.warn("project", f"{source}: tools.platform.version = {version} без "
		            f"strict — с путём раннер версию игнорирует; допиши strict: true",
		            code="project.platform-pin-strict")
		return
	report.ok("project", f"пин платформы — установка {candidate.name}: {pin}")


def check_topology(report: Report, root: Path) -> None:
	"""Обязательный минимум топологии — единственная правда в скилле."""
	scaffold = None
	for relative in ("../skills/1c-project-layout/scripts/scaffold.py",
	                 "../../skills/1c-project-layout/scripts/scaffold.py"):
		path = (Path(__file__).resolve().parent / relative).resolve()
		if path.is_file():
			scaffold = path
			break
	if scaffold is None:
		report.warn("project", "скилл 1c-project-layout не найден — обязательный "
		            "минимум топологии не проверяется", code="project.topology-unchecked")
		return
	try:
		done = subprocess.run([sys.executable, str(scaffold), "check", "--dir", str(root)],
		                      capture_output=True, text=True, timeout=120)
	except subprocess.TimeoutExpired:
		report.fail("project", "scaffold check завис (таймаут 120 с) — проверь "
		            "скилл 1c-project-layout", code="project.topology")
		return
	if done.returncode == 0:
		report.ok("project", "минимум топологии выполнен (1c-project-layout)")
		return
	if done.returncode != 1:
		report.fail("project", f"scaffold check упал (exit {done.returncode}): "
		            f"{done.stderr.strip()[:120]}", code="project.topology")
		return
	missed = [line.split("\t")[1] for line in done.stdout.splitlines()
	          if line.startswith("miss\t")]
	path_marker = next((line.split("\t")[1] for line in done.stdout.splitlines()
	                    if line.startswith("path\t")), "ritual")
	if path_marker == "migrator":
		report.fail("project", "обязательная топология неполна: " + ", ".join(missed)
		            + " — лечение: перенос покрытия по канону скилла 1c-test-contour "
		            "(архив docs/omp-migrated — только источник) и демонтаж "
		            "юнит-стека, не полный ритуал навыка", code="project.topology")
	else:
		report.fail("project", "обязательная топология неполна: " + ", ".join(missed)
		            + " — навык 1c-project-layout, ПОЛНЫЙ ритуал со всеми вопросами "
		            "(не молчаливое дооснащение дефолтами)", code="project.topology")


def check_build_out(report: Report, root: Path) -> None:
	"""`build/out`: канон верхнего уровня; свалка — WARN, каталог опционален."""
	out_dir = root / "build" / "out"
	if not out_dir.is_dir():
		return
	canon = {"cf", "cfe", "epf", "erf", "reports", "tmp"}
	try:
		foreign = sorted(path.name for path in out_dir.iterdir()
		                 if not (path.is_dir() and path.name in canon))
	except OSError:
		report.warn("project", "build/out не читается — раскладка не сверялась",
		            code="project.build-out")
		return
	if foreign:
		shown = ", ".join(foreign[:8]) + (", …" if len(foreign) > 8 else "")
		report.warn("project", f"build/out: вне канонных каталогов ({len(foreign)}): "
		            f"{shown} — правило: {'/'.join(sorted(canon))}; раскладывает "
		            "python3 $DSH_1C_ROOT/scripts/topology_fix.py <проект> "
		            "(запись со ссылкой в коде — вручную, скилл 1c-project-layout)",
		            code="project.build-out")


def check_style(report: Report, root: Path) -> None:
	"""Движок стиля: env → PATH → вендоренный пак в раскладке проекта."""
	engine = os.environ.get("1C_STYLE_ENGINE") or ""
	if engine and Path(engine).exists():
		report.ok("project", f"движок стиля: env 1C_STYLE_ENGINE ({engine})")
		return
	if shutil.which("bsl-style-engine"):
		report.ok("project", "движок стиля: bsl-style-engine в PATH")
		return
	hit = find_input(root, "skills/1c-bsl-code-style/scripts/bsl_style_check.py")
	if hit is not None:
		report.ok("project", f"движок стиля: вендоренный пак ({hit[1]})")
		return
	report.warn("project", "движок стиля не найден — bsl-style-gate пропускает "
	            "проверки (вендорь пак 1c-bsl-code-style в раскладку проекта)",
	            code="project.style-missing")


def registry_path() -> Path:
	"""Реестр проектов: `projects.json` в корне состояния."""
	return state_root()[0] / REGISTRY


# Раскладка записи реестра: канон DSH (legacy-раскладки сняты в Т10).
REGISTRY_LAYOUT = {LAYOUT_DIRS[0]: "dsh"}


def check_registry(report: Report, root: Path) -> None:
	"""Запись проекта в реестре: есть и совпадает с фактом.

	Реестр ведётся при переводе парка; отсутствие записи — WARN,
	расхождение записи с фактом — WARN: факт главнее, запись обновляет
	оператор. Версия в записи — на момент перевода, не пин.
	Машинное поле `registry` раздела project: ok / missing / diverged /
	unreadable.
	"""
	path = registry_path()
	if not path.is_file():
		report.warn("project", f"реестр проектов отсутствует ({path}) — "
		            "запись создаёт перевод проекта в парк", code="project.registry-missing",
		            registry="missing")
		return
	data, error = load_json(path)
	if error is not None or data is None or not isinstance(data.get("projects"), dict):
		report.warn("project", f"реестр проектов не читается ({path}): "
		            f"{error or 'нет поля projects'}",
		            code="project.registry-unreadable", registry="unreadable")
		return
	entry = data["projects"].get(str(root))
	if not isinstance(entry, dict):
		report.warn("project", f"проекта нет в реестре ({path}) — запись "
		            "создаёт перевод проекта в парк", code="project.registry-missing",
		            registry="missing")
		return
	layout_dir = report.sections["layout"].get("dir")
	actual = REGISTRY_LAYOUT.get(layout_dir)
	problems = []
	if entry.get("path") != str(root):
		problems.append("путь")
	if actual is None:
		if entry.get("layout") == "none":
			# Контур не развёрнут: запись честно несёт none — подтверждаем.
			report.ok("project", "реестр: контур не развёрнут, запись подтверждает "
			            "(раскладка none)", registry="ok")
			return
		problems.append("раскладка не определена (входы контура не найдены)")
	elif entry.get("layout") != actual:
		problems.append("раскладка")
	if problems:
		report.warn("project", f"реестр разошёлся с фактом: "
		            f"{', '.join(problems)} — факт главнее, обнови запись "
		            "реестра", code="project.registry-diverged",
		            registry="diverged")
		return
	report.ok("project", f"реестр: запись совпадает с фактом (раскладка "
	            f"{entry.get('layout')}, версия контура на момент перевода "
	            f"{entry.get('contour_version') or '?'}, "
	            f"{entry.get('migrated_at') or '?'})", registry="ok")


def record_doctor(root: Path, status: str) -> None:
	"""Дописать результат doctor в запись реестра; запись не создаёт.

	Вызывается после печати отчёта. Ошибка записи — предупреждение в
	stderr; нечитаемый реестр уже назван в разделе project, повторно
	не шумим. Реестр — журнал, а не гейт.
	"""
	def mutate(data):
		entry = data["projects"].get(str(root))
		if not isinstance(entry, dict):
			return False
		entry["doctor"] = {
			"status": status,
			"checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
		}
		return True

	ok, error = update_registry(mutate)
	if not ok and error and error.startswith("реестр не записан"):
		print(f"doctor: {error}", file=sys.stderr)


def check_project(report: Report, root: Path, project: dict) -> None:
	"""Проект: v8project.yaml, платформа, топология, build/out, стиль, реестр."""
	v8_path = root / "v8project.yaml"
	if not v8_path.is_file():
		report.fail("project", "v8project.yaml не найден — это не проект 1С или "
		            "файл не создан", code="project.no-v8project")
		return
	v8text = read_text(v8_path) or ""
	local_text = read_text(root / "v8project.local.yaml") or ""
	report.ok("project", "v8project.yaml на месте")
	contour = project.get("contourInfo") or {}
	report.sections["project"]["contour"] = project.get("contourInfo")
	# local и db-share — рядом с contour: машинный факт и объявленный шаринг.
	report.sections["project"]["local"] = project.get("localInfo") \
		or {"root": None, "verified": False}
	report.sections["project"]["share"] = project.get("shareInfo")
	report.ok(
		"project",
		f"контур: {contour.get('kind', '?')} "
		f"(источник {contour.get('source', '?')}); "
		f"база: {contour.get('connection') or 'не объявлена'}")
	check_v8project(report, v8text, local_text)
	check_platform(report, root, v8text, local_text, project["contour"])
	check_platform_pin(report, root, v8text, local_text)
	check_topology(report, root)
	check_build_out(report, root)
	check_style(report, root)
	check_registry(report, root)
	migration_summary(report, root)


# ── 7. state ────────────────────────────────────────────────────────────────
# Корень состояния — contour_paths.state_root (общий слой раскладок).


def check_state(report: Report) -> None:
	"""Состояние гейтов: корень, замки инфобаз и стендов, журнал решений."""
	root, source = state_root()
	data = {"dir": str(root), "source": source}
	locks = sorted((root / "ib-locks").glob("*.json")) if (root / "ib-locks").is_dir() else []
	stand_locks = sorted((root / "stand-locks").glob("*.json")) \
		if (root / "stand-locks").is_dir() else []
	data["locks"] = len(locks)
	data["standLocks"] = len(stand_locks)
	if locks or stand_locks:
		report.warn("state", f"замков инфобаз: {len(locks)}, замков стендов: "
		            f"{len(stand_locks)} — просроченные снимает session_clean на "
		            "старте; мёртвые замки стендов — topology_fix.py",
		            code="state.locks")
	else:
		report.ok("state", f"замков инфобаз и стендов нет (состояние: {root}, {source})")
	audit = root / "logs" / "rule-audit.jsonl"
	count = 0
	if audit.is_file():
		try:
			count = sum(1 for line in audit.read_text(encoding="utf-8").splitlines()
			            if line.strip())
		except OSError as error:
			report.warn("state", f"журнал гейтов не читается ({audit}): "
			            f"{error.strerror or error} — проверь права",
			            code="state.audit-unreadable")
			data["audit"] = None
			count = None
		if count is not None:
			report.ok("state", f"журнал гейтов: {count} записей ({audit})")
			data["audit"] = count
	else:
		report.ok("state", f"журнал гейтов пуст — решения ещё не писались ({audit})")
		data["audit"] = 0
	report.sections["state"].update(data)


# ── 8. fix: механическая конвергенция (--fix) ───────────────────────────────
# Только механические идемпотентные действия в границах проекта. Чужое
# значение providers и tracked-файлы не перетираются — их решает владелец.
# Без --fix этот блок не вызывается: doctor остаётся read-only.


def _cmdline_file_paths(argv: list) -> list:
	"""Пути файловых баз из cmdline процесса: `File=` и флаг `/F`."""
	paths = []
	for arg in argv:
		for match in re.finditer(r"(?i)\bfile=([^;]+)", arg):
			paths.append(match.group(1).strip().strip("'\""))
		match = re.match(r"^/F(.+)$", arg)
		if match:
			paths.append(match.group(1).strip().strip("'\""))
	return paths


def select_designer_pids(processes: list, base_dirs) -> list:
	"""Отобрать pid осиротевших `1cv8 DESIGNER` на базы проекта (чистая функция).

	@param processes: список `(pid, argv)` — argv как из /proc/<pid>/cmdline.
	@param base_dirs: абсолютные каталоги баз ЭТОГО проекта.
	@return: pid процессов DESIGNER (не ENTERPRISE), чей абсолютный `File=`
	         лежит внутри баз проекта. Чужие пути не отбираются никогда;
	         относительный `File=` чужого cwd не утверждается (как db_status).
	Юнит-тестируется без реальных процессов и убийств.
	"""
	bases = [Path(os.path.realpath(str(base))) for base in base_dirs]
	selected = []
	for pid, argv in processes:
		if not argv or not Path(argv[0]).name.startswith("1cv8"):
			continue
		modes = {arg.upper() for arg in argv[1:]}
		if "DESIGNER" not in modes or "ENTERPRISE" in modes:
			continue
		for raw in _cmdline_file_paths(argv):
			if not raw.startswith("/"):
				continue
			path = Path(os.path.realpath(raw))
			if any(path == base or base in path.parents for base in bases):
				selected.append(pid)
				break
	return selected


def _project_base_dirs(root: Path) -> set:
	"""Каталоги баз проекта: build/ и файловая привязка infobases.origin."""
	bases = {Path(os.path.realpath(str(root / "build")))}
	conn = ib_lock.resolve_infobase_connection(str(root)) or ""
	for part in ib_lock.split_connection(conn):
		stripped = part.strip()
		if stripped.lower().startswith("file="):
			value = stripped[5:].strip().strip("'\"")
			if value:
				full = value if value.startswith("/") else str(root / value)
				bases.add(Path(os.path.realpath(full)))
	return bases


def _live_processes() -> list:
	"""`(pid, argv)` живых процессов из /proc — тонкий слой над отбором."""
	procs = []
	for name in os.listdir("/proc"):
		if not name.isdigit():
			continue
		try:
			raw = Path(f"/proc/{name}/cmdline").read_bytes()
		except OSError:
			continue
		argv = [arg.decode("utf-8", "replace") for arg in raw.split(b"\0") if arg]
		if argv:
			procs.append((int(name), argv))
	return procs


def _resolve_runner():
	"""Бинарник v8-runner из кэша рантаймов Unica по версии unica.yaml."""
	try:
		version = load_unica_versions()["v8-runner"]
		target = unica_bundle.target()
	except RuntimeError:
		return None
	runtimes = unica_bundle.runtime_cache() / "v8-runner"
	for path in sorted(runtimes.glob(f"{version}--*/{target}/*/v8-runner")):
		if path.is_file() and os.access(str(path), os.X_OK):
			return path
	return None


def _purge_ib_locks() -> list:
	"""Снять просроченные замки ИБ (TTL истёк) — логика ib_lock/session_clean."""
	directory = ib_lock.session_state_dir("ib-locks")
	if not directory.is_dir():
		return []
	removed = []
	for path in sorted(directory.glob("*.json")):
		if ib_lock._is_stale(ib_lock._read_lock(path) or {}):
			try:
				path.unlink()
				removed.append(path.name)
			except OSError:
				pass
	return removed


def _fix_runner(root: Path, report: Report, act) -> None:
	"""Остановить живые дизайнер-агенты раннера этого проекта."""
	runner = _resolve_runner()
	if runner is None:
		report.warn("fix", "v8-runner не найден в кэше рантаймов — остановка "
		            "дизайнер-агентов пропущена", code="fix.runner-missing")
		return
	# cwd проекта уже root: `--workdir` заставляет раннер пересчитать
	# localPath от корня и упасть на «localPath overlaps workPath»
	# («agent stop» — exit 2, конвергенция не работает).
	command = [str(runner), "agent", "stop", "--json-message"]
	try:
		done = subprocess.run(command, capture_output=True, text=True,
		                      timeout=120, cwd=str(root))
	except (OSError, subprocess.TimeoutExpired) as error:
		report.warn("fix", f"v8-runner agent stop не отработал "
		            f"({type(error).__name__})", code="fix.runner-stop")
		return
	try:
		envelope = json.loads(done.stdout or "{}")
	except json.JSONDecodeError:
		envelope = {}
	data = envelope.get("data") or {}
	stopped = data.get("stopped") or []
	refused = data.get("refused") or []
	if stopped:
		act("ok", "fix.runner-stop", "остановлены дизайнер-агенты раннера: "
		    + ", ".join(str(item) for item in stopped))
	if refused:
		act("warn", "fix.runner-stop", "агенты отказали в остановке: "
		    + ", ".join(str(item) for item in refused))
	if done.returncode != 0:
		report.warn("fix", f"v8-runner agent stop exit {done.returncode} — "
		            "проверь вручную", code="fix.runner-stop")


def _fix_designers(root: Path, report: Report, act) -> None:
	"""SIGTERM осиротевшим 1cv8 DESIGNER на базы проекта; pid в отчёт."""
	pids = select_designer_pids(_live_processes(), _project_base_dirs(root))
	for pid in pids:
		try:
			os.kill(pid, signal.SIGTERM)
			act("ok", "fix.designer-kill",
			    f"SIGTERM осиротевшему 1cv8 DESIGNER (pid {pid})")
		except OSError as error:
			report.warn("fix", f"pid {pid}: SIGTERM не доставлен ({error})",
			            code="fix.designer-kill")


def _fix_ibsrv(root: Path, report: Report, act) -> None:
	"""Погасить публикацию ibsrv, держащую файловую базу проекта."""
	build = Path(os.path.realpath(str(root / "build")))
	work_dirs = set()
	for _pid, argv in _live_processes():
		for arg in argv:
			if not arg.startswith("--config="):
				continue
			cfg = Path(os.path.realpath(arg[len("--config="):]))
			parent = cfg.parent
			if cfg.name == "ibases.json" and (parent == build or build in parent.parents):
				work_dirs.add(parent)
	if not work_dirs:
		return
	script = Path(__file__).resolve().parent / "publish_ib.sh"
	for work_dir in sorted(work_dirs):
		instance = work_dir.name[len(".ibsrv-"):] \
			if work_dir.name.startswith(".ibsrv-") else ""
		command = ["bash", str(script), "stop"]
		if instance:
			command += ["--instance", instance]
		try:
			done = subprocess.run(command, capture_output=True, text=True,
			                      timeout=120, cwd=str(root))
			rc = done.returncode
		except (OSError, subprocess.TimeoutExpired):
			rc = 1
		if rc == 0:
			act("ok", "fix.ibsrv-stop", f"погашена публикация ibsrv ({work_dir.name})")
		else:
			report.warn("fix", "публикация ibsrv не погашена скриптом — лечение: "
			            + " ".join(command), code="fix.ibsrv-manual")


def _fix_contour_local(root: Path, act) -> None:
	"""Удалить унаследованный local в git-ворктри; основное дерево не трогать.

	Унаследованный — local без `root` либо с чужим root: факт недействителен,
	и доставка не смонтирует базу этого дерева. Удаление — `unlink`
	абсолютного пути под корнем проекта, по строке отчёта на файл. В
	основном дереве local — легитимный факт до перезапуска стенда:
	автоматически не удаляется, причина называется.
	"""
	worktree = is_worktree(root)
	tree = Path(root).resolve()
	for name in LAYOUT_DIRS:
		path = root / name / "contour.local.json"
		if not path.is_file():
			continue
		data, error = load_json(path)
		if error is not None or data is None:
			continue  # битый вход называет диагностика, не --fix
		if local_fact(root, data, True)["kind"] not in ("no-root", "foreign"):
			continue
		absolute = Path(os.path.abspath(str(path)))
		try:
			absolute.relative_to(tree)
		except ValueError:
			act("fail", "fix.contour-local",
			    f"local вне корня проекта — не удаляю ({absolute})")
			continue
		if not worktree:
			act("warn", "fix.contour-local-main",
			    f"local основного дерева не удалён ({absolute}): до "
			    f"перезапуска стенда это легитимный факт — перезапусти "
			    f"стенд, стартер перепишет root")
			continue
		# Лексический путь под корнем ещё не значит файл в дереве: `.dsh/1c`
		# (или сам local) может быть симлинком наружу. Удалять можно только
		# resolved-путь под resolved-корнем; иначе — именованный отказ.
		try:
			resolved = path.resolve()
		except (OSError, RuntimeError, ValueError) as error:
			act("fail", "fix.contour-local-outside",
			    f"local не разрешается ({absolute}): {error} — не удаляю")
			continue
		try:
			resolved.relative_to(tree)
		except ValueError:
			act("fail", "fix.contour-local-outside",
			    f"local ведёт за пределы дерева ({absolute} → {resolved}); "
			    f"корень дерева — {tree}; раскладка {name} — симлинк "
			    f"наружу, не удаляю")
			continue
		try:
			absolute.unlink()
		except OSError as error:
			act("fail", "fix.contour-local",
			    f"унаследованный local не удалён ({absolute}): {error}")
			continue
		act("ok", "fix.contour-local", f"удалён унаследованный local: "
		    f"{absolute} — root перепишет стартер при подъёме стенда")


def apply_fix(report: Report, root: Path) -> None:
	"""Механическая конвергенция проекта к эталону чистой установки.

	Каждое действие печатается и попадает в раздел `fix` (перечень действий
	с кодами). Идемпотентно: повторный прогон ничего не меняет.
	"""
	report.sections.setdefault(
		"fix", {"status": "ok", "code": "fix.ok", "message": "", "messages": []})
	actions, conflicts = [], []

	def act(level, code, message):
		actions.append({"code": code, "message": message})
		getattr(report, level)("fix", message, code=code)

	# 0. унаследованный local в git-ворктри: чужой факт недействителен.
	_fix_contour_local(root, act)

	# a. пины providers: недостающие ibcmd дописываются, чужое — конфликт.
	added, prov_conflicts, removed = topology_fix.fix_providers(root, False)
	if added:
		act("ok", "fix.providers", "дописаны пины ibcmd: " + ", ".join(added))
	for item in removed:
		act("ok", "fix.providers-cluster",
		    f"{item} снят: на кластерной ИБ у операции единственный исполнитель")
	for item in prov_conflicts:
		conflicts.append(item)
		act("fail", "fix.providers-conflict",
		    f"чужой исполнитель {item} — не перетирается, решает владелец")

	# b. топология build/out.
	moved, skipped = topology_fix.fix_build_out(root, False)
	if moved:
		act("ok", "fix.build-out", "разложено build/out: " + "; ".join(moved))
	for item in skipped:
		act("warn", "fix.build-out-skip", f"build/out пропущено: {item}")

	# c. просроченные замки ИБ и мёртвые замки стендов.
	removed_ib = _purge_ib_locks()
	if removed_ib:
		act("ok", "fix.ib-locks", "сняты просроченные замки ИБ: "
		    + ", ".join(removed_ib))
	removed_stand = topology_fix.fix_stand_locks(False)
	if removed_stand:
		act("ok", "fix.stand-locks", "сняты мёртвые замки стендов: "
		    + "; ".join(removed_stand))

	# d. живое состояние строго в границах проекта.
	_fix_runner(root, report, act)
	_fix_designers(root, report, act)
	_fix_ibsrv(root, report, act)

	report.sections["fix"]["actions"] = actions
	report.sections["fix"]["conflicts"] = conflicts
	if not actions:
		report.ok("fix", "конвергенция: чисто — нечего делать")


# ── вход ────────────────────────────────────────────────────────────────────

USAGE = ("Запуск: python3 doctor.py [project-root] [--json] [--no-ping] "
         "[--profile NAME] [--fix]\n"
         "  --fix  механическая конвергенция проекта к эталону чистой установки:\n"
         "         унаследованный local в git-ворктри, пины ibcmd, раскладка\n"
         "         build/out, просроченные замки, остановка дизайнер-агентов и\n"
         "         осиротевших DESIGNER в границах проекта, публикация ibsrv.\n"
         "         Без --fix read-only.")


def parse_args(argv):
	"""Разбор аргументов; `(flags, ошибка)` — неизвестный флаг не глотается."""
	flags = {"json": False, "no_ping": False, "profile": "", "root": "",
	         "help": False, "fix": False}
	index = 0
	while index < len(argv):
		argument = argv[index]
		if argument in ("-h", "--help"):
			flags["help"] = True
		elif argument == "--json":
			flags["json"] = True
		elif argument == "--no-ping":
			flags["no_ping"] = True
		elif argument == "--fix":
			flags["fix"] = True
		elif argument == "--profile":
			index += 1
			if index >= len(argv):
				return None, "у --profile нет значения"
			flags["profile"] = argv[index]
		elif argument.startswith("--profile="):
			flags["profile"] = argument.split("=", 1)[1]
		elif argument.startswith("-"):
			return None, f"неизвестный флаг: {argument}"
		elif not flags["root"]:
			flags["root"] = argument
		else:
			return None, f"лишний аргумент: {argument}"
		index += 1
	return flags, None


def main() -> int:
	flags, error = parse_args(sys.argv[1:])
	if error is not None:
		print(f"doctor: {error}\n{USAGE}", file=sys.stderr)
		return 2
	if flags["help"]:
		print(USAGE)
		return 0
	root = Path(flags["root"] or os.getcwd()).resolve()
	dsh_home = Path(os.environ.get("DSH_HOME") or Path.home() / ".dsh").expanduser()
	report = Report(flags["json"])
	bundle = check_bundle(report, dsh_home, flags["profile"])
	check_delivery(report, dsh_home, bundle)
	check_skills(report, dsh_home, bundle, root)
	project = check_mcp(report, root, flags["no_ping"], bundle)
	check_layout(report, root)
	check_project(report, root, project)
	check_state(report)
	if flags["fix"]:
		apply_fix(report, root)
	code = report.finish(root, dsh_home)
	record_doctor(root, report.status)
	return code


if __name__ == "__main__":
	sys.exit(main())
