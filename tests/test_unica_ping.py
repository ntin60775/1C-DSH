#!/usr/bin/env python3
"""Тесты unica_ping.py: бандл профиля DSH и контракт handshake.

Цели (правило качества — .agents/skills/testing/references/quality-rule.md):
  spec: тикет unica-017 — живость MCP из бандла `@ingvarconsulting/unica`:
        профиль DSH, bootstrap `run --plugin-root`, handshake 2025-11-25,
        каталог; протокол и глаголы — docs/UNICA.md;
  spec: tickets/unica-018-dsh-030/02-unica-018-catalog.md — каталог 12
        инструментов (9 базовых, включая `dependencies.install`, и 3
        `task.*`);
  invariant: handoff окружения и cwd проекта уходят серверу так же, как их
        ставит плагин (`unica_bundle.environment`: кэш рантаймов и состояние
        провайдеров под `$DSH_HOME/unica`).

Ping запускает bootstrap бандла, поэтому живого MCP тест не поднимает:
бандл поддельный — shell-скрипт отвечает на строки handshake и записывает
полученное окружение. Запуск: python3 tests/test_unica_ping.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import check, summary  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import unica_bundle  # noqa: E402
import unica_ping  # noqa: E402

PACKAGE = Path("node_modules") / "@ingvarconsulting" / "unica"
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "unica_ping.py"

VERBS = (
	'{"name":"unica.view"},{"name":"unica.apply"},{"name":"unica.resolve"},'
	'{"name":"unica.search"},{"name":"unica.check"},{"name":"unica.diff"},'
	'{"name":"unica.run"},{"name":"unica.docs"},'
	'{"name":"unica.dependencies.install"},{"name":"unica.task.get"},'
	'{"name":"unica.task.result"},{"name":"unica.task.cancel"}'
)
VERBS_NO_CANCEL = VERBS.replace(',{"name":"unica.task.cancel"}', '')
VERBS_NO_DEPENDENCIES = VERBS.replace(
	',{"name":"unica.dependencies.install"}', '')
REQUIRED = {
	"view", "apply", "resolve", "search", "check", "diff", "run", "docs",
	"dependencies.install", "task.get", "task.result", "task.cancel",
}

# Раскладка платформы — литерал из манифеста бандла, не из модуля: мутация
# `TARGETS` должна ронять фикстуру, а не подстраивать её.
PLATFORM = {
	"linux": "linux-x64",
	"darwin": "darwin-arm64",
	"win32": "win-x64",
}


def server(verbs: str = VERBS, version: str = "0.17.0") -> str:
	"""Поддельный bootstrap: handshake по stdin, слепок env — в PING_MARK_DIR."""
	return f'''#!/bin/sh
printf '%s\\n' "$@" > "$PING_MARK_DIR/args.txt"
printf '%s' "$PWD" > "$PING_MARK_DIR/pwd.txt"
printf '%s' "$UNICA_HOST_CONTEXT_REQUIRED" > "$PING_MARK_DIR/host.txt"
printf '%s' "$UNICA_RUNTIME_CACHE_DIR" > "$PING_MARK_DIR/cache.txt"
printf '%s' "$UNICA_PROVIDER_STATE_DIR" > "$PING_MARK_DIR/state.txt"
: > "$PING_MARK_DIR/requests.txt"
while IFS= read -r line; do
  printf '%s\\n' "$line" >> "$PING_MARK_DIR/requests.txt"
  case "$line" in
    *initialize*) printf '%s\\n' '{{"jsonrpc":"2.0","id":1,"result":{{"serverInfo":{{"version":"{version}"}}}}}}' ;;
    *tools/list*) printf '%s\\n' '{{"jsonrpc":"2.0","id":2,"result":{{"tools":[{verbs}]}}}}' ;;
  esac
done
'''


def write_bundle(home: Path, profile: str, body: str) -> Path:
	"""Фейковый бандл профиля: bootstrap, манифест и каталог скиллов."""
	bundle = home / "profiles" / profile / PACKAGE
	bootstrap = bundle / "bootstrap" / "bin" / PLATFORM[sys.platform] / "unica-bootstrap"
	bootstrap.parent.mkdir(parents=True, exist_ok=True)
	bootstrap.write_text(body, encoding="utf-8")
	bootstrap.chmod(0o755)
	(bundle / "runtime-manifest.json").write_text('{"schema":2}', encoding="utf-8")
	(bundle / "skills").mkdir(exist_ok=True)
	return bundle


def marked(mark: Path, name: str) -> str:
	"""Слепок, записанный поддельным bootstrap."""
	return (mark / name).read_text(encoding="utf-8")


def main() -> int:
	names = ("DSH_HOME", "DSH_PROFILE", "HOME", "PING_MARK_DIR")
	old_env = {name: os.environ.get(name) for name in names}
	with tempfile.TemporaryDirectory() as tmp:
		base = Path(tmp)
		home = base / "dsh"
		home.mkdir()
		project = base / "project"
		project.mkdir()
		mark = base / "mark"
		mark.mkdir()
		os.environ["DSH_HOME"] = str(home)
		os.environ["HOME"] = str(home)
		os.environ["PING_MARK_DIR"] = str(mark)
		os.environ.pop("DSH_PROFILE", None)
		try:
			code, message, _verbs, _version = unica_ping.ping(60, str(project))
			check("бандла нет — код 1", code == 1, message)
			check("бандла нет — текст называет бандл",
			      "бандл @ingvarconsulting/unica" in message, message)
			check("бандла нет — подсказка docs/UNICA.md",
			      "docs/UNICA.md" in message, message)

			bundle = write_bundle(home, "web", server())
			check("обязательных глаголов ровно 12",
			      unica_ping.REQUIRED_VERBS == REQUIRED,
			      sorted(unica_ping.REQUIRED_VERBS))
			check("handshake несёт протокол 2025-11-25",
			      "2025-11-25" in unica_ping.HANDSHAKE, unica_ping.HANDSHAKE)

			code, message, verbs, version = unica_ping.ping(60, str(project))
			check("единственный профиль — код 0", code == 0, message)
			check("единственный профиль — версия из serverInfo",
			      version == "0.17.0", version)
			check("12 глаголов проходят", verbs == REQUIRED, sorted(verbs))
			check("в handshake ушёл протокол 2025-11-25",
			      "2025-11-25" in marked(mark, "requests.txt"),
			      marked(mark, "requests.txt")[:200])
			check("cwd — каталог проекта",
			      marked(mark, "pwd.txt") == str(project), marked(mark, "pwd.txt"))
			check("bootstrap запущен через run --plugin-root",
			      marked(mark, "args.txt").splitlines()
			      == ["run", "--plugin-root", str(bundle)],
			      marked(mark, "args.txt"))
			check("handoff: хост-контекст обязателен",
			      marked(mark, "host.txt") == "1", marked(mark, "host.txt"))
			check("handoff: кэш рантаймов под DSH_HOME",
			      marked(mark, "cache.txt") == str(home / "unica" / "runtimes"),
			      marked(mark, "cache.txt"))
			check("handoff: состояние провайдеров под DSH_HOME",
			      marked(mark, "state.txt") == str(home / "unica" / "provider-state"),
			      marked(mark, "state.txt"))

			write_bundle(home, "cli", server(version="0.17.1"))
			code, message, _verbs, _version = unica_ping.ping(60, str(project))
			check("несколько профилей без выбора — код 1",
			      code == 1 and "нескольких профилях" in message, message)
			check("несколько профилей — названы оба",
			      "cli" in message and "web" in message, message)

			code, message, _verbs, version = unica_ping.ping(60, str(project), "cli")
			check("--profile выбирает бандл", code == 0 and version == "0.17.1",
			      f"{code}: {message}")

			os.environ["DSH_PROFILE"] = "web"
			code, message, _verbs, version = unica_ping.ping(60, str(project))
			check("DSH_PROFILE выбирает бандл", code == 0 and version == "0.17.0",
			      f"{code}: {message}")
			os.environ.pop("DSH_PROFILE", None)

			write_bundle(home, "web", server(verbs=VERBS_NO_CANCEL))
			code, message, _verbs, _version = unica_ping.ping(60, str(project), "web")
			check("без unica.task.cancel — код 1", code == 1, message)
			check("без unica.task.cancel — глагол назван",
			      "task.cancel" in message, message)

			write_bundle(home, "web", server(verbs=VERBS_NO_DEPENDENCIES))
			code, message, _verbs, _version = unica_ping.ping(60, str(project), "web")
			check("без unica.dependencies.install — код 1", code == 1, message)
			check("без unica.dependencies.install — глагол назван",
			      "dependencies.install" in message, message)

			write_bundle(home, "web", "#!/bin/sh\nexit 3\n")
			code, message, _verbs, _version = unica_ping.ping(60, str(project), "web")
			check("bootstrap упал без вывода — код 1 с кодом выхода",
			      code == 1 and "exit 3" in message, message)

			write_bundle(home, "web", server())
			done = subprocess.run(
				[sys.executable, str(SCRIPT), "--json", "--timeout=60",
				 f"--project={project}", "--profile=web"],
				capture_output=True, text=True)
			try:
				payload = json.loads(done.stdout)
			except json.JSONDecodeError:
				payload = {}
			check("--json: код 0", done.returncode == 0 and payload.get("code") == 0,
			      done.stdout[:200] or done.stderr[:200])
			check("--json: поля code/message/version/verbs",
			      set(payload) == {"code", "message", "version", "verbs"},
			      sorted(payload))
			check("--json: 12 глаголов", len(payload.get("verbs") or []) == 12,
			      payload.get("verbs"))
			check("--json: handoff ушёл в процесс",
			      marked(mark, "host.txt") == "1"
			      and marked(mark, "cache.txt") == str(home / "unica" / "runtimes")
			      and marked(mark, "state.txt") == str(home / "unica" / "provider-state"),
			      f"{marked(mark, 'host.txt')!r} {marked(mark, 'cache.txt')!r} "
			      f"{marked(mark, 'state.txt')!r}")

			bad = subprocess.run(
				[sys.executable, str(SCRIPT), "--timeout=abc"],
				capture_output=True, text=True)
			check("неверный --timeout — код 2, а не трейсбек",
			      bad.returncode == 2 and "секунды" in bad.stderr, bad.stderr[:200])
		finally:
			for name, value in old_env.items():
				if value is None:
					os.environ.pop(name, None)
				else:
					os.environ[name] = value
		return summary()


if __name__ == "__main__":
	sys.exit(main())
