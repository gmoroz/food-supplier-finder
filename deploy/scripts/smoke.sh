#!/usr/bin/env bash
set -euo pipefail

base="http://127.0.0.1:${APP_HOST_PORT:?задайте APP_HOST_PORT}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

fetch() {
    local method="$1"
    local url="$2"
    local outfile="$3"
    shift 3
    curl --silent --show-error --connect-timeout 5 --max-time 10 \
        --output "$outfile" --write-out '%{http_code}' \
        -X "$method" "$@" "$url"
}

expect_status() {
    local actual="$1"
    local expected="$2"
    local body="$3"
    if [ "$actual" != "$expected" ]; then
        printf 'deploy-smoke: %s вернул %s, ожидался %s\n%s\n' "$body" "$actual" "$expected" "$(cat "$body")" >&2
        exit 1
    fi
}

# JSON без host python3/jq: допускаем пробелы вокруг «:» (FastAPI vs serde/Fastify).
json_string_eq() {
    local file="$1"
    local key="$2"
    local value="$3"
    grep -Eq "\"${key}\"[[:space:]]*:[[:space:]]*\"${value}\"" "$file"
}

json_first_id() {
    local file="$1"
    local match
    match="$(grep -Eo '"id"[[:space:]]*:[[:space:]]*[0-9]+' "$file" | head -n1 || true)"
    if [ -z "$match" ]; then
        printf ''
        return 0
    fi
    printf '%s\n' "${match##*:}" | tr -d '[:space:]'
}

health_code="$(fetch GET "$base/health" "$work/health.json" --retry-connrefused --retry 20 --retry-delay 1 --retry-max-time 30)"
expect_status "$health_code" 200 "$work/health.json"
if ! json_string_eq "$work/health.json" status ok; then
    printf 'deploy-smoke: /health status не ok\n%s\n' "$(cat "$work/health.json")" >&2
    exit 1
fi
printf 'deploy-smoke: /health ok\n'

root_code="$(fetch GET "$base/" "$work/root.html")"
expect_status "$root_code" 200 "$work/root.html"
client_code="$(fetch GET "$base/client-page" "$work/client.html")"
expect_status "$client_code" 200 "$work/client.html"
if ! cmp -s "$work/root.html" "$work/client.html"; then
    printf 'deploy-smoke: / и /client-page отдали разное тело\n' >&2
    exit 1
fi
if ! grep -Fq 'id="root"' "$work/root.html" || ! grep -Fq '<title>' "$work/root.html"; then
    printf 'deploy-smoke: / не является index.html SPA\n' >&2
    exit 1
fi
printf 'deploy-smoke: / и /client-page отдают index.html\n'

create_code="$(fetch POST "$base/api/v1/items" "$work/create.json" \
    -H 'content-type: application/json' \
    -d '{"title":"deploy-smoke","description":"probe"}')"
expect_status "$create_code" 201 "$work/create.json"
list_code="$(fetch GET "$base/api/v1/items" "$work/list.json")"
expect_status "$list_code" 200 "$work/list.json"
if ! json_string_eq "$work/create.json" title deploy-smoke; then
    printf 'deploy-smoke: POST /api/v1/items без title=deploy-smoke\n%s\n' "$(cat "$work/create.json")" >&2
    exit 1
fi
created_id="$(json_first_id "$work/create.json")"
if [ -z "$created_id" ]; then
    printf 'deploy-smoke: POST /api/v1/items без числового id\n%s\n' "$(cat "$work/create.json")" >&2
    exit 1
fi
if ! grep -Eq "\"id\"[[:space:]]*:[[:space:]]*${created_id}([,}[:space:]]|$)" "$work/list.json"; then
    printf 'deploy-smoke: GET /api/v1/items не содержит id=%s\n%s\n' "$created_id" "$(cat "$work/list.json")" >&2
    exit 1
fi
if ! json_string_eq "$work/list.json" title deploy-smoke; then
    printf 'deploy-smoke: GET /api/v1/items не содержит title=deploy-smoke\n%s\n' "$(cat "$work/list.json")" >&2
    exit 1
fi
printf 'deploy-smoke: POST и GET /api/v1/items ok\n'

nope_code="$(fetch GET "$base/api/v1/nope" "$work/nope.json")"
expect_status "$nope_code" 404 "$work/nope.json"
if ! json_string_eq "$work/nope.json" error_code not_found; then
    printf 'deploy-smoke: /api/v1/nope error_code не not_found\n%s\n' "$(cat "$work/nope.json")" >&2
    exit 1
fi
printf 'deploy-smoke: /api/v1/nope not_found\n'
