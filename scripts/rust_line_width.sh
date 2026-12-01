#!/usr/bin/env bash
# Падает на строке .rs-файла крейта (отслеживаемого или нового, не игнорируемого) длиннее max_width из rustfmt: rustfmt не режет
# строковые литералы и не падает на переполнении (error_on_line_overflow есть только в nightly).
# Ширина берётся у rustfmt для каждого файла (rustfmt.toml крейта или выше), длина считается
# в символах UTF-8, а не в байтах.
# Аргумент: каталог кубика внутри git-дерева проекта.
set -euo pipefail
# Репозиторий находится по каталогу крейта. GIT_DIR из окружения pre-commit в linked worktree
# сделал бы корнем текущий каталог, и git ls-files отдал бы пути не от крейта.
unset GIT_DIR GIT_WORK_TREE

crate_dir="$1"
failed=0

while IFS= read -r -d '' file; do
    # --cached отдаёт и файл, удалённый с диска до коммита: проверять в нём нечего.
    [ -f "$crate_dir/$file" ] || continue
    max_width="$(cd "$crate_dir" && rustfmt --print-config current "$file" | sed -n 's/^max_width = //p')"
    if [ -z "$max_width" ]; then
        printf 'rust-line-width: rustfmt не вернул max_width для %s/%s\n' "$crate_dir" "$file" >&2
        exit 1
    fi
    # -CSD: файл и вывод в UTF-8, -Mutf8: литерал сообщения тоже; length считает символы.
    report="$(cd "$crate_dir" && CRATE_DIR="$crate_dir" MAX_WIDTH="$max_width" perl -Mutf8 -CSD -ne '
        chomp;
        s/\r\z//;
        print "$ENV{CRATE_DIR}/$ARGV:$.: строка длиной ", length, " символов, ширина rustfmt $ENV{MAX_WIDTH}\n"
            if length > $ENV{MAX_WIDTH};
    ' "$file")"
    if [ -n "$report" ]; then
        printf '%s\n' "$report" >&2
        failed=1
    fi
# Новые файлы до git add тоже: иначе make lint в worktree зелёный, а pre-commit падает.
done < <(cd "$crate_dir" && git ls-files -z --cached --others --exclude-standard -- '*.rs')

exit "$failed"
