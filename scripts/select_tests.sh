#!/usr/bin/env bash
# Выбор целей make test по изменённому коду.
# Аргументы: общие пути одной строкой (их правка запускает все цели), затем <цель>=<пути через пробел>
# и необязательно !<цель>=<пути>: исключения внутри путей цели (правка исключённого файла цель не запускает).
# База сравнения: общая точка HEAD и основной ветки origin (origin/HEAD, иначе origin/main, origin/master);
# в изменённых входят коммиты ветки, индекс, правки рабочего дерева и неотслеживаемые файлы.
# Основная ветка неизвестна или TEST_ALL=1 - выбираются все цели: изменённый код определить нельзя.
# stdout - выбранные цели через пробел, отчёт о запуске и пропуске - stderr.
# Режим --changed без аргументов: stdout - изменённые файлы по строке; код 3 - изменённое определить нельзя
# (TEST_ALL=1, нет основной ветки), цель, которая выбирает тесты по файлам, считает изменённым всё.
set -euo pipefail

changed_only=0
common_paths=""
if [ "${1:-}" = "--changed" ]; then
	changed_only=1
	shift
else
	common_paths="$1"
	shift
fi

report() {
	printf 'test: %s\n' "$*" >&2
}

targets=()
declare -A target_paths
declare -A target_excludes
for spec in "$@"; do
	if [[ "$spec" == '!'* ]]; then
		spec="${spec#!}"
		target_excludes[${spec%%=*}]="${spec#*=}"
		continue
	fi
	target="${spec%%=*}"
	paths="${spec#*=}"
	if [ -z "${paths//[[:space:]]/}" ]; then
		report "цель $target не объявляет пути: задай ${target}_TEST_PATHS в mk/ кубика или проекта"
		exit 1
	fi
	targets+=("$target")
	target_paths[$target]="$paths"
done

# Файл под одним из путей: путь - файл или каталог. Аргументы: файл, затем пути.
is_under() {
	local file="$1" path
	shift
	for path in "$@"; do
		path="${path#./}"
		path="${path%/}"
		if [ "$file" = "$path" ] || [[ "$file" == "$path"/* ]]; then
			return 0
		fi
	done
	return 1
}

# Исключение вне путей своей цели - опечатка: оно молча ничего не исключало бы.
for target in "${!target_excludes[@]}"; do
	if [ -z "${target_paths[$target]+set}" ]; then
		report "исключения заданы для неизвестной цели $target: проверь ${target}_TEST_EXCLUDE_PATHS"
		exit 1
	fi
	read -r -a declared <<<"${target_paths[$target]}"
	for excluded in ${target_excludes[$target]}; do
		if ! is_under "$excluded" "${declared[@]}"; then
			report "${target}_TEST_EXCLUDE_PATHS: путь $excluded вне ${target}_TEST_PATHS (${target_paths[$target]})"
			exit 1
		fi
	done
done

if [ "${#targets[@]}" -eq 0 ] && [ "$changed_only" -eq 0 ]; then
	report "целей тестов нет"
	exit 0
fi

select_all() {
	report "$1 -> запускаются все цели"
	[ "$changed_only" -eq 0 ] || exit 3
	for target in "${targets[@]}"; do
		report "запуск $target"
	done
	echo "${targets[*]}"
	exit 0
}

[ "${TEST_ALL:-}" != 1 ] || select_all "TEST_ALL=1"

git rev-parse --verify -q HEAD >/dev/null || select_all "в репозитории нет коммитов"
main_ref="$(git symbolic-ref -q --short refs/remotes/origin/HEAD || true)"
if [ -z "$main_ref" ]; then
	for candidate in origin/main origin/master; do
		if git rev-parse --verify -q "refs/remotes/$candidate" >/dev/null; then
			main_ref="$candidate"
			break
		fi
	done
fi
[ -n "$main_ref" ] || select_all "нет origin/HEAD, origin/main и origin/master: основная ветка неизвестна"
base="$(git merge-base HEAD "$main_ref")" || select_all "у HEAD нет общей истории с $main_ref"

changed="$({
	git -c core.quotePath=false diff --name-only --no-renames --relative "$base" -- .
	git -c core.quotePath=false ls-files --others --exclude-standard
} | sort -u)"
if [ -n "$changed" ]; then
	changed_count="$(printf '%s\n' "$changed" | wc -l)"
else
	changed_count=0
fi
report "база $main_ref ($(git rev-parse --short "$base")), изменённых файлов: $changed_count"

if [ "$changed_only" -eq 1 ]; then
	[ -z "$changed" ] || printf '%s\n' "$changed"
	exit 0
fi

# Файлы из $changed под одним из путей $1 и вне исключений $2.
files_under() {
	local file paths excluded
	read -r -a paths <<<"$1"
	read -r -a excluded <<<"${2:-}"
	while IFS= read -r file; do
		[ -n "$file" ] || continue
		if is_under "$file" "${paths[@]}" && ! is_under "$file" "${excluded[@]}"; then
			printf '%s\n' "$file"
		fi
	done <<<"$changed"
}

common_hits="$(files_under "$common_paths")"
[ -z "$common_hits" ] || select_all "общий вход $(printf '%s\n' "$common_hits" | head -n 1) изменён"

selected=()
claimed=""
for target in "${targets[@]}"; do
	hits="$(files_under "${target_paths[$target]}" "${target_excludes[$target]:-}")"
	if [ -n "$hits" ]; then
		hit_count="$(printf '%s\n' "$hits" | wc -l)"
		report "запуск $target: $(printf '%s\n' "$hits" | head -n 1)$([ "$hit_count" -le 1 ] || printf ' (+%s)' "$((hit_count - 1))")"
		selected+=("$target")
		claimed+="$hits"$'\n'
	else
		report "пропуск $target: нет изменений в ${target_paths[$target]}${target_excludes[$target]:+ (исключено ${target_excludes[$target]})}"
	fi
done

unclaimed="$(comm -23 <(printf '%s\n' "$changed" | sort -u) <(printf '%s' "$claimed" | sort -u) | grep -v '^$' || true)"
if [ -n "$unclaimed" ]; then
	report "изменены файлы вне путей целей: $(printf '%s\n' "$unclaimed" | head -n 10 | paste -sd ' ' -)"
fi
if [ "${#selected[@]}" -eq 0 ]; then
	report "изменённого кода, который проверяют тесты, нет: ни одна цель не запущена"
fi
echo "${selected[*]:-}"
