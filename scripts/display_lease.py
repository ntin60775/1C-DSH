#!/usr/bin/env python3
"""display_lease.py — аренда X-дисплея стенда 1с-db.

Один номер на стенд: номер занимается flock-файлом в
`${DSH_1C_STATE_DIR:-~/.dsh/state/1c}/display-leases/`; Xvfb наследует fd,
поэтому аренда жива, пока жив Xvfb, и освобождается ядром при его смерти.
Владелец — `key` (sha1 корня/инстанса) и `root`; свободен = нет аренды и
нет живого X (сокет + процесс/соединение). Чужой живой дисплей не
сносится: занятый номер пропускается, явно указанный — отказ.

CLI:
  claim   --root R --key K [--explicit N] [--log FILE]
          [--state DIR] [--xunix DIR]
          stdout: строки `display\tN`, `pid\tP`, `reused\t0|1`
  release --key K [--state DIR]
  visible --root R
          stdout: номер видимого дисплея (без двоеточия)
"""
import argparse
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contour_paths
import ib_lock

RANGE_LO = 90
RANGE_HI = 189


def _fail(message: str) -> None:
	print(f"✗ {message}", file=sys.stderr)
	sys.exit(2)


def _state_dir(explicit: str = "") -> Path:
	if explicit:
		return Path(explicit).expanduser()
	return contour_paths.state_root()[0]


def _lease_dir(state: Path) -> Path:
	path = state / "display-leases"
	path.mkdir(parents=True, exist_ok=True)
	try:
		os.chmod(path, 0o700)
	except OSError:
		pass
	return path


def _owner_path(leases: Path, display: int) -> Path:
	return leases / f"{display}.owner"


def _lock_path(leases: Path, display: int) -> Path:
	return leases / f"{display}.lock"


def _read_owner(leases: Path, display: int) -> dict:
	path = _owner_path(leases, display)
	try:
		lines = path.read_text(encoding="utf-8").splitlines()
	except OSError:
		return {}
	owner = {}
	for line in lines:
		if "=" in line:
			key, value = line.split("=", 1)
			owner[key] = value
	return owner


def _write_owner(leases: Path, display: int, key: str, root: str,
                 pid: int) -> None:
	path = _owner_path(leases, display)
	tmp = path.with_name(path.name + ".tmp")
	tmp.write_text(
		f"key={key}\nroot={root}\npid={pid}\nstarted={int(time.time())}\n",
		encoding="utf-8")
	os.chmod(tmp, 0o600)
	os.replace(tmp, path)


def _pid_alive(pid: int) -> bool:
	"""Живость владельца: /proc-проба, зомби мёртв (канон ib_lock)."""
	return ib_lock._stand_owner_alive(pid)


def _x_live(display: int, xunix: Path) -> bool:
	"""Живой X на номере: сокет + процесс/соединение.

	Сокет без процесса — stale (его сносит claim). Живой Xorg узнаётся по
	lock-файлу или `xdpyinfo`, Xvfb — ещё и по pgrep; `pgrep` не видит Xorg,
	поэтому одного его мало.
	"""
	sock = xunix / f"X{display}"
	if not sock.exists():
		return False
	# Lock-файл X — авторитет: pid живого сервера. Машинный pgrep не
	# используется: он ловит чужой Xvfb с тем же номером в другом каталоге
	# сокетов и делает аренду средозависимой.
	lock = Path(os.environ.get("X_LOCK_DIR", "/tmp")) / f".X{display}-lock"
	try:
		pid = int(lock.read_text(encoding="utf-8").split()[0])
	except (OSError, ValueError, IndexError):
		pid = 0
	if _pid_alive(pid):
		return True
	# Нестандартный каталог сокетов — тестовый/изолированный: машинный
	# X с тем же номером к нему не относится.
	if xunix != Path("/tmp/.X11-unix"):
		return False
	if shutil.which("xdpyinfo"):
		try:
			done = subprocess.run(
				["xdpyinfo", "-display", f":{display}"],
				capture_output=True, timeout=2)
			if done.returncode == 0:
				return True
		except (OSError, subprocess.TimeoutExpired):
			pass
	return False


def _start_xvfb(display: int, fd: int, log: str, xunix: Path) -> int:
	log_path = Path(log).expanduser() if log else Path(os.devnull)
	log_path.parent.mkdir(parents=True, exist_ok=True)
	with log_path.open("ab") as stream:
		proc = subprocess.Popen(
			["Xvfb", f":{display}", "-screen", "0", "1920x1080x24"],
			stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
			pass_fds=(fd,), start_new_session=True)
	deadline = time.monotonic() + 10
	while time.monotonic() < deadline:
		if proc.poll() is not None:
			_fail(f"Xvfb :{display} завершился (код {proc.returncode}); "
			      f"лог: {log_path}")
		if (xunix / f"X{display}").exists():
			return proc.pid
		time.sleep(0.1)
	proc.kill()
	_fail(f"Xvfb :{display} не поднял сокет за 10 с; лог: {log_path}")
	return 0


