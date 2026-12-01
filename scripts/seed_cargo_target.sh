#!/usr/bin/env bash
# Засевает cargo target linked worktree копией target главного дерева, чтобы первая сборка
# worktree не шла с нуля. cp --reflink=auto делает reflink там, где ФС его умеет (btrfs, XFS),
# и обычную копию там, где нет (ext4, tmpfs): решает ФС машины, а не рецепт проекта.
# Usage: seed_cargo_target.sh <относительный путь target>
set -euo pipefail

if [ "$#" -ne 1 ] || [ -z "$1" ] || [ "$1" != "${1#/}" ]; then
	printf 'seed_cargo_target: нужен один относительный путь target\n' >&2
	exit 2
fi
target="$1"

git_dir="$(git rev-parse --path-format=absolute --git-dir)"
common_dir="$(git rev-parse --path-format=absolute --git-common-dir)"
main_target="$(dirname "$common_dir")/$target"
# Главное дерево, уже засеянный worktree и главное дерево без сборки засевать нечем.
if [ "$git_dir" = "$common_dir" ] || [ -e "$target" ] || [ ! -d "$main_target" ]; then
	exit 0
fi

# Копия во временный каталог рядом: оборванный засев не оставляет полупустой target.
partial="./$target.seed-$$"
trap 'rm -rf "$partial"' EXIT
cp -a --reflink=auto "$main_target" "$partial"
mv "$partial" "$target"
trap - EXIT
printf 'cargo target засеян из %s\n' "$main_target"
