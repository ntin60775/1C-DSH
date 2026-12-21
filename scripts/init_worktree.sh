#!/usr/bin/env bash
# init_worktree.sh — инициализация воркспейса Unica и базы в git-ворктри
# (порт 1c-omp skills/1c-project-bootstrap/scripts/init-worktree.sh под
# контур dsh-1c-contour). Запускать из основного дерева или из ворктри.
#
# Использование:
#   init_worktree.sh /path/to/worktree
#   init_worktree.sh /path/to/worktree --empty-ib     # файловая база: не копировать, создать пустую
#   init_worktree.sh /path/to/worktree --share-base <корень>
#                                                     # .dsh/1c/db-share: общая база владельца (realpath)
#   --test-contour принимается и игнорируется: маркер ставится автоматически
#   по типу базы (флаг упразднён).
#
# Что делает:
#   1. Копирует v8project.local.yaml (креды ИБ, путь к платформе), нормализуя
#      абсолютный File= под основным деревом в относительный (база ворктри —
#      своя копия); путь вне основного дерева — отказ
#   1б. Копирует машино-локальные входы (профили testpilot, инстансы) с той же
#      нормализацией base профилей; contour.local.json не копируется — факт
#      url у каждого дерева свой; профили и инстансы, чья файловая база не
#      перенесена в ворктри, из копии убираются (шаг 3б)
#   1в. Дополняет .agents/skills, .agents/packs и tools/ только отсутствующими
#      файлами (существующие не перезаписываются; в git эти входы не живут)
#   2. Дополняет build/tools/ (артефакты инструментов v8-runner) так же, без
#      перезаписи и без вложенной копии при повторном запуске
#   3. Разбирается с базой (см. «База» ниже)
#   4. Копирует build/hash-storages/ — только если состояние базы совпадает
#      с основным деревом (иначе инкрементальное состояние невалидно)
#   4б. Генерирует build/.ibsrv/ibases.json под базу ворктри (не копия из
#      основного дерева: в файле путь базы, копия указывала бы на чужую)
#   5. Legacy Vanessa-артефакты (tools/VAParams.*) — копирует, если есть,
#      с предупреждением: старый тест-стек выведен из контура
#   6. Маркер контура: test — только для локальной файловой базы внутри
#      дерева; Srvr=/внешняя файловая база остаются prod без маркера
#   7. --share-base: пишет .dsh/1c/db-share строкой realpath(корень) и
#      предупреждает, если файл не покрыт git-ignore
#   8. Проверяет результат и при ошибке печатает точный список недостающего
#   9. Проверяет тестовое окружение testpilot резолвером целевого дерева
#      (contour.json дерева, TESTPILOT_PYTHON, стандартные venv/pipx) и
#      импорт модулей testpilot (перечень contour_paths.TESTPILOT_MODULES);
#      неготовность — WARN без отказа
#      инициализации. Печатает готовую команду run_e2e.sh с корнем дерева
#      и абсолютным путём пакета.
#
# НЕ делает (в отличие от канона omp): не ставит плагины — контур живёт в
# пакете DSH на машине ($DSH_1C_ROOT), проектные данные попадают в ворктри
# checkout'ом; машино-локальные входы копируются шагом 1б, проверка — шаг 8.
# НЕ переносит тяжёлое и производное: vendor/ (бинарники .cf/.cfe), .local/
# (память раннера и хеши базы — у копии своя), build/.ibsrv/data, .gitmark,
# *-map.html, .scratch, test-results, __pycache__.
#
# База:
#   File=<относительный путь> — у каждого дерева своя файловая база.
#   File=<абсолютный под основным деревом> — при init переписывается в
#       относительный: база ворктри — своя копия.
#       Нет базы: без флага — копия из основного дерева (долго и много места),
#       с --empty-ib — пустая база (годится для сборки из исходников).
#   Srvr=<сервер>;Ref=<база> — база ОДНА на все деревья: изоляции нет и быть
#       не может, поэтому одновременно с базой работает одно дерево — это
#       разводит замок гейта unica_source_gate (TTL 20 минут).
#
# ВАЖНО: только реальные копии, НЕ симлинки.

set -euo pipefail

EMPTY_IB=0
TEST_CONTOUR=0
SHARE_BASE=""
SHARE_GIVEN=0
ARGS=()
while [[ $# -gt 0 ]]; do
	case "$1" in
	--empty-ib) EMPTY_IB=1; shift ;;
	--test-contour) TEST_CONTOUR=1; shift ;;
	--share-base)
		if [[ $# -lt 2 ]]; then
			echo "✗ --share-base: нужен путь к корню дерева-владельца" >&2
			exit 2
		fi
		SHARE_GIVEN=1
		SHARE_BASE="$2"; shift 2 ;;
	--share-base=*) SHARE_GIVEN=1; SHARE_BASE="${1#*=}"; shift ;;
	*) ARGS+=("$1"); shift ;;
	esac
