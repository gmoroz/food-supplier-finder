#!/usr/bin/env bash
# Удаляет только dev-контейнер и его именованный том конкретного compose-проекта.
set -euo pipefail

project="$1"
service="$2"
volume="${project}_postgres_data"
containers="$(docker ps -aq --filter "label=com.docker.compose.project=$project" --filter "label=com.docker.compose.service=$service")"
if [ -n "$containers" ]; then
    docker rm -f $containers >/dev/null
fi
# Сеть проекта без контейнеров docker compose сам не удаляет.
if [ -z "$(docker ps -aq --filter "label=com.docker.compose.project=$project")" ]; then
    docker network ls -q --filter "label=com.docker.compose.project=$project" | xargs -r docker network rm >/dev/null
fi
volumes="$(docker volume ls -q --filter "label=com.docker.compose.project=$project" --filter 'label=com.docker.compose.volume=postgres_data')"
if grep -qxF "$volume" <<< "$volumes"; then
    docker volume rm "$volume" >/dev/null
    printf 'configure-demo: dev-БД %s пересоздаётся при следующем запуске.\n' "$project"
fi
