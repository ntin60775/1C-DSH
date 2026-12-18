#!/usr/bin/env bash
# worktree_new.sh — создать git-ворктри и сразу инициализировать его.
# Одна команда для агента вместо двух шагов `git worktree add` + init_worktree.sh.
#
# Использование:
#   worktree_new.sh <путь> -b <ветка> [--empty-ib] [--share-base <корень>]
#
# Внутри: `git worktree add -b <ветка> <путь> HEAD` от основного дерева
# текущего репозитория (каталог вызова может быть основным деревом или его
# подкаталогом), затем `init_worktree.sh <путь>` с пробросом его опций.
# Ключи init_worktree.sh: --empty-ib — пустая файловая база вместо копии;
# --share-base <корень> — общая база владельца (db-share); --test-contour
# принят и проигнорирован (маркер ставится по типу базы).
#
# Ворктри создан, а init упал — ворктри остаётся для разбора; команда
# повторного запуска init печатается, он идемпотентен.
set -euo pipefail

usage() {
	cat <<'USAGE'
worktree_new.sh — создать git-ворктри и сразу инициализировать его
Использование: worktree_new.sh <путь> -b <ветка> [--empty-ib] [--share-base <корень>]
  -b <ветка>         ветка нового ворктри (обязательно)
  --empty-ib         пустая файловая база вместо копии из основного дерева
  --share-base <корень>  общая база дерева-владельца (db-share)
USAGE
}

TARGET=""
BRANCH=""
INIT_ARGS=()
while [[ $# -gt 0 ]]; do
	case "$1" in
	-b|--branch)
		if [[ $# -lt 2 ]]; then
			echo "✗ -b: нужна ветка" >&2
			exit 2
		fi
		BRANCH="$2"; shift 2 ;;
	--branch=*) BRANCH="${1#*=}"; shift ;;
	--empty-ib|--test-contour) INIT_ARGS+=("$1"); shift ;;
	--share-base)
		if [[ $# -lt 2 ]]; then
			echo "✗ --share-base: нужен путь к корню дерева-владельца" >&2
			exit 2
		fi
		INIT_ARGS+=("$1" "$2"); shift 2 ;;
	--share-base=*) INIT_ARGS+=("$1"); shift ;;
	-h|--help) usage; exit 0 ;;
	-*) echo "✗ неизвестный флаг: $1" >&2; usage >&2; exit 2 ;;
	*)
		if [[ -n "$TARGET" ]]; then
			echo "✗ лишний аргумент: $1" >&2; usage >&2; exit 2
		fi
		TARGET="$1"; shift ;;
	esac
done
if [[ -z "$TARGET" || -z "$BRANCH" ]]; then
	usage >&2
	exit 2
fi

SELF_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

if ! TOP="$(git rev-parse --show-toplevel 2>/dev/null)"; then
	echo "✗ не git-репозиторий: $PWD" >&2
	exit 2
fi
COMMON="$(git -C "$TOP" rev-parse --git-common-dir)"
case "$COMMON" in /*) ;; *) COMMON="$TOP/$COMMON" ;; esac
COMMON="$(cd "$COMMON" && pwd)"
MAIN_TREE="$(dirname "$COMMON")"

case "$TARGET" in /*) ;; *) TARGET="$PWD/$TARGET" ;; esac
TARGET="$(realpath -m -- "$TARGET")"
if [[ -e "$TARGET" || -L "$TARGET" ]]; then
	echo "✗ путь уже существует: $TARGET" >&2
	exit 2
fi
if git -C "$MAIN_TREE" show-ref --verify --quiet "refs/heads/$BRANCH"; then
	echo "✗ ветка уже существует: $BRANCH" >&2
	exit 2
fi

mkdir -p "$(dirname "$TARGET")"
echo "Основное дерево: $MAIN_TREE"
echo "Ворктри:         $TARGET (ветка $BRANCH)"
echo ""
echo "• создаю ворктри…"
if ! git -C "$MAIN_TREE" worktree add -q -b "$BRANCH" "$TARGET" HEAD; then
	echo "✗ git worktree add не выполнен" >&2
	exit 2
fi

echo ""
INIT_RC=0
bash "$SELF_DIR/init_worktree.sh" "$TARGET" "${INIT_ARGS[@]}" || INIT_RC=$?
if [[ $INIT_RC -ne 0 ]]; then
	echo "" >&2
	echo "✗ ворктри создан, но init_worktree.sh не завершён (rc $INIT_RC): $TARGET" >&2
	echo "  повтори: bash \"$SELF_DIR/init_worktree.sh\" \"$TARGET\"${INIT_ARGS[*]:+ ${INIT_ARGS[*]}}" >&2
	exit "$INIT_RC"
fi

echo ""
echo "Ворктри готов: $TARGET"
echo "Дальше — сессия DSH в каталоге ворктри (или переключение cwd)."
