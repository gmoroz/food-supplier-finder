#!/usr/bin/env bash
set -euo pipefail

command_pattern='^deploy ([[:xdigit:]]{40}) ([[:xdigit:]]{64})$'
if [[ ! ${SSH_ORIGINAL_COMMAND:-} =~ $command_pattern ]]; then
    printf 'Ожидается команда deploy с SHA коммита и SHA-256 compose.yml\n' >&2
    exit 1
fi
commit_sha="${BASH_REMATCH[1],,}"
expected_compose="${BASH_REMATCH[2],,}"
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd -- "$script_dir"
exec 9>.deploy.lock
if ! flock -n 9; then
    printf 'Выкладка уже выполняется\n' >&2
    exit 1
fi
actual_compose="$(sha256sum compose.yml)"
if [ "${actual_compose%% *}" != "$expected_compose" ]; then
    printf 'compose.yml на сервере нужно обновить\n' >&2
    exit 1
fi

image="food-supplier-finder-deploy:$commit_sha"
previous=''
if [ -f .current-image ]; then
    previous="$(< .current-image)"
    if [[ ! $previous =~ ^food-supplier-finder-deploy:[[:xdigit:]]{40}$ ]]; then
        printf 'Некорректное состояние текущего образа\n' >&2
        exit 1
    fi
fi
loaded="$(docker load)"
if ! printf '%s\n' "$loaded" | grep -Fxq "Loaded image: $image" || ! docker image inspect "$image" >/dev/null; then
    printf 'Архив не содержит ожидаемый образ %s\n' "$image" >&2
    exit 1
fi
compose=(docker compose -p food-supplier-finder-deploy -f compose.yml --project-directory . --env-file .env)
if DEPLOY_IMAGE="$image" "${compose[@]}" up -d --wait --wait-timeout 420; then
    if container="$(DEPLOY_IMAGE="$image" "${compose[@]}" ps -q app)" && [ -n "$container" ] &&
        port="$(docker inspect --format '{{range $port, $bindings := .NetworkSettings.Ports}}{{range $bindings}}{{if eq .HostIp "127.0.0.1"}}{{.HostPort}}{{end}}{{end}}{{end}}' "$container")" &&
        [[ $port =~ ^[0-9]+$ ]] && curl --fail --silent --show-error --connect-timeout 3 --max-time 10 "http://127.0.0.1:$port/health" >/dev/null; then
        temp_state="$(mktemp .current-image.XXXXXX)"
        printf '%s\n' "$image" > "$temp_state"
        mv -f -- "$temp_state" .current-image
        images="$(docker image ls --format '{{.Repository}}:{{.Tag}}' food-supplier-finder-deploy)"
        while IFS= read -r candidate; do
            if [[ $candidate =~ ^food-supplier-finder-deploy:[[:xdigit:]]{40}$ ]] && [ "$candidate" != "$image" ] && [ "$candidate" != "$previous" ]; then
                docker image rm "$candidate"
            fi
        done <<< "$images"
        printf 'Выкладка завершена: %s\n' "$image"
        exit 0
    fi
fi
printf 'Новая версия не прошла проверку здоровья\n' >&2
DEPLOY_IMAGE="$image" "${compose[@]}" logs --tail 100 app >&2 || printf 'Не удалось прочитать логи приложения\n' >&2
if [ -n "$previous" ]; then
    printf 'Восстановление предыдущего образа %s\n' "$previous" >&2
    if DEPLOY_IMAGE="$previous" "${compose[@]}" up -d --wait --wait-timeout 420; then
        exit 1
    fi
    printf 'Не удалось восстановить предыдущий образ\n' >&2
fi
# Остановка без рабочей версии: restart: unless-stopped иначе перезапускает упавшее приложение по кругу.
printf 'Рабочей версии нет, приложение остановлено\n' >&2
DEPLOY_IMAGE="$image" "${compose[@]}" stop app >&2 || printf 'Не удалось остановить приложение\n' >&2
exit 1