done
if [[ $SHARE_GIVEN -eq 1 && -z "$SHARE_BASE" ]]; then
	echo "✗ --share-base: нужен непустой путь к корню дерева-владельца" >&2
	exit 2
fi
WORKTREE="${ARGS[0]:-.}"
WORKTREE="$(cd "$WORKTREE" && pwd)"
SELF_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

# Флаг упразднён: маркер контура выводится из типа базы (решение оператора 1).
if [[ $TEST_CONTOUR -eq 1 ]]; then
	echo "• --test-contour упразднён: маркер ставится автоматически по типу базы"
fi

GIT_COMMON_DIR="$(git -C "$WORKTREE" rev-parse --git-common-dir 2>/dev/null || true)"
if [[ -z "$GIT_COMMON_DIR" ]]; then
	echo "✗ не git-репозиторий: $WORKTREE" >&2
	exit 2
fi
GIT_COMMON_DIR="$(cd "$GIT_COMMON_DIR" && pwd)"
MAIN_TREE="$(dirname "$GIT_COMMON_DIR")"

if [[ "$MAIN_TREE" == "$WORKTREE" ]]; then
	echo "✗ это основное дерево, а не ворктри: $WORKTREE" >&2
	exit 2
fi

# Владелец шаринга — проект 1С: маркеры те же, что у остальных скриптов
# контура (publish_ib/run_e2e): v8project.yaml либо каталог .dsh/1c.
SHARE_REAL=""
if [[ -n "$SHARE_BASE" ]]; then
	SHARE_REAL="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$SHARE_BASE")"
	if [[ ! -d "$SHARE_REAL" || ( ! -f "$SHARE_REAL/v8project.yaml" \
			&& ! -d "$SHARE_REAL/.dsh/1c" ) ]]; then
		echo "✗ --share-base: $SHARE_REAL — не проект 1С (нет v8project.yaml и .dsh/1c/)" >&2
		exit 2
	fi
fi

echo "Основное дерево: $MAIN_TREE"
echo "Ворктри:         $WORKTREE"
echo ""

ERRORS=0

