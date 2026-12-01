#!/usr/bin/env bash
set -euo pipefail

failed=0

while IFS= read -r -d '' agents_file; do
    case "$agents_file" in
        AGENTS.md|*/AGENTS.md) ;;
        *) continue ;;
    esac
    lines="$(wc -l < "$agents_file")"
    if (( lines > 200 )); then
        printf 'check-agents: %s содержит %s строк, лимит 200.\n' "$agents_file" "$lines" >&2
        failed=1
    fi
    while IFS= read -r quoted_path; do
        path="${quoted_path:1:-1}"
        case "$path" in
            make|-*|*' '*|*'('*|*'='*|*'<'*|*'>'*) continue ;;
            # Абсолютный путь называет состояние хоста, а не файл дерева: на сервере офлоада,
            # где идёт full-check, его нет.
            /*) continue ;;
        esac
        # Генерируемые пути в .gitignore отсутствуют в чистом checkout до генерации. Отслеживаемый
        # путь внутри ignored-каталога синхронизация на сервер не доставляет, но в git он есть:
        # --no-index сверяет с шаблонами ignore и отслеживаемые файлы. Каталоговый шаблон
        # (`target/`) git применяет к пути без слеша, только когда каталог существует: вторая
        # проверка со слешем делает итог одинаковым в главном дереве, чистом checkout и worktree.
        # Glob ls-files разворачивает по отслеживаемым файлам; совпадения, удалённые с диска без
        # git add, не в счёт: иначе full-check зелёный, а pre-commit после индексации удаления красный.
        if [ ! -e "$path" ] && ! git check-ignore -q --no-index -- "$path" \
            && ! git check-ignore -q --no-index -- "${path%/}/" \
            && [ "$(git ls-files -- "$path")" = "$(git ls-files --deleted -- "$path")" ]; then
            printf 'check-agents: путь %s из %s не существует.\n' "$path" "$agents_file" >&2
            failed=1
        fi
    done < <(grep -oE '`[^`]+`' "$agents_file" || true)
done < <(git ls-files -z --cached --others --exclude-standard)

exit "$failed"
