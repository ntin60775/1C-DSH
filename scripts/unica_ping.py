#!/usr/bin/env python3
"""unica_ping.py — живая проверка MCP-сервера Юники из бандла профиля DSH.

Юнику ставит upstream DSH-плагин `@ingvarconsulting/unica` в профиль
(`$DSH_HOME/profiles/<профиль>/node_modules/...`), глобальной установки нет.
Проверка берёт bootstrap бандла (`unica-bootstrap run --plugin-root ...`) —
это и есть MCP-сервер — и прогоняет тот же handshake, что DSH при старте
сессии: initialize 2025-11-25 → initialized → tools/list. Плагин форсирует
legacy-согласование, поэтому каталог — 12 инструментов: 9 базовых,
включая `dependencies.install`, и `task.*`.
На stdin EOF сервер корректно завершается — это ожидаемо.

Проверяет:
  - бандл найден в профиле (`--profile`, `DSH_PROFILE` или единственном);
  - сервер отвечает и называет версию из serverInfo;
  - набор глаголов tools/list содержит все 12 обязательных.

Exit: 0 — жив и совместим; 1 — бандла нет/не стартует/не совместим;
2 — таймаут (по умолчанию 120 с; первый старт качает рантаймы — минуты,
повтори позже).

Запуск: python3 unica_ping.py [--timeout=S] [--json] [--project=PATH]
        [--profile=NAME]
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import unica_bundle

HANDSHAKE = (
	'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"1c-dsh-doctor","version":"0"}}}\n'
	'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
	'{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
)

# Весь каталог бандла: task.* есть только у legacy-согласования 2025-11-25.
REQUIRED_VERBS = {
	"view", "apply", "resolve", "search", "check", "diff", "run", "docs",
	"dependencies.install", "task.get", "task.result", "task.cancel",
}


def parse_tools(text: str):
	"""(server_version, verbs) из stdout handshake; ('', set()) если ответа нет."""
	version, verbs = "", set()
	for line in text.splitlines():
		try:
			msg = json.loads(line)
		except json.JSONDecodeError:
			continue
		if not isinstance(msg, dict):
			continue  # не-объектная строка в stdout — не наш ответ
		if msg.get("id") == 1 and "result" in msg:
			version = str((msg["result"].get("serverInfo") or {}).get("version") or "")
		if msg.get("id") == 2 and "result" in msg:
			for tool in msg["result"].get("tools", []):
				name = str(tool.get("name") or "")
				if name.startswith("unica."):
					name = name[len("unica."):]
				verbs.add(name)
	return version, verbs


def ping(timeout_s: int, project: str = "", profile: str = ""):
	"""(код, сообщение, verbs, версия) — код: 0 ок, 1 упал, 2 таймаут."""
	try:
		_, bundle = unica_bundle.find(profile=profile)
		command = unica_bundle.command(bundle)
	except RuntimeError as error:
		return 1, str(error), set(), ""
	env = dict(os.environ)
	env.update(unica_bundle.environment())
	cwd = str(Path(project).expanduser()) if project else None
	try:
		done = subprocess.run(
			command, input=HANDSHAKE, capture_output=True, text=True,
			timeout=timeout_s, env=env, cwd=cwd)
	except subprocess.TimeoutExpired:
		return 2, ("таймаут: вероятно, первый старт качает рантаймы (минуты); "
		           "повтори позже или проверь сеть до github.com"), set(), ""
	except OSError as error:
		return 1, f"bootstrap бандла не запустился: {command[0]}: {error}", set(), ""
	if done.returncode != 0 and not done.stdout.strip():
		return 1, (f"сервер бандла exit {done.returncode}: "
		           f"{(done.stderr or '').strip()[:200] or 'без вывода'}"), set(), ""
	version, verbs = parse_tools(done.stdout)
	if not verbs:
		return 1, (f"сервер не ответил на tools/list (exit {done.returncode}): "
		           f"{(done.stderr or '').strip()[:200]}"), set(), version
	missing = REQUIRED_VERBS - verbs
	if missing:
		return 1, f"сервер {version or '?'} без обязательных глаголов: {sorted(missing)}", verbs, version
	return 0, f"unica {version or '?'} жив: {len(verbs)} глаголов", verbs, version


def main() -> int:
	timeout_s = 120
	project = ""
	profile = ""
	for argument in sys.argv[1:]:
		if argument.startswith("--timeout="):
			try:
				timeout_s = int(argument.split("=", 1)[1])
			except ValueError:
				print(f"unica_ping: --timeout ждёт секунды, не "
				      f"{argument.split('=', 1)[1]!r}", file=sys.stderr)
				return 2
		elif argument.startswith("--project="):
			project = argument.split("=", 1)[1]
		elif argument.startswith("--profile="):
			profile = argument.split("=", 1)[1]
	as_json = "--json" in sys.argv
	code, message, verbs, version = ping(timeout_s, project, profile)
	if as_json:
		print(json.dumps({"code": code, "message": message, "version": version,
		                  "verbs": sorted(verbs)}, ensure_ascii=False))
	else:
		print(message)
	return code


if __name__ == "__main__":
	sys.exit(main())