# Нормализация абсолютного пути базы в скопированном машино-локальном входе:
# путь под основным деревом переписывается в путь копии ворктри (база —
# своя), путь вне основного дерева нормализовать некуда — отказ rc 2.
normalize_copy() { # $1 — вид (v8project|profiles), $2 — файл
	python3 - "$SELF_DIR" "$1" "$2" "$MAIN_TREE" "$WORKTREE" <<'PY'
import os, re, sys, tempfile

module_dir, kind, path, main_tree, worktree = sys.argv[1:6]
sys.path.insert(0, module_dir)
import contour_paths as cp

main_root = os.path.realpath(main_tree)
tree_root = os.path.realpath(worktree)


def under(target, root):
    return target == root or target.startswith(root + os.sep)


def rebase(absolute, key):
    """Абсолютный путь базы → путь в копии ворктри (от корня)."""
    resolved = os.path.realpath(absolute)
    if under(resolved, tree_root):
        return os.path.relpath(resolved, tree_root)
    if under(resolved, main_root):
        return os.path.relpath(resolved, main_root)
    print(f"✗ {path}: {key}: абсолютный путь вне основного дерева: {resolved} — "
          "нормализовать нельзя (база ворктри — своя копия)", file=sys.stderr)
    raise SystemExit(2)


text = open(path, encoding="utf-8").read()
lines = text.splitlines(keepends=True)
changed = False
if kind == "v8project":
    top, in_origin = None, False
    for index, line in enumerate(lines):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[:1] not in (" ", "\t"):
            top = line.split(":", 1)[0].strip()
            in_origin = False
            continue
        stripped = line.strip()
        if top == "infobases" and stripped.rstrip(":").strip() == "origin":
            in_origin = True
            continue
        match = re.match(r"^connection\s*:\s*(.+?)\s*$", stripped)
        if not match or not (top == "infobase"
                             or (top == "infobases" and in_origin)):
            continue
        value = cp._yaml_scalar(match.group(1))
        if not value.lower().startswith("file="):
            continue
        rest = value[len("file="):]
        path_quote = ""
        if rest[:1] in ("'", '"'):
            path_quote = rest[0]
            end = rest.find(path_quote, 1)
            absolute = rest[1:end] if end >= 0 else rest[1:]
            tail = rest[end + 1:] if end >= 0 else ""
        else:
            absolute, _, tail = rest.partition(";")
        if not os.path.isabs(absolute):
            continue
        key = "infobase.connection" if top == "infobase" \
            else "infobases.origin.connection"
        relative = rebase(absolute, key)
        new_value = "File=" + path_quote + relative + path_quote + tail
        lines[index] = line.replace(value, new_value, 1)
        changed = True
        print(f"• {os.path.basename(path)}: {key}: {absolute} → {relative}")
elif kind == "profiles":
    for entry in cp.parse_profiles(text):
        if entry["server"] or entry["_base_line"] is None \
                or not os.path.isabs(entry["base"]):
            continue
        key = f"profiles.{entry['name']}.base"
        relative = rebase(entry["base"], key)
        target = os.path.join(tree_root, relative)
        base_dir = os.path.dirname(os.path.abspath(path))
        new_base = os.path.relpath(target, base_dir)
        index = entry["_base_line"] - 1
        line = lines[index]
        if entry["base"] not in line:
            print(f"✗ {path}: {key}: значения нет в строке "
                  f"{entry['_base_line']}", file=sys.stderr)
            raise SystemExit(2)
        lines[index] = line.replace(entry["base"], new_base, 1)
        changed = True
        print(f"• {os.path.basename(path)}: {key}: {entry['base']} → {new_base}")
elif kind == "instances":
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^connection\s*:\s*(.+?)\s*$", stripped)
        if not match:
            continue
        value = cp._yaml_scalar(match.group(1))
        if not value.lower().startswith("file="):
            continue
        rest = value[len("file="):]
        path_quote = ""
        if rest[:1] in ("'", '"'):
            path_quote = rest[0]
            end = rest.find(path_quote, 1)
            absolute = rest[1:end] if end >= 0 else rest[1:]
            tail = rest[end + 1:] if end >= 0 else ""
        else:
            absolute, _, tail = rest.partition(";")
        if not os.path.isabs(absolute):
            continue
        resolved = os.path.realpath(absolute)
        if under(resolved, tree_root):
            relative = os.path.relpath(resolved, tree_root)
        elif under(resolved, main_root):
            relative = os.path.relpath(resolved, main_root)
        else:
            continue  # внешняя база инстанса: как есть
        new_value = "File=" + path_quote + relative + path_quote + tail
        lines[index] = line.replace(value, new_value, 1)
        changed = True
        print(f"• {os.path.basename(path)}: instances.connection: "
              f"{absolute} → {relative}")
if changed:
    directory = os.path.dirname(os.path.abspath(path))
    descriptor, temporary = tempfile.mkstemp(
        dir=directory, prefix=os.path.basename(path) + ".", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write("".join(lines))
        os.chmod(temporary, os.stat(path).st_mode)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
PY
}

# 3б. Профили и инстансы, чья файловая база не перенесена в ворктри (вторая
# база проекта, которую init не копирует): из копии они убираются, иначе
# doctor падает на нерезолвящемся base, а инстанс указывает в чужое дерево.
prune_absent_bases() { # $1 — вид (profiles|instances), $2 — файл, $3 — корень
	python3 - "$SELF_DIR" "$1" "$2" "$3" <<'PY'
import os, pathlib, sys, tempfile

module_dir, kind, path_arg, tree_arg = sys.argv[1:5]
sys.path.insert(0, module_dir)
import contour_paths as cp

path = pathlib.Path(path_arg)
tree = pathlib.Path(tree_arg).resolve()
if not path.is_file():
    raise SystemExit(0)
text = path.read_text(encoding="utf-8")
lines = text.splitlines(keepends=True)


def inside_tree(target):
    try:
        resolved = pathlib.Path(target).resolve()
    except OSError:
        return False
    return resolved == tree or str(resolved).startswith(str(tree) + os.sep)


names = []
if kind == "profiles":
    for entry in cp.parse_profiles(text):
        if entry["server"] or not entry["base"] or "\\" in entry["base"]:
            continue
        target = pathlib.Path(entry["base"]).expanduser()
        if not target.is_absolute():
            target = path.parent / target
        try:
            resolved = target.resolve()
        except OSError:
            continue
        if not resolved.is_dir():
            names.append(entry["name"])
            print(f"• профиль {entry['name']} убран: базы нет в ворктри "
                  f"({entry['base']})")
else:
    try:
        instances = cp.parse_instances_at(path)
    except (OSError, ValueError) as error:
        print(f"✗ {path}: {error}", file=sys.stderr)
        raise SystemExit(2)
    for instance in instances:
        connection = (instance.get("connection") or "").strip()
        if not connection.lower().startswith("file="):
            continue
        rest = connection[len("file="):]
        if rest[:1] in ("'", '"'):
            quote = rest[0]
            end = rest.find(quote, 1)
            raw = rest[1:end] if end >= 0 else rest[1:]
        else:
            raw = rest.split(";", 1)[0]
        raw = raw.strip()
        if not raw or raw.startswith("~"):
            continue
        target = pathlib.Path(raw)
        if not target.is_absolute():
            target = tree / target
        try:
            resolved = target.resolve()
        except OSError:
            continue
        if inside_tree(resolved) and not resolved.is_dir():
            names.append(instance["name"])
            print(f"• инстанс {instance['name']} убран: базы нет в ворктри "
                  f"({raw})")

if not names:
    raise SystemExit(0)

indents = {2} if kind == "profiles" else {1, 2}
out = []
index = 0
while index < len(lines):
    line = lines[index]
    stripped = line.strip()
    indent = len(line) - len(line.lstrip(" "))
    key = stripped.split(":", 1)[0].strip() if ":" in stripped else ""
    if stripped and not stripped.startswith("#") and indent in indents \
            and key in names:
        index += 1
        while index < len(lines):
            nxt = lines[index]
            if not nxt.strip():
                index += 1
                continue
            nind = len(nxt) - len(nxt.lstrip(" "))
            if nind <= indent:
                break
            index += 1
        continue
    out.append(line)
    index += 1

directory = os.path.dirname(os.path.abspath(path))
descriptor, temporary = tempfile.mkstemp(
    dir=directory, prefix=path.name + ".", suffix=".tmp")
try:
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write("".join(out))
    os.chmod(temporary, os.stat(path).st_mode)
    os.replace(temporary, path)
except BaseException:
    try:
        os.unlink(temporary)
    except OSError:
        pass
    raise
PY
}

# ── строка подключения к базе: локальный оверлей перекрывает основной файл.
# Формы: 0.12 `infobase.connection` и 0.13 `infobases.origin.connection`.
resolve_connection() {
	python3 - "$SELF_DIR" "$1" <<'PY'
import pathlib, re, sys
sys.path.insert(0, sys.argv[1])
import contour_paths
tree = pathlib.Path(sys.argv[2])
def read(name):
    f = tree / name
    if not f.exists():
        return None
    top, in_origin = None, False
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^\S", line):
            top = line.split(":", 1)[0].strip()
            in_origin = False
            continue
        stripped = line.strip()
        if top == "infobases" and stripped.rstrip(":").strip() == "origin":
            in_origin = True
            continue
        m = re.match(r"^connection\s*:\s*(.+?)\s*$", stripped)
        if m and (top == "infobase" or (top == "infobases" and in_origin)):
            return contour_paths._yaml_scalar(m.group(1))
    return None
print(read("v8project.local.yaml") or read("v8project.yaml") or "")
PY
}

# 1. v8project.local.yaml
if [[ -f "$MAIN_TREE/v8project.local.yaml" ]]; then
	cp -p "$MAIN_TREE/v8project.local.yaml" "$WORKTREE/v8project.local.yaml"
	normalize_copy v8project "$WORKTREE/v8project.local.yaml"
	echo "✓ v8project.local.yaml"
else
	echo "✗ нет $MAIN_TREE/v8project.local.yaml — креды и платформа не перенесены" >&2
	ERRORS=$((ERRORS + 1))
fi

# 1б. Машино-локальные входы контура: креды профилей, инстансы. В git они
# не живут (gitignore), checkout'ом в ворктри не попадают. contour.local.json
# не копируется: это чужой факт url, у дерева он появляется своим стендом.
for f in .dsh/1c/testpilot/profiles.yaml .dsh/1c/db-instances.yaml; do
	if [[ -f "$MAIN_TREE/$f" && ! -f "$WORKTREE/$f" ]]; then
		mkdir -p "$(dirname "$WORKTREE/$f")"
		cp -p "$MAIN_TREE/$f" "$WORKTREE/$f"
		if [[ "$f" == .dsh/1c/testpilot/profiles.yaml ]]; then
			normalize_copy profiles "$WORKTREE/$f"
		elif [[ "$f" == .dsh/1c/db-instances.yaml ]]; then
			normalize_copy instances "$WORKTREE/$f"
		fi
		echo "✓ $f (машино-локальный)"
	fi
done

# Дополнить каталог ворктри отсутствующими файлами из основного дерева.
# Существующее не перезаписывается. Копируется содержимое (`/.`), иначе
# `cp -r` в уже существующий каталог создаёт вложенную копию.
copy_missing_dir() { # $1 — относительный путь каталога, $2 — подпись
	local rel="$1" label="${2:-$1}"
	local src="$MAIN_TREE/$rel" dst="$WORKTREE/$rel"
	local before after
	[[ -d "$src" ]] || return 1
	mkdir -p "$dst"
	before="$(find "$dst" -mindepth 1 -printf '.' 2>/dev/null | wc -c)"
	if ! cp -a -n "$src/." "$dst/" 2>/dev/null; then
		echo "⚠ копирование $label: часть файлов не скопирована" >&2
		ERRORS=$((ERRORS + 1))
	fi
	after="$(find "$dst" -mindepth 1 -printf '.' 2>/dev/null | wc -c)"
	if [[ $after -gt $before ]]; then
		echo "✓ $label (дополнено отсутствующее: $((after - before)))"
	else
		echo "• $label — уже на месте"
	fi
	return 0
}

# 1в. .agents/skills и .agents/packs в git не живут: гейт пака и стилевой
# чекер ищут их в дереве. Без паков run_gates отвечает «паков нет: гейтов 0»,
# и проверка выглядит зелёной при выключенных гейтах.
if [[ -d "$MAIN_TREE/.agents/skills" ]]; then
	copy_missing_dir .agents/skills .agents/skills
fi
if [[ -d "$MAIN_TREE/.agents/packs" ]]; then
	copy_missing_dir .agents/packs .agents/packs
fi

# 1г. tools/: каталог целиком в .gitignore, checkout приносит только ранее
# добавленные в git файлы; машино-локальные ibsrv.sh, mcp/,
# syntax-check-excludes.txt, AGENTS.md дополняем, не перезаписывая
# существующие.
if [[ -d "$MAIN_TREE/tools" ]]; then
	copy_missing_dir tools tools/
fi

# 2. build/tools/
mkdir -p "$WORKTREE/build"
if [[ -d "$MAIN_TREE/build/tools" ]]; then
	copy_missing_dir build/tools build/tools/
else
	echo "✗ нет $MAIN_TREE/build/tools — в основном дереве выполни tools-download" >&2
	ERRORS=$((ERRORS + 1))
fi

# 3. Legacy Vanessa-артефакты: старый тест-стек выведен из контура, но если
# проект ими ещё пользуется — файлы уже дополнены шагом 1г; здесь только
# предупреждение (в готовом файле абсолютный путь базы основного дерева).
mkdir -p "$WORKTREE/tools"
if [[ -f "$WORKTREE/tools/VAParams.template.json" ]]; then
	echo "⚠ legacy: tools/VAParams.template.json (Vanessa вне контура)"
elif [[ -f "$WORKTREE/tools/VAParams.json" ]]; then
	chmod 600 "$WORKTREE/tools/VAParams.json" 2>/dev/null || true
	echo "⚠ legacy: tools/VAParams.json — проверь ПутьКИнфобазе:" >&2
	echo "  в нём может быть путь базы ОСНОВНОГО дерева" >&2
fi
if [[ -f "$WORKTREE/tools/va-env.local.json" ]]; then
	chmod 600 "$WORKTREE/tools/va-env.local.json" 2>/dev/null || true
	echo "⚠ legacy: tools/va-env.local.json"
fi

# 4. База
CONNECTION="$(resolve_connection "$WORKTREE")"
CONNECTION_LC="${CONNECTION,,}"
COPY_HASHES=1

# Локальность базы решает одна функция contour_paths (её же использует
# правило контура в Т4); в bash второй копии правила нет.
CONTOUR_LOCAL=0
if [[ -n "$CONNECTION" ]] && python3 - "$SELF_DIR" "$CONNECTION" "$WORKTREE" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import contour_paths
raise SystemExit(0 if contour_paths.connection_is_local_file(
    sys.argv[2], sys.argv[3]) else 1)
PY
then
	CONTOUR_LOCAL=1
fi
echo ""
if [[ $CONTOUR_LOCAL -eq 1 ]]; then
	echo "• контур: test (локальная файловая база внутри дерева)"
elif [[ -z "$CONNECTION" ]]; then
	echo "• контур: prod (база не объявлена)"
elif [[ "$CONNECTION_LC" == srvr=* ]]; then
	echo "• контур: prod (серверная база)"
else
	echo "• контур: prod (внешняя файловая база)"
fi

if [[ -z "$CONNECTION" ]]; then
	echo "⚠ база не объявлена ни в v8project.yaml, ни в оверлее"
	COPY_HASHES=0
elif [[ "$CONNECTION_LC" == file=* ]]; then
	REL="${CONNECTION:5}"
	IB="$WORKTREE/$REL"
	MAIN_IB="$MAIN_TREE/$REL"
	if [[ -d "$IB" ]]; then
		echo "✓ файловая база на месте: $REL"
	elif [[ $EMPTY_IB -eq 1 ]]; then
		mkdir -p "$IB"
		echo "• файловая база создана пустой: $REL (данных нет)"
		COPY_HASHES=0
	elif [[ -d "$MAIN_IB" ]]; then
		echo "• копирую файловую базу из основного дерева: $REL ($(du -sh "$MAIN_IB" 2>/dev/null | cut -f1))…"
		# Толерантная копия: в базе бывают 0-байтовые заглушки чужого UID
		# (1CHelpIndex в distrobox) — cp -a на них рвёт set -e. Копируем
		# по-файлово, нечитаемое пропускаем с предупреждением (это
		# регенерируемые индексы платформы, базе они не нужны).
		mkdir -p "$IB"
		if cp -a "$MAIN_IB/." "$IB/" 2>/dev/null; then
			:
		else
			SKIPPED=0
			while IFS= read -r -d '' src; do
				rel="${src#"$MAIN_IB"/}"
				dest="$IB/$rel"
				if [[ -d "$src" ]]; then
					mkdir -p "$dest"
				elif cp -p "$src" "$dest" 2>/dev/null; then
					:
				else
					SKIPPED=$((SKIPPED + 1))
					[[ $SKIPPED -le 5 ]] && echo "  ⚠ пропущено (не читается): $rel" >&2
				fi
			done < <(find "$MAIN_IB" -print0)
			[[ $SKIPPED -gt 5 ]] && echo "  ⚠ …и ещё $((SKIPPED - 5)) файлов пропущено" >&2
			[[ $SKIPPED -gt 0 ]] && echo "• пропущено нечитаемых: $SKIPPED (обычно 1CHelpIndex — регенерируется)"
		fi
		echo "✓ база скопирована"
	else
		echo "✗ файловой базы нет ни в ворктри, ни в основном дереве: $REL" >&2
		echo "  подними пустую: $0 $WORKTREE --empty-ib" >&2
		ERRORS=$((ERRORS + 1))
		COPY_HASHES=0
	fi
else
	echo "⚠ база серверная и общая для всех деревьев: $CONNECTION"
	echo "  изоляции здесь нет и быть не может — одновременные операции разводит"
	echo "  замок гейта unica_source_gate (TTL 20 минут)."
fi

# 3б. Профили и инстансы без базы в ворктри не остаются: вторая база проекта
# не копируется, а профиль на неё роняет doctor. Копия — уже после шага 3,
# чтобы основная база успела появиться в дереве.
if [[ -f "$WORKTREE/.dsh/1c/testpilot/profiles.yaml" ]]; then
	prune_absent_bases profiles "$WORKTREE/.dsh/1c/testpilot/profiles.yaml" "$WORKTREE"
fi
if [[ -f "$WORKTREE/.dsh/1c/db-instances.yaml" ]]; then
	prune_absent_bases instances "$WORKTREE/.dsh/1c/db-instances.yaml" "$WORKTREE"
fi

# 4б. build/.ibsrv/ibases.json — конфиг публикации под базу ворктри. KB
# проекта ссылается на этот файл, а он содержит путь базы дерева: копия из
# основного дерева указывала бы на чужую базу. Генерируем той же функцией,
# что publish_ib.sh start; data/ и логи стенда не переносим.
PUBLISH_CONFIG_EXPECTED=0
if [[ "$CONNECTION_LC" == file=* ]]; then
	IB_BASE="$WORKTREE/${CONNECTION:5}"
	if [[ -d "$IB_BASE" ]]; then
		PUBLISH_CONFIG_EXPECTED=1
		if CONFIG_OUT="$(cd "$WORKTREE" && bash "$SELF_DIR/publish_ib.sh" config "$IB_BASE" 2>&1)"; then
			echo "✓ build/.ibsrv/ibases.json (конфиг публикации под базу ворктри)"
		else
			echo "✗ build/.ibsrv/ibases.json не сгенерирован: $CONFIG_OUT" >&2
			ERRORS=$((ERRORS + 1))
		fi
	fi
fi

# 5. build/hash-storages/ — инкрементальное состояние сборки
if [[ $COPY_HASHES -eq 1 && -d "$MAIN_TREE/build/hash-storages" ]]; then
	copy_missing_dir build/hash-storages build/hash-storages/
elif [[ $COPY_HASHES -eq 0 ]]; then
	echo "• build/hash-storages/ не копирую: база не совпадает с основным деревом"
fi

# 6. Проверка
echo ""
echo "=== Проверка воркспейса ==="
declare -A MISSING_SEEN=()
MISSING_LIST=()

missing_add() { # $1 — путь относительно корня ворктри; предок уже в списке — не дублируем
	local path="$1" acc="" part
	local -a parts=()
	IFS='/' read -r -a parts <<< "$path"
	for part in "${parts[@]}"; do
		acc="${acc:+$acc/}$part"
		[[ -n "${MISSING_SEEN[$acc]:-}" ]] && return 0
	done
	MISSING_SEEN["$path"]=1
	MISSING_LIST+=("$path")
	return 0
}

present_in_worktree() {
	[[ -e "$WORKTREE/$1" || -L "$WORKTREE/$1" ]]
}

verify_file() { # $1 — обязательный файл
	if [[ -f "$WORKTREE/$1" ]]; then
		echo "✓ $1"
	else
		missing_add "$1"
	fi
}

verify_tree() { # $1 — каталог, зеркалируемый из основного дерева
	local rel="$1" entry
	if [[ -L "$WORKTREE/$rel" || ! -d "$WORKTREE/$rel" ]]; then
		missing_add "$rel"
		return 0
	fi
	echo "✓ $rel/"
	while IFS= read -r entry; do
		[[ -z "$entry" ]] && continue
		if [[ ! -e "$WORKTREE/$rel/$entry" && ! -L "$WORKTREE/$rel/$entry" ]]; then
			missing_add "$rel/$entry"
		fi
	done < <(cd "$MAIN_TREE/$rel" && find . -mindepth 1 -printf '%P\n' | sort)
}

for f in v8project.local.yaml v8project.yaml .dsh/1c/contour.json .dsh/1c/testpilot/profiles.yaml; do
	verify_file "$f"
done
for rel in .agents/skills .agents/packs tools build/tools; do
	if [[ -d "$MAIN_TREE/$rel" ]]; then
		verify_tree "$rel"
	elif present_in_worktree "$rel"; then
		echo "✓ $rel/"
	elif [[ "$rel" == ".agents/skills" ]]; then
		echo "• $rel/ нет и в основном дереве — гейты пака в ворктри недоступны"
	else
		echo "• $rel/ нет и в основном дереве — не переносится"
	fi
done
if [[ $COPY_HASHES -eq 1 && -d "$MAIN_TREE/build/hash-storages" ]]; then
	verify_tree build/hash-storages
fi
if [[ $PUBLISH_CONFIG_EXPECTED -eq 1 ]]; then
	verify_file build/.ibsrv/ibases.json
fi

if [[ ${#MISSING_LIST[@]} -gt 0 || $ERRORS -gt 0 ]]; then
	echo ""
	if [[ ${#MISSING_LIST[@]} -gt 0 ]]; then
		echo "Не хватает (${#MISSING_LIST[@]}):" >&2
		printf '  - %s\n' "${MISSING_LIST[@]}" >&2
	fi
	if [[ $ERRORS -gt 0 ]]; then
		echo "Ошибок: $ERRORS" >&2
	fi
	exit 1
fi

# Маркер ставится после успешной проверки: test — только своя файловая база
# внутри дерева, иначе контур остаётся prod (fail-closed).
if [[ $CONTOUR_LOCAL -eq 1 ]]; then
	mkdir -p "$WORKTREE/.dsh/1c"
	MARKER="$WORKTREE/.dsh/1c/contour"
	if [[ -f "$MARKER" ]]; then
		MARKER_VALUE="$(head -n 1 "$MARKER")"
		echo "• маркер уже стоит: ${MARKER_VALUE:-<пусто>}, не трогаю"
	else
		printf 'test\n' >"$MARKER"
		echo "✓ .dsh/1c/contour = test"
	fi
fi

# Шаринг базы: одна строка realpath(корень владельца), запись атомарна.
if [[ -n "$SHARE_REAL" ]]; then
	mkdir -p "$WORKTREE/.dsh/1c"
	SHARE_TMP="$WORKTREE/.dsh/1c/db-share.tmp.$$"
	printf '%s\n' "$SHARE_REAL" >"$SHARE_TMP"
	mv -f "$SHARE_TMP" "$WORKTREE/.dsh/1c/db-share"
	echo "✓ .dsh/1c/db-share: $SHARE_REAL"
	IGNORE_RC=0
	git -C "$WORKTREE" check-ignore -q .dsh/1c/db-share || IGNORE_RC=$?
	if [[ $IGNORE_RC -eq 1 ]]; then
		echo "⚠ .dsh/1c/db-share не покрыт git-ignore — добавь строку в .gitignore: .dsh/1c/db-share" >&2
	elif [[ $IGNORE_RC -ne 0 ]]; then
		echo "⚠ git check-ignore .dsh/1c/db-share: rc $IGNORE_RC — игнор не проверен" >&2
	fi
fi

DB_REMINDER_KIND="stand"
DB_REMINDER_VALUE=""
if [[ -n "$SHARE_REAL" ]]; then
	DB_REMINDER_KIND="share"
	DB_REMINDER_VALUE="$SHARE_REAL"
else
	DB_REMINDER_RAW="$(python3 - "$SELF_DIR" "$WORKTREE" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import contour_paths

decision = contour_paths.resolve_db(sys.argv[2])
kind = decision.get("kind")
if kind == "own":
    print("own\t" + decision.get("url", ""))
elif kind == "share":
    print("share\t" + decision.get("owner", ""))
PY
)"
	if [[ -n "$DB_REMINDER_RAW" ]]; then
		IFS=$'\t' read -r DB_REMINDER_KIND DB_REMINDER_VALUE <<<"$DB_REMINDER_RAW"
	fi
fi

case "$DB_REMINDER_KIND" in
own)
	echo "Напоминание: адрес 1c-db в ворктри даёт свой действительный факт: $DB_REMINDER_VALUE"
	;;
share)
	echo "Напоминание: адрес 1c-db в ворктри даёт владелец db-share: $DB_REMINDER_VALUE"
	;;
*)
	echo "Напоминание: без своего стенда и без db-share адрес 1c-db в ворктри появится после подъёма своего стенда: bash \"\$DSH_1C_ROOT/scripts/start_1c_db.sh\" \"$WORKTREE\""
	;;
esac

# 9. Тестовое окружение testpilot: интерпретатор выбирается резолвером по
# contour.json целевого дерева (не основного), затем TESTPILOT_PYTHON и
# стандартные venv/pipx; выбор и проверка — contour_paths, второй копии
# правила нет. Неготовность — WARN, инициализация не падает. Команда
# прогона печатается всегда: корень дерева и абсолютный путь пакета.
echo ""
echo "=== Тестовое окружение testpilot ==="
TP_ENV="$(python3 - "$SELF_DIR" "$WORKTREE" <<'PY'
import shlex, sys
sys.path.insert(0, sys.argv[1])
import contour_paths
item = contour_paths.resolve_testpilot_python(sys.argv[2])
print("TP_PY=" + shlex.quote(item["python"] or ""))
print("TP_SOURCE=" + shlex.quote(item["source"] or ""))
print("TP_REASON=" + shlex.quote(item["reason"] or ""))
print("TP_OK=" + ("1" if item["ok"] else "0"))
print("TP_MODULES=" + shlex.quote(" ".join(contour_paths.TESTPILOT_MODULES)))
PY
)" || TP_ENV="TP_PY='' TP_SOURCE='не задано' TP_REASON='резолвер contour_paths.py не выполнен' TP_OK=0 TP_MODULES=''"
eval "$TP_ENV"
TP_MODULE_LIST=()
if [[ -n "${TP_MODULES:-}" ]]; then
	read -r -a TP_MODULE_LIST <<< "$TP_MODULES"
fi
TP_MODULES_TEXT=""
for MODULE in "${TP_MODULE_LIST[@]}"; do
	TP_MODULES_TEXT="${TP_MODULES_TEXT:+$TP_MODULES_TEXT, }$MODULE"
done
TP_READY=0
TP_MISSING=""
TP_IMPORT_ERRORS=""
if [[ "${TP_OK:-0}" == "1" ]]; then
	TP_READY=1
	for MODULE in "${TP_MODULE_LIST[@]}"; do
		if IMPORT_ERR="$("$TP_PY" -c "import $MODULE" 2>&1)"; then
			continue
		fi
		TP_READY=0
		IMPORT_LAST="$(printf '%s\n' "$IMPORT_ERR" | tail -n 1)"
		if [[ "$IMPORT_ERR" == *"No module named"* ]]; then
			TP_MISSING="${TP_MISSING:+$TP_MISSING, }$MODULE"
		else
			TP_IMPORT_ERRORS="${TP_IMPORT_ERRORS:+$TP_IMPORT_ERRORS; }$MODULE: ${IMPORT_LAST:-импорт завершился с ошибкой}"
		fi
	done
fi
if [[ $TP_READY -eq 1 ]]; then
	echo "✓ интерпретатор testpilot: $TP_PY ($TP_SOURCE); модули $TP_MODULES_TEXT — есть"
elif [[ "${TP_OK:-0}" != "1" ]]; then
	TP_REASON_TEXT="${TP_REASON:-отказ резолвера}"
	TP_HINT=""
	if [[ "$TP_REASON_TEXT" != *"scripts/install_testpilot.sh"* ]]; then
		TP_HINT="; поставь окружение: scripts/install_testpilot.sh"
	fi
	echo "⚠ WARN: интерпретатор testpilot: $TP_PY ($TP_SOURCE) — $TP_REASON_TEXT; модули не проверены${TP_MODULES_TEXT:+ ($TP_MODULES_TEXT)}$TP_HINT" >&2
else
	TP_DETAIL=""
	if [[ -n "$TP_MISSING" ]]; then
		TP_DETAIL="нет модулей: $TP_MISSING"
	fi
	if [[ -n "$TP_IMPORT_ERRORS" ]]; then
		TP_DETAIL="${TP_DETAIL:+$TP_DETAIL; }ошибка импорта: $TP_IMPORT_ERRORS"
	fi
	echo "⚠ WARN: интерпретатор testpilot: $TP_PY ($TP_SOURCE) — $TP_DETAIL; поставь окружение: scripts/install_testpilot.sh" >&2
fi
echo "Команда прогона: cd \"$WORKTREE\" && bash \"$SELF_DIR/run_e2e.sh\" [профиль] [TESTS…]"

echo ""
echo "Воркспейс готов. Проверь: unica.project.status { \"cwd\": \"$WORKTREE\" }"
echo "Контур живёт в пакете DSH на машине; MCP-записи пресет строит из входов"
echo "проекта. Проверь установку: python3 \"\$DSH_1C_ROOT/scripts/doctor.py\" \"$WORKTREE\""
if [[ "$CONNECTION_LC" == srvr=* ]]; then
	echo "База общая: перед операциями убедись, что в основном дереве никто не грузит."
fi
