#!/usr/bin/env bash
set -euo pipefail

# Корень и индекс проекта передаются проверкам явно, а локальное git-окружение
# не попадает в сборку, lint и тесты.
project_git_root="$(git rev-parse --show-toplevel)"
project_git_index="${GIT_INDEX_FILE:-$(git rev-parse --path-format=absolute --git-path index)}"
case "$project_git_index" in
    /*) ;;
    *) project_git_index="$project_git_root/$project_git_index" ;;
esac
while IFS= read -r git_variable; do
    unset "$git_variable"
done < <(git rev-parse --local-env-vars)
export PROJECT_GIT_ROOT="$project_git_root"
export PROJECT_GIT_INDEX="$project_git_index"
