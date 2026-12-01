#!/usr/bin/env bash
# Копирует отсутствующие игнорируемые .env из главного дерева в linked worktree.
# Аргументы — <путь .env>:<KEY,KEY> из TREE_ENV_KEYS: эти ключи в копию не попадают,
# их свободные значения для этого дерева дописывает init-env кубика.
set -euo pipefail

declare -A tree_keys=()
for declaration in "$@"; do
	tree_keys["${declaration%%:*}"]+="${tree_keys[${declaration%%:*}]:+,}${declaration#*:}"
done

main_checkout_dir() {
	local git_dir common_dir
	git_dir="$(git rev-parse --path-format=absolute --git-dir)"
	common_dir="$(git rev-parse --path-format=absolute --git-common-dir)"
	if [ "$git_dir" = "$common_dir" ]; then
		return 1
	fi
	printf '%s\n' "$(dirname "$common_dir")"
}

main_checkout="$(main_checkout_dir)" || exit 0
mapfile -d '' tracked_files < <(git -C "$main_checkout" ls-files --cached -z)
declare -A tracked=() directories=()
for tracked_file in "${tracked_files[@]}"; do
	tracked["$tracked_file"]=1
	tracked_directory="$(dirname "$tracked_file")"
	while [ "$tracked_directory" != . ]; do
		directories["$tracked_directory"]=1
		tracked_directory="$(dirname "$tracked_directory")"
	done
done

candidates=(.env)
for tracked_directory in "${!directories[@]}"; do
	candidates+=("$tracked_directory/.env")
done

for candidate in "${candidates[@]}"; do
	source="$main_checkout/$candidate"
	destination="$PWD/$candidate"
	[ -f "$source" ] || continue
	[ -z "${tracked[$candidate]+present}" ] || continue
	if ! git -C "$main_checkout" check-ignore --quiet --no-index -- "$candidate"; then
		continue
	fi
	[ ! -e "$destination" ] && [ ! -L "$destination" ] || continue
	mkdir -p "$(dirname "$destination")"
	cp -L --preserve=mode --no-clobber -- "$source" "$destination"
	if [ -z "${tree_keys[$candidate]+present}" ]; then
		printf '%s\n' "$candidate"
		continue
	fi
	kept_lines="$(awk -v keys="${tree_keys[$candidate]//,/|}" '$0 !~ "^[[:space:]]*(" keys ")[[:space:]]*="' "$destination")"
	printf '%s\n' "$kept_lines" > "$destination"
	printf '%s без %s: значения для этого дерева выдаст init-env\n' "$candidate" "${tree_keys[$candidate]}"
done
