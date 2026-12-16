#!/usr/bin/env python3
"""_lib.py — общие механизмы тестов скриптов контура: счётчик проверок,
уборка стендов стартера."""
import os
import subprocess
import sys

failures = []


def check(name: str, ok: bool, detail: str = ""):
	print(("  OK  " if ok else " FAIL ") + name)
	if not ok:
		failures.append(f"{name}: {detail}")


def script_env(**extra) -> dict:
	"""Окружение вызова скриптов контура — герметичное к окружению оператора.

	`E2E_INSTANCE`/`E2E_PROFILE` увели бы прогон фейкового проекта на его
	инстанс (fail-loud exit 2 до прогона), `PYTEST_ADDOPTS` — в чужой
	pytest. Явные `extra` ложатся поверх — тест, которому переменная нужна,
	задаёт её сам.
	"""
	env = {k: v for k, v in os.environ.items()
	       if not k.startswith("E2E_") and k != "PYTEST_ADDOPTS"}
	env.update(extra)
	return env


def stop_stands(starter, stands, env=None, timeout=120):
	"""Погасить стенды штатным --stop: `stands` — (корень, доп. аргументы).

	Уборка идёт в обратном порядке подъёма. `env` — окружение старта или
	функция(root) → окружение. Сбой одного стенда печатается в stderr и не
	маскирует исходное исключение прогона.
	"""
	for root, extra in reversed(stands):
		stand_env = env(root) if callable(env) else env
		try:
			done = subprocess.run(
				["bash", str(starter), str(root), "--stop", *extra],
				capture_output=True, text=True, env=stand_env,
				timeout=timeout)
		except Exception as error:
			print(f"⚠ уборка стенда {root} не удалась: {error}", file=sys.stderr)
			continue
		if done.returncode != 0:
			print(f"⚠ уборка стенда {root} — rc {done.returncode}: "
			      f"{done.stderr[-200:]!r}", file=sys.stderr)


def summary() -> int:
	print()
	if failures:
		print(f"провалено проверок: {len(failures)}")
		for f in failures:
			print(f"  - {f}")
		return 1
	print("все проверки прошли")
	return 0