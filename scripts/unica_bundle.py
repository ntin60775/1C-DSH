#!/usr/bin/env python3
"""unica_bundle.py — установленный бандл Unica в профиле DSH (stdlib).

Юнику ставит upstream DSH-плагин `@ingvarconsulting/unica` в профиль, а не
глобальная установка на машину. Раскладка одна:

    $DSH_HOME/profiles/<профиль>/node_modules/@ingvarconsulting/unica

Профиль выбирается явно (`--profile`), из `DSH_PROFILE`, иначе — по
единственному профилю с установленным бандлом; несколько претендентов —
ошибка, а не угадывание.

Внутри бандла: `runtime-manifest.json` (версии поставки), `bootstrap/bin/
<платформа>/unica-bootstrap` (точка входа MCP), `skills/` (50 скиллов).
Рантайм качается bootstrap'ом в `$DSH_HOME/unica/runtimes`.
"""
from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path

BUNDLE = "@ingvarconsulting/unica"
TARGETS = {
	# Ровно платформы поставки бандла (bootstrap/bin/<платформа>).
	("linux", "x86_64"): "linux-x64",
	("linux", "amd64"): "linux-x64",
	("darwin", "arm64"): "darwin-arm64",
	("darwin", "aarch64"): "darwin-arm64",
	("win32", "amd64"): "win-x64",
	("win32", "x86_64"): "win-x64",
}


def dsh_home(env=None) -> Path:
	"""Корень DSH: `DSH_HOME` или `~/.dsh`."""
	source = env if env is not None else os.environ
	configured = source.get("DSH_HOME") or ""
	return Path(configured).expanduser() if configured else Path.home() / ".dsh"


def bundle_path(profile_dir: Path) -> Path:
	"""Каталог бандла внутри профиля (симлинк pnpm разворачивается)."""
	return (Path(profile_dir) / "node_modules" / BUNDLE).resolve()


def candidates(home: Path | None = None) -> list[tuple[str, Path]]:
	"""Профили с установленным бандлом: `(имя, каталог бандла)`."""
	root = (home or dsh_home()) / "profiles"
	if not root.is_dir():
		return []
	found = []
	for profile in sorted(path for path in root.iterdir() if path.is_dir()):
		package = bundle_path(profile)
		if package.is_dir():
			found.append((profile.name, package))
	return found


def find(profile: str = "", home: Path | None = None, env=None) -> tuple[str, Path]:
	"""Бандл профиля: явный, из `DSH_PROFILE`, иначе единственный.

	@param profile: имя профиля из `--profile`; пусто — взять из окружения.
	@param home: корень DSH; пусто — `dsh_home(env)`.
	@param env: окружение процесса (для `DSH_PROFILE`).
	@returns пара `(имя профиля, каталог бандла)`.
	@raises RuntimeError - бандла нет или профиль не назван однозначно.
	"""
	source = env if env is not None else os.environ
	name = profile or source.get("DSH_PROFILE") or ""
	base = home or dsh_home(source)
	if name:
		package = bundle_path(Path(base) / "profiles" / name)
		if not package.is_dir():
			raise RuntimeError(
				f"бандл {BUNDLE} не установлен в профиле {name} ({package}) — "
				"ставится каталогом custom plugin indexes (docs/UNICA.md)")
		return name, package
	found = candidates(base)
	if not found:
		raise RuntimeError(
			f"бандл {BUNDLE} не найден ни в одном профиле ({Path(base) / 'profiles'}) — "
			"ставится каталогом custom plugin indexes (docs/UNICA.md)")
	if len(found) > 1:
		names = ", ".join(item[0] for item in found)
		raise RuntimeError(
			f"бандл {BUNDLE} стоит в нескольких профилях ({names}) — назови профиль "
			"через --profile или DSH_PROFILE")
	return found[0]


def target() -> str:
	"""Платформа бандла: каталог `bootstrap/bin/<платформа>`."""
	key = (sys.platform, platform.machine().lower())
	value = TARGETS.get(key)
	if not value:
		raise RuntimeError(f"платформа {sys.platform}/{platform.machine()} не поддержана бандлом")
	return value


def bootstrap(bundle: Path) -> Path:
	"""Исполняемый bootstrap бандла — точка входа MCP-сервера."""
	name = "unica-bootstrap.exe" if sys.platform.startswith("win") else "unica-bootstrap"
	path = Path(bundle) / "bootstrap" / "bin" / target() / name
	if not path.is_file():
		raise RuntimeError(f"bootstrap бандла не найден ({path}) — переустанови бандл")
	return path


def command(bundle: Path) -> list[str]:
	"""Аргументы запуска MCP: bootstrap `run` с корнем плагина."""
	return [str(bootstrap(bundle)), "run", "--plugin-root", str(Path(bundle))]


def environment() -> dict:
	"""Handoff рантайма — те же переменные, что ставит плагин."""
	home = dsh_home()
	return {
		"UNICA_HOST_CONTEXT_REQUIRED": "1",
		"UNICA_RUNTIME_CACHE_DIR": str(runtime_cache(home)),
		"UNICA_PROVIDER_STATE_DIR": str(home / "unica" / "provider-state"),
	}


def runtime_cache(home: Path | None = None) -> Path:
	"""Кэш рантаймов: `$DSH_HOME/unica/runtimes`."""
	return (home or dsh_home()) / "unica" / "runtimes"


def skills(bundle: Path) -> Path:
	"""Каталог скиллов внутри бандла."""
	return Path(bundle) / "skills"


def manifest(bundle: Path) -> dict:
	"""`runtime-manifest.json` бандла; битый — RuntimeError."""
	path = Path(bundle) / "runtime-manifest.json"
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except OSError as error:
		raise RuntimeError(f"манифест бандла не читается ({path}): {error}") from error
	except json.JSONDecodeError as error:
		raise RuntimeError(f"манифест бандла битый ({path}): {error}") from error
	if not isinstance(data, dict):
		raise RuntimeError(f"манифест бандла не объект ({path})")
	return data