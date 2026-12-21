#!/usr/bin/env bash
# run_e2e.sh — автономный e2e-прогон 1С: pytest + Python API 1c-testpilot.
#
# Использование: run_e2e.sh [--instance ИМЯ] [--instance2 ИМЯ] [профиль] [TESTS...]
#   --instance — инстанс мультистенда из .dsh/1c/db-instances.yaml
#                (мультистенд #37); без флага берётся из env E2E_INSTANCE
#                или поля instance профиля; нет нигде — main;
#   --instance2 — второй инстанс/канал для обмена (T5): свип идёт в оба
#                канала, workflow сканирует оба ЖР; env E2E_INSTANCE2;
#   профиль    — имя из .dsh/1c/testpilot/profiles.yaml (по умолчанию main);
#   TESTS      — выборка: пути и/или глобы через пробел, по умолчанию
#                tests/e2e (`tests/unit tests/e2e/test_gui.py`,
#                `"tests/e2e/*.py"`); глоб разворачивает обвязка.
#
# Сеансы. Маркер e2e_solo вешает плагин onec_db на модуль с фикстурой
# solo_base: GUI-соло и сессионные наборы в одном pytest-сеансе ломают
# сессионную фикстуру. Обвязка делит выборку по файлам — сессионные одним
# сеансом, соло-файлы другим; junit всех сеансов сводятся в одну строку
# E2E_SUMMARY_JSON, пост-свип идёт один раз по итогу.
#
# Инстанс адресует постпроверку и ЖР-сверку в его канал: свип получает
# --url с ?channel=<канал> (фактический url из contour.local.json — drift
# Т6). Fail-loud: файла/инстанса нет, битый yaml — exit 2, фолбэка на
# main нет (запрос ушёл бы в чужую базу). Тест-клиент поднимает testpilot
# по профилю, его слой инстанс не меняет.
#
# Тест-клиент testpilot поднимает сам (профиль с base; desktop: isolated —
# приватный Xvfb на Linux) и сам гасит после прогона. Модель в прогоне не
# участвует: тот же результат в CI и в терминале. Автор тестов — workflow
# 1c-e2e-author или скилл 1c-test-contour.
#
# В конце печатает строку E2E_SUMMARY_JSON {...} — её парсит workflow
# 1c-e2e-run; человек может игнорировать.
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
# Чужой корень = громкий отказ: git rev-parse из чужого репо успешен молча,
# а профили/база/гейты от него — не те (регрессия publish_ib 2026-10-05)
if [ ! -f "$ROOT/v8project.yaml" ] && [ ! -d "$ROOT/.dsh/1c" ]; then
	echo "✗ корень $ROOT не похож на проект контура (нет v8project.yaml и .dsh/1c/) — запусти из корня проекта" >&2
	exit 2
fi
SELF_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTANCE_FLAG=""
INSTANCE2_FLAG=""
ARGS=()
while [ $# -gt 0 ]; do
	case "$1" in
		--instance) INSTANCE_FLAG="${2:-}"; shift 2 ;;
		--instance=*) INSTANCE_FLAG="${1#--instance=}"; shift ;;
		--instance2) INSTANCE2_FLAG="${2:-}"; shift 2 ;;
		--instance2=*) INSTANCE2_FLAG="${1#--instance2=}"; shift ;;
		*) ARGS+=("$1"); shift ;;
	esac
done
PROFILE="${ARGS[0]:-${E2E_PROFILE:-main}}"
TESTS=("${ARGS[@]:1}")
[ ${#TESTS[@]} -gt 0 ] || TESTS=(tests/e2e)

# Поле instance профиля нужно правилу адреса (оно идёт раньше резолвера
# интерпретатора): читаем его здесь и повторяем полный разбор пароля ниже.
PROFILES="$ROOT/.dsh/1c/testpilot/profiles.yaml"
if [ -f "$PROFILES" ]; then
	eval "$(python3 - "$PROFILES" "$PROFILE" <<'PY'
import pathlib, re, sys
profiles_path, profile = sys.argv[1], sys.argv[2]
lines = pathlib.Path(profiles_path).read_text(encoding="utf-8").splitlines()
head = re.compile(rf"^\s{{2,6}}{re.escape(profile)}:\s*$")
for i, line in enumerate(lines):
    if head.match(line):
        indent = len(line) - len(line.lstrip())
        block = [line]
        for ln in lines[i + 1:]:
            if not ln.strip() or len(ln) - len(ln.lstrip()) > indent:
                block.append(ln)
            else:
                break
        inst = re.search(r"(?m)^\s+instance:\s*['\"]?([\w-]+)", "\n".join(block))
        if inst:
            print(f"E2E_PROFILE_INSTANCE={inst.group(1)}")
        break
PY
)"
fi

# ── инстанс мультистенда (#37): флаг > env > поле instance профиля.
# Fail-loud: файла/инстанса нет, битый yaml — exit 2 (тихий фолбэк на main
# запрещён: свип вычистил бы чужую базу). Адрес 1c-db идёт одним правилом
# дерева (contour_paths.resolve_db): свой действительный факт, годный
# db-share либо желаемый адрес основного дерева; ворктри без своего стенда
# и без db-share отказывает до pytest и свипа.
INSTANCE="${INSTANCE_FLAG:-${E2E_INSTANCE:-${E2E_PROFILE_INSTANCE:-}}}"
INSTANCE2="${INSTANCE2_FLAG:-${E2E_INSTANCE2:-}}"
eval "$(SELF="$SELF_DIR" ROOT="$ROOT" INSTANCE="$INSTANCE" INSTANCE2="$INSTANCE2" python3 - <<'PY'
import json, os, shlex, sys, pathlib
sys.path.insert(0, os.environ["SELF"])
import contour_paths as cp
root, first, second = (pathlib.Path(os.environ["ROOT"]), os.environ["INSTANCE"],
                       os.environ["INSTANCE2"])

def resolve(name):
    if not name:
        return None, "1c-db", None
    hit = cp.find_input(root, "db-instances.yaml")
    if hit is None:
        return None, None, "нет db-instances.yaml в раскладке проекта — ленивый инит: " \
            "создай .dsh/1c/db-instances.yaml по образцу $DSH_1C_ROOT/templates/db-instances.example.yaml" \
            " (скилл 1c-db-data)"
    try:
        rec = {i["name"]: i for i in cp.parse_instances_at(hit[0])}.get(name)
    except ValueError as e:
        return None, None, f"db-instances.yaml: {e}"
    if rec is None:
        return None, None, f"инстанса {name} нет в db-instances.yaml — фолбэка на main нет"
    return rec["channel"] or rec["name"], f"1c-db-{name}", None

def address_refusal(decision):
    root_real = str(root.resolve())
    reason = decision.get("reason") or "адрес не разрешён"
    return (f"адрес 1c-db не разрешён для {root_real}: {reason}\n"
            f'  подними стенд своего дерева: bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" {shlex.quote(root_real)}')

decision = cp.resolve_db(root)
if decision.get("kind") == "skip":
    print("E2E_ADDRESS_FAIL=" + shlex.quote(address_refusal(decision)))
    sys.exit(0)

channels = []
for idx, name in enumerate((first, second), 1):
    channel, server, error = resolve(name)
    if error is not None:
        print(("E2E_INSTANCE_FAIL" if idx == 1 else "E2E_INSTANCE2_FAIL") + "=" + shlex.quote(error))
        sys.exit(0)
    if name:
        use_channel = channel
        url = cp.channel_url(decision["url"], channel)
    else:
        use_channel = cp.db_effective_channel(decision)
        url = cp.db_effective_url(decision)
    print(f"E2E_CHANNEL{'' if idx == 1 else '2'}=" + shlex.quote(use_channel))
    print(f"E2E_DB_URL{'' if idx == 1 else '2'}=" + shlex.quote(url))
    channels.append({"server": server, "url": url})
print("E2E_CHANNELS_JSON=" + shlex.quote(json.dumps(channels, ensure_ascii=False)))
PY
)"
if [ -n "${E2E_ADDRESS_FAIL:-}" ]; then
	echo "✗ $E2E_ADDRESS_FAIL" >&2
	exit 2
fi
if [ -n "${E2E_INSTANCE_FAIL:-}" ]; then
	echo "✗ инстанс $INSTANCE: $E2E_INSTANCE_FAIL" >&2
	exit 2
fi
if [ -n "${E2E_INSTANCE2_FAIL:-}" ]; then
	echo "✗ инстанс $INSTANCE2: $E2E_INSTANCE2_FAIL" >&2
	exit 2
fi
[ -z "$INSTANCE" ] || echo "→ инстанс $INSTANCE: канал $E2E_CHANNEL, свип уйдёт в $E2E_DB_URL" >&2
[ -z "$INSTANCE2" ] || echo "→ инстанс $INSTANCE2: канал $E2E_CHANNEL2, свип уйдёт в $E2E_DB_URL2" >&2
[ -z "${E2E_CHANNELS_JSON:-}" ] || echo "E2E_CHANNELS_JSON $E2E_CHANNELS_JSON"

# ── окружение testpilot: один резолвер интерпретатора (спека
# worktree-test-python, Г1/Г3). Путь и источник печатаются до прогона и
# уходят в сводку полями python/python_source. Явно заданный негодный путь
# и битый contour.json — exit 2 без подмены; пакеты прогон не ставит.
RESOLVED="$(python3 - "$SELF_DIR" "$ROOT" <<'PY'
import shlex, sys
sys.path.insert(0, sys.argv[1])
import contour_paths
item = contour_paths.resolve_testpilot_python(sys.argv[2])
print("E2E_PYTHON=" + shlex.quote(item["python"] or ""))
print("E2E_PYTHON_SOURCE=" + shlex.quote(item["source"] or ""))
print("E2E_PYTHON_REASON=" + shlex.quote(item["reason"] or ""))
print("E2E_PYTHON_OK=" + ("1" if item["ok"] else "0"))
print("E2E_MODULES=" + shlex.quote(" ".join(contour_paths.TESTPILOT_MODULES)))
PY
)" || { echo "✗ не удалось определить интерпретатор testpilot (contour_paths.py)" >&2; exit 2; }
eval "$RESOLVED"
if [ "${E2E_PYTHON_OK:-0}" != "1" ]; then
	echo "✗ интерпретатор testpilot: ${E2E_PYTHON:-?} (${E2E_PYTHON_SOURCE:-?}) — ${E2E_PYTHON_REASON:-отказ}" >&2
	exit 2
fi
PY="$E2E_PYTHON"
echo "→ интерпретатор testpilot: $PY ($E2E_PYTHON_SOURCE)" >&2

E2E_MODULE_LIST=()
if [ -n "${E2E_MODULES:-}" ]; then
	read -r -a E2E_MODULE_LIST <<< "$E2E_MODULES"
fi
for MODULE in "${E2E_MODULE_LIST[@]}"; do
	IMPORT_ERR="$("$PY" -c "import $MODULE" 2>&1)" || {
		echo "✗ интерпретатор testpilot: $PY — нет модуля $MODULE" >&2
		if [ -n "$IMPORT_ERR" ]; then
			echo "  причина: $IMPORT_ERR" >&2
		fi
		echo "  поставь окружение: scripts/install_testpilot.sh" >&2
		exit 2
	}
done

PROFILES="$ROOT/.dsh/1c/testpilot/profiles.yaml"
[ -f "$PROFILES" ] || { echo "✗ нет $PROFILES — прогони bootstrap контура" >&2; exit 2; }

# ── T2: профиль с файловой базой без desktop: isolated до pytest не идёт.
# Иначе testpilot поднимает клиент на видимом экране владельца; отказ —
# до подъёма клиента, с путём к profiles.yaml.
PROFILE_CHECK="$(python3 - "$SELF_DIR" "$PROFILES" "$PROFILE" <<'PY'
import pathlib, sys
sys.path.insert(0, sys.argv[1])
import contour_paths
profiles, name = pathlib.Path(sys.argv[2]), sys.argv[3]
try:
    item = contour_paths.profile_at(profiles, name)
except (OSError, UnicodeDecodeError) as error:
    print(f"профиль {name}: не читается {profiles}: {error}")
    raise SystemExit(2)
if item is None:
    print(f"профиль {name}: нет в {profiles}")
    raise SystemExit(2)
if (item["base"] and not item["server"] and "\\" not in item["base"]
        and item["desktop"] != "isolated"):
    print(f"профиль {name}: desktop={item['desktop'] or 'нет ключа'} — "
          f"добавь `desktop: isolated` в {profiles}")
    raise SystemExit(2)
PY
)" || { echo "✗ $PROFILE_CHECK" >&2; exit 2; }

# ── выборка: пути и/или глобы. Глоб разворачивает обвязка, а не шелл:
# из workflow маска приходит одной строкой. Каталог уходит в pytest как
# есть — правила сбора pytest не дублируются.
SELECTION=()
for pat in "${TESTS[@]}"; do
	case "$pat" in
	*"*"* | *"?"* | *"["*)
		hits="$(cd "$ROOT" && compgen -G "$pat" || true)"
		if [ -z "$hits" ]; then
			echo "✗ выборка пуста: $pat — ни одного файла" >&2
			exit 2
		fi
		while IFS= read -r hit; do
			if [ -n "$hit" ]; then SELECTION+=("$hit"); fi
		done <<< "$hits"
		;;
	*) SELECTION+=("$pat") ;;
	esac