def _claim(root: str, key: str, explicit: str, state: Path, xunix: Path,
           log: str) -> dict:
	leases = _lease_dir(state)
	if explicit:
		if not re.fullmatch(r"[0-9]+", explicit):
			_fail(f"display «{explicit}» — нужен номер без двоеточия, например 98")
		number = int(explicit)
		if not RANGE_LO <= number <= RANGE_HI:
			_fail(f"display :{number} вне аренды {RANGE_LO}–{RANGE_HI} — "
			      f"видимый экран запускается только через --visible")
		candidates = [number]
	else:
		candidates = list(range(RANGE_LO, RANGE_HI + 1))
	for number in candidates:
		fd = os.open(_lock_path(leases, number),
		             os.O_RDWR | os.O_CREAT, 0o600)
		try:
			fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except BlockingIOError:
			owner = _read_owner(leases, number)
			os.close(fd)
			if owner.get("key") == key and _pid_alive(int(owner.get("pid", 0))):
				return {"display": number, "pid": int(owner["pid"]),
				        "reused": 1}
			if explicit:
				_fail(f"дисплей :{number} занят другой арендой "
				      f"(ключ {owner.get('key') or 'не назван'})")
			continue
		owner = _read_owner(leases, number)
		if _x_live(number, xunix):
			os.close(fd)
			if owner.get("key") == key and _pid_alive(int(owner.get("pid", 0))):
				return {"display": number, "pid": int(owner["pid"]),
				        "reused": 1}
			if explicit:
				_fail(f"дисплей :{number} занят живым X — не сношу чужой "
				      f"экран; освободи его или задай другой номер")
			continue
		sock = xunix / f"X{number}"
		if sock.exists():
			try:
				sock.unlink()
			except OSError as error:
				os.close(fd)
				_fail(f"stale-сокет {sock} не удалён ({error})")
		pid = _start_xvfb(number, fd, log, xunix)
		_write_owner(leases, number, key, root, pid)
		os.close(fd)
		return {"display": number, "pid": pid, "reused": 0}
	_fail(f"аренда дисплеев {RANGE_LO}–{RANGE_HI} исчерпана — "
	      f"освободи стенды или задай display явно")
	return {}


def _holds_lock(pid: int, lock_path: Path) -> bool:
	"""Держит ли процесс этот lock-файл (fd в /proc)."""
	target = str(lock_path)
	try:
		for entry in Path(f"/proc/{pid}/fd").iterdir():
			try:
				if os.readlink(entry) == target:
					return True
			except OSError:
				continue
	except OSError:
		return False
	return False


def _release(key: str, state: Path) -> list:
	leases = _lease_dir(state)
	released = []
	for path in sorted(leases.glob("*.owner")):
		try:
			number = int(path.stem)
		except ValueError:
			continue
		owner = _read_owner(leases, number)
		if owner.get("key") != key:
			continue
		try:
			pid = int(owner.get("pid", 0))
		except (TypeError, ValueError):
			pid = 0
		if pid and _pid_alive(pid) and not _holds_lock(pid, _lock_path(leases, number)):
			print(f"⚠ аренда :{number}: pid {pid} не держит flock — не гашу",
			      file=sys.stderr)
			path.unlink(missing_ok=True)
			continue
		if _pid_alive(pid):
			try:
				os.kill(pid, signal.SIGTERM)
			except OSError:
				pass
			deadline = time.monotonic() + 5
			while time.monotonic() < deadline and _pid_alive(pid):
				time.sleep(0.1)
			if _pid_alive(pid):
				try:
					os.kill(pid, signal.SIGKILL)
				except OSError:
					pass
		path.unlink(missing_ok=True)
		released.append(int(path.stem))
		print(f"display\t{path.stem}")
	return released


def _visible(root: str) -> int:
	found = contour_paths.find_input(Path(root), "contour.local.json")
	if not found:
		_fail(f"нет contour.local.json в раскладке {Path(root)} — --visible "
		      f"требует 1c.display.visible в машино-локальном оверлее")
	path = Path(found[0])
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except OSError:
		_fail(f"нет {path} — --visible требует 1c.display.visible "
		      f"в машино-локальном оверлее")
	except (ValueError, UnicodeDecodeError) as error:
		_fail(f"{path}: {error}")
	section = data.get("1c") if isinstance(data, dict) else {}
	display = section.get("display") if isinstance(section, dict) else {}
	value = display.get("visible") if isinstance(display, dict) else None
	if not isinstance(value, str) or not re.fullmatch(r":[0-9]+", value):
		_fail(f"{path}: 1c.display.visible не задан или не вида «:N» "
		      f"(сейчас {value!r})")
	return int(value[1:])


def main(argv: list) -> int:
	parser = argparse.ArgumentParser(add_help=True)
	parser.add_argument("command", choices=("claim", "release", "visible"))
	parser.add_argument("--root", default="")
	parser.add_argument("--key", default="")
	parser.add_argument("--explicit", default="")
	parser.add_argument("--log", default="")
	parser.add_argument("--state", default="")
	parser.add_argument("--xunix", default=os.environ.get(
		"XUNIX_DIR", "/tmp/.X11-unix"))
	args = parser.parse_args(argv)
	state = _state_dir(args.state)
	if args.command == "visible":
		if not args.root:
			_fail("visible: нужен --root")
		print(_visible(args.root))
		return 0
	if not args.key:
		_fail(f"{args.command}: нужен --key")
	if args.command == "release":
		_release(args.key, state)
		return 0
	if not args.root:
		_fail("claim: нужен --root")
	result = _claim(args.root, args.key, args.explicit, state,
	                Path(args.xunix), args.log)
	for field in ("display", "pid", "reused"):
		print(f"{field}\t{result[field]}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
