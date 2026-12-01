#!/usr/bin/env bash
# Проверяет согласованность ответов demo между установленными слоями.
set -euo pipefail

first_value=""
first_layer=""
for answers in .copier-answers-*.yml; do
    [ -f "$answers" ] || continue
    value="$(sed -n 's/^demo: //p' "$answers")"
    [ -n "$value" ] || continue
    layer="${answers#.copier-answers-}"
    layer="${layer%.yml}"
    case "$value" in true|false) ;; *) printf 'check-demo: %s: неверное значение demo: %s\n' "$layer" "$value" >&2; exit 1;; esac
    if [ -z "$first_value" ]; then
        first_value="$value"
        first_layer="$layer"
    elif [ "$first_value" != "$value" ]; then
        printf 'check-demo: ответы demo различаются: %s=%s, %s=%s. Выполни make configure-demo DEMO=<true|false>\n' \
            "$first_layer" "$first_value" "$layer" "$value" >&2
        exit 1
    fi
done
