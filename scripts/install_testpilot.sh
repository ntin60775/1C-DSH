#!/usr/bin/env bash
# install_testpilot.sh — воспроизводимая установка окружения e2e-контура:
# venv с 1c-testpilot (+pytest/allure для прогонов) и симлинк команды в PATH.
#
# Idempotent: повторный запуск обновляет пакет до пина. MCP-запись пресета DSH
# зовёт ~/.local/bin/1c-testpilot (подмена — DSH_1C_TESTPILOT), как unica:
# PATH хоста может не содержать ~/.local/bin. После установки перезапусти сессию DSH.
set -euo pipefail

# PyPI пуст (404) — только git-теги апстрима; v-префикс обязателен (голый тег есть лишь у 1.8.1)
PIN="${TESTPILOT_PIN:-1c-testpilot[allure] @ git+https://github.com/ROCTUP/1c-testpilot.git@v1.11.0}"
# wheel из релиза — ставится голым pip по https, без git; fallback — git+https
ONEDB_PIN="${ONEC_DB_PIN:-https://github.com/ntin60775/1c-onec-db/releases/download/v0.1.7/1c_onec_db-0.1.7-py3-none-any.whl}"
VENV="$HOME/.local/venvs/1c-testpilot"
BIN="$HOME/.local/bin"

if [ ! -x "$VENV/bin/python" ]; then
	echo "→ создаю venv: $VENV"
	python3 -m venv "$VENV"
fi

echo "→ ставлю $PIN"
"$VENV/bin/python" -m pip install -q --upgrade pip
"$VENV/bin/python" -m pip install -q "$PIN"
echo "→ ставлю $ONEDB_PIN"
"$VENV/bin/python" -m pip install -q "$ONEDB_PIN"

"$VENV/bin/python" - <<'PY'
import subprocess
import sys

import pytest, testpilot
from onec_db.plugin import solo_base

# Маркер регистрирует плагин (pytest11 entry-point) на старте сеанса:
# проверяем, что wheel несёт фикстуру и маркер, а не только пакет.
markers = subprocess.run([sys.executable, "-m", "pytest", "--markers"],
                         capture_output=True, text=True).stdout
assert callable(solo_base), "фикстура solo_base не импортируется из onec_db.plugin"
assert "e2e_solo" in markers, "маркер e2e_solo не зарегистрирован плагином onec_db"
print("✓ testpilot ok, pytest", pytest.__version__,
      "| onec_db ok: solo_base, e2e_solo")
PY

mkdir -p "$BIN"
ln -sfn "$VENV/bin/1c-testpilot" "$BIN/1c-testpilot"
echo "✓ готово: $BIN/1c-testpilot → $VENV"
echo "  e2e-прогоны: scripts/run_e2e.sh [профиль] [TESTS…]"
