#!/usr/bin/env bash
# Удаляет default-сеть compose-проекта, если в проекте не осталось контейнеров.
# Аргумент: точное имя compose-проекта.
set -euo pipefail

compose_project="${1:?имя compose-проекта}"
containers="$(docker ps -aq --filter "label=com.docker.compose.project=$compose_project")"
[ -z "$containers" ] || exit 0

network_ids="$(docker network ls -q \
    --filter "label=com.docker.compose.project=$compose_project" \
    --filter "name=^${compose_project}_default$")"
while IFS= read -r network_id; do
    [ -n "$network_id" ] || continue
    docker network rm "$network_id"
done <<< "$network_ids"