done

for p in "${SELECTION[@]}"; do
	probe="$p"
	case "$p" in /*) ;; *) probe="$ROOT/$p" ;; esac
	if [ ! -d "$probe" ] && [ ! -f "$probe" ]; then
		echo "✗ нет e2e-тестов: $p" >&2
		echo "  напиши их workflow 1c-e2e-author или по скиллу 1c-test-contour" >&2
		exit 2
	fi
done

# ── пароль: канон контура — поле password в профиле (файл вне git), его
# читает testpilot сам. Легаси: password_env профиля (имя env-переменной) —
# пусто в окружении → добрать из local-оверлея. Значения не печатаются —
# сюда только экспорт. Поддерживаются обе раскладки profiles.yaml (с
# корневым profiles: и плоская) и оба места пароля в v8project.local.yaml
# (плоский password: и вложенный infobases.origin.password).
eval "$("$PY" - "$PROFILES" "$PROFILE" "$ROOT" <<'PY'
import os, re, sys, pathlib
profiles_path, profile, root = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
lines = pathlib.Path(profiles_path).read_text(encoding="utf-8").splitlines()
# блок профиля: заголовок на отступе 2-6, потомки глубже
head = re.compile(rf"^\s{{2,6}}{re.escape(profile)}:\s*$")
block, start = [], None
for i, line in enumerate(lines):
    if head.match(line):
        indent = len(line) - len(line.lstrip())
        block = [line]
        for j in range(i + 1, len(lines)):
            ln = lines[j]
            if not ln.strip():
                block.append(ln); continue
            if len(ln) - len(ln.lstrip()) > indent:
                block.append(ln)
            else:
                break
        break
text = "\n".join(block)
inst = re.search(r"(?m)^\s+instance:\s*['\"]?([\w-]+)", text)
if inst:
    print(f"E2E_PROFILE_INSTANCE='{inst.group(1)}'")
if re.search(r"(?m)^\s+password:\s*\S", text):
    pass  # литеральный пароль в профиле: testpilot читает его сам
else:
    env_name = re.search(r"password_env:\s*['\"]?([\w]+)", text)
    if env_name and not os.environ.get(env_name.group(1)):
        pwd = ""
        local = root / "v8project.local.yaml"
        if local.is_file():
            ltext = local.read_text(encoding="utf-8")
            m = re.search(r"(?m)^password:\s*['\"]?(.+?)\s*['\"]?\s*$", ltext)
            if not m:  # вложенный infobases.origin.password
                m = re.search(r"(?ms)^infobases:.*?password:\s*['\"]?(.+?)\s*['\"]?\s*$", ltext)
            pwd = m.group(1) if m else ""
        if pwd:
            safe = pwd.replace("'", "'\\''")
            print(f"export {env_name.group(1)}='{safe}'")
        else:
            print(f"echo 'WARN: пароль для профиля {profile} не найден "
                  f"(password в профиле нет, env {env_name.group(1)} пуста, "
                  f"v8project.local.yaml без password)' >&2")
PY
)"

export TC1C_PROFILES_FILE="$PROFILES"

# Прогоны идут на анонимизированном канале 1c-db — анонимизация не
# отключается ни скриптом, ни окружением: это граница, а не параметр
# стенда. Оракулы — токен-базированные: сырые справочные значения в
# ассертах не сравниваются (сверка литералом на сервере или токен в
# params — скилл 1c-test-contour, раздел оракулов).
# Тест-клиент наследует окружение: без этого под Xvfb ловим чёрные окна
# (Wayland/GTK, аппаратный GL) — тот же фикс, что у клиента 1c-db.
export GDK_BACKEND=x11
export LIBGL_ALWAYS_SOFTWARE=1
unset WAYLAND_DISPLAY 2>/dev/null || true
mkdir -p "$ROOT/test-results"
cd "$ROOT"

# ── деление выборки на сеансы по маркеру e2e_solo (юнит #56 Т2/Т8).
# Сбор, не запуск: пробник пишет файлы и соло-файлы из уже отобранных
# pytest items — раскладка та же, что увидит прогон, включая addopts
# проекта. Сбор упал — не гадаем: прогон идёт одним сеансом, причина и
# вывод сбора остаются в stderr и test-results/e2e-collect.log.
PROBE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/dsh-e2e-probe.XXXXXX")"
trap 'rm -rf "$PROBE_DIR"' EXIT
cat > "$PROBE_DIR/dsh_e2e_probe.py" <<'PY'
"""Пробник раскладки выборки run_e2e: файлы сеанса и соло-файлы."""
import json
import os


def pytest_collection_finish(session):
    target = os.environ.get("E2E_COLLECT_OUT")
    if not target:
        return
    root = os.getcwd()
    files, solo = set(), set()
    for item in session.items:
        rel = os.path.relpath(str(item.path), root)
        files.add(rel)
        if item.get_closest_marker("e2e_solo"):
            solo.add(rel)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump({"files": sorted(files), "solo": sorted(solo)}, fh)
PY
PROBE_JSON="$PROBE_DIR/selection.json"
COLLECT_LOG="$ROOT/test-results/e2e-collect.log"
set +e
E2E_COLLECT_OUT="$PROBE_JSON" \
	PYTHONPATH="$PROBE_DIR${PYTHONPATH:+:$PYTHONPATH}" \
	"$PY" -m pytest "${SELECTION[@]}" --collect-only -q \
	--tc-profile "$PROFILE" --tc-artifacts test-results \
	-p dsh_e2e_probe >"$COLLECT_LOG" 2>&1
COLLECT_RC=$?
set -e

SPLIT=no
COLLECTED_FILES=()
MARKED_SOLO=()
SESSION_SEL=()
SOLO_SEL=()
if [ "$COLLECT_RC" != "0" ] && [ "$COLLECT_RC" != "5" ]; then
	echo "WARN: сбор выборки (pytest --collect-only) упал, rc $COLLECT_RC —" \
		"см. test-results/e2e-collect.log; прогон одним сеансом" >&2
elif [ ! -f "$PROBE_JSON" ]; then
	echo "WARN: пробник раскладки не отдал файл, rc $COLLECT_RC —" \
		"прогон одним сеансом" >&2
else
	eval "$(python3 - "$PROBE_JSON" <<'PY'
import json, shlex, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
for name, key in (("COLLECTED_FILES", "files"), ("MARKED_SOLO", "solo")):
    print(name + "=(" + " ".join(shlex.quote(p) for p in data.get(key, [])) + ")")
PY
)"
	if [ "${#MARKED_SOLO[@]}" -gt 0 ] && [ "${#COLLECTED_FILES[@]}" -gt 0 ]; then
		for f in "${COLLECTED_FILES[@]}"; do
			solo=no
			for s in "${MARKED_SOLO[@]}"; do
				if [ "$s" = "$f" ]; then
					solo=yes
					break
				fi
			done
			if [ "$solo" = "yes" ]; then
				SOLO_SEL+=("$f")
			else
				SESSION_SEL+=("$f")
			fi
		done
		if [ "${#SESSION_SEL[@]}" -gt 0 ]; then
			SPLIT=yes
		fi
	fi
fi

RC=0
JUNIT_FILES=()
rm -f "$ROOT"/test-results/e2e-junit*.xml

run_pytest() {  # $1 — метка сеанса, дальше — пути выборки
	local tag="$1"; shift
	local junit="$ROOT/test-results/e2e-junit.xml"
	local title="общий"
	case "$tag" in
		session)
			junit="$ROOT/test-results/e2e-junit-session.xml"
			title="сессионный"
			;;
		solo)
			junit="$ROOT/test-results/e2e-junit-solo.xml"
			title="соло"
			;;
	esac
	echo "→ сеанс $title: $*" >&2
	local rc
	set +e
	"$PY" -m pytest "$@" \
		--tc-profile "$PROFILE" \
		--tc-artifacts test-results \
		--junitxml="$junit" \
		-v
	rc=$?
	set -e
	JUNIT_FILES+=("$junit")
	if [ "$rc" != "0" ] && [ "$RC" = "0" ]; then
		RC="$rc"
	fi
}

if [ "$SPLIT" = "yes" ]; then
	echo "→ выборка: ${#SESSION_SEL[@]} сессионных файлов и ${#SOLO_SEL[@]} соло (e2e_solo) — два сеанса" >&2
	run_pytest session "${SESSION_SEL[@]}"
	run_pytest solo "${SOLO_SEL[@]}"
elif [ "${#SOLO_SEL[@]}" -gt 0 ]; then
	echo "→ выборка: только соло-файлы (e2e_solo) — один сеанс" >&2
	run_pytest solo "${SOLO_SEL[@]}"
else
	run_pytest single "${SELECTION[@]}"
fi

E2E_PYTHON="$PY" E2E_PYTHON_SOURCE="$E2E_PYTHON_SOURCE" \
"$PY" - "${JUNIT_FILES[@]}" "$RC" <<'PY'
import json, os, pathlib, sys
import xml.etree.ElementTree as ET
paths, rc = sys.argv[1:-1], sys.argv[-1]
summary = {"collected": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0,
           "exit_code": int(rc), "junit": False, "sessions": len(paths),
           "python": os.environ.get("E2E_PYTHON", ""),
           "python_source": os.environ.get("E2E_PYTHON_SOURCE", "")}
parsed = 0
for raw in paths:
    junit = pathlib.Path(raw)
    if not junit.is_file():
        continue
    try:
        root = ET.fromstring(junit.read_text(encoding="utf-8"))
    except (ET.ParseError, OSError):
        continue
    suites = [root] if root.tag == "testsuite" else root.findall(".//testsuite")
    if not suites:
        continue
    parsed += 1
    for suite in suites:
        def num(attr, suite=suite):
            try: return int(float(suite.get(attr, "0")))
            except ValueError: return 0
        tests, failures = num("tests"), num("failures")
        errors, skipped = num("errors"), num("skipped")
        summary["collected"] += tests
        summary["failed"] += failures
        summary["errors"] += errors
        summary["skipped"] += skipped
        summary["passed"] += tests - failures - errors - skipped
summary["passed"] = max(summary["passed"], 0)
summary["junit"] = parsed == len(paths) and parsed > 0
print("E2E_SUMMARY_JSON " + json.dumps(summary, ensure_ascii=False))
PY

# ── постпроверка остатков Е2Е-данных: зачистка машиной, не памятью агента ──
# Изоляция без транзакционного отката (см. scripts/e2e_sweep.py): тестовые
# данные носят маркер, sweep находит остатки, удаляет и красит прогон,
# если вычистить не удалось. Прокси недоступен — WARN, прогон не портим;
# отказ адреса (exit 4) — красный прогон, а не WARN.
# С инстансом свип идёт в канал инстанса; с --instance2 — в оба канала.
SWEEP="$SELF_DIR/e2e_sweep.py"
if [ -f "$SWEEP" ]; then
	run_sweep() {
		local url="$1" json="$2" err="$3"
		local args=()
		[ -n "$url" ] && args=(--url "$url")
		set +e
		python3 "$SWEEP" "$ROOT" --apply --json "${args[@]}" \
			> "$json" 2> "$err"
		local src=$?
		set -e
		if [ "$src" = "4" ]; then
			echo "✗ адрес 1c-db для постпроверки не разрешён — см. $err:" >&2
			[ -f "$err" ] && sed 's/^/   /' "$err" >&2 || true
			return 3
		elif [ "$src" = "2" ]; then
			local kind
			kind="$(python3 -c "import json,sys
try: print(json.load(open(sys.argv[1])).get('error', 'proxy'))
except Exception: print('proxy')" "$json" 2>/dev/null)"
			if [ "$kind" = "client-unavailable" ]; then
				echo "WARN: постпроверка остатков Е2Е-данных недоступна — клиент 1С не подключен к прокси 1c-db" >&2
			else
				echo "WARN: постпроверка остатков Е2Е-данных недоступна — прокси 1c-db не отвечает" >&2
			fi
		elif [ "$src" != "0" ]; then
			echo "✗ остатки Е2Е-данных после зачистки — см. $json:" >&2
			python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print('   было', d['found_before'], '| удалено', d['deleted'], '| осталось', d['found_after'])" "$json" 2>/dev/null >&2 \
				|| { echo "   файл пуст или некорректен — stderr свипа:" >&2; sed 's/^/   /' "$err" >&2; }
			return 3
		fi
		return 0
	}
	run_sweep "$E2E_DB_URL" "$ROOT/test-results/e2e-sweep.json" "$ROOT/test-results/e2e-sweep.err" || { [ "$RC" = "0" ] && RC=3; }
	if [ -n "${INSTANCE2:-}" ]; then
		run_sweep "$E2E_DB_URL2" "$ROOT/test-results/e2e-sweep2.json" "$ROOT/test-results/e2e-sweep2.err" || { [ "$RC" = "0" ] && RC=3; }
	fi
fi

exit "$RC"
