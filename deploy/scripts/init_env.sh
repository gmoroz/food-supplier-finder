#!/usr/bin/env bash
# Полный новый файл публикуется атомарно; пользовательские значения не перезаписываются.
set -euo pipefail

deploy_dir="${1:?каталог deploy}"
backend="${2:?кубик бэкенда}"
umask 077
# Блокировка каталога не оставляет lock-файл с секретами рядом с .env.
exec 9< "$deploy_dir"
flock -x 9
if [ -L "$deploy_dir/.env" ]; then
    printf 'deploy-init-env: .env не должен быть символической ссылкой\n' >&2
    exit 1
fi

original="$(mktemp "$deploy_dir/.env.original.XXXXXX")"
candidate="$(mktemp "$deploy_dir/.env.candidate.XXXXXX")"
merged="$(mktemp "$deploy_dir/.env.merged.XXXXXX")"
trap 'rm -f "$original" "$candidate" "$merged"' EXIT
existing=0
if [ -e "$deploy_dir/.env" ]; then
    existing=1
    cp "$deploy_dir/.env" "$original"
    missing=0
    while IFS='=' read -r key _; do
        [[ "$key" =~ ^(SECRET_KEY|POSTGRES_USER|POSTGRES_PASSWORD|POSTGRES_DB|APP_HOST_PORT|POSTGRES_HOST_PORT|DEPLOY_DB_URL)$ ]] || continue
        if ! grep -q "^$key=" "$original"; then
            missing=1
            break
        fi
    done < "$deploy_dir/.env.example"
    if [ "$missing" -eq 0 ]; then
        printf 'deploy-init-env: все ключи уже есть в %s/.env\n' "$deploy_dir"
        exit 0
    fi
fi

urlencode() {
    # Побайтовое кодирование компонентов DSN независимо от локали процесса.
    local LC_ALL=C value="$1" encoded='' character hex i
    for ((i = 0; i < ${#value}; i++)); do
        character="${value:i:1}"
        case "$character" in
            [a-zA-Z0-9.~_-]) encoded+="$character" ;;
            *) printf -v hex '%%%02X' "'$character"; encoded+="$hex" ;;
        esac
    done
    printf '%s' "$encoded"
}

declare -A credentials
for env_file in "$deploy_dir/.env.example" "$original"; do
    while IFS='=' read -r key value || [ -n "$key" ]; do
        case "$key" in
            POSTGRES_USER|POSTGRES_PASSWORD|POSTGRES_DB) credentials["$key"]="$value" ;;
        esac
    done < "$env_file"
done
password="${credentials[POSTGRES_PASSWORD]}"
if ! grep -q '^POSTGRES_PASSWORD=' "$original" && [ -z "$password" ]; then
    password="$(openssl rand -hex 16)"
fi
user_uri="$(urlencode "${credentials[POSTGRES_USER]}")"
password_uri="$(urlencode "$password")"
database_uri="$(urlencode "${credentials[POSTGRES_DB]}")"
ports="$(MAKEFLAGS='' MAKELEVEL=0 make --no-print-directory -s "$backend-free-ports" COUNT=2 "ENV_ROOT=$deploy_dir")"
app_port="$(printf '%s\n' "$ports" | sed -n '1p')"
pg_port="$(printf '%s\n' "$ports" | sed -n '2p')"
secret="$(openssl rand -hex 32)"
POSTGRES_PASSWORD="$password" SECRET_KEY="$secret" \
    DEPLOY_DB_URL="postgresql://$user_uri:$password_uri@postgres:5432/$database_uri" \
    APP_HOST_PORT="$app_port" POSTGRES_HOST_PORT="$pg_port" awk '
        /^(POSTGRES_PASSWORD|SECRET_KEY|APP_HOST_PORT|POSTGRES_HOST_PORT|DEPLOY_DB_URL)=/ {
            key = $0; sub(/=.*/, "", key)
            print key "=" ENVIRON[key]
            next
        }
        /^(POSTGRES_USER|POSTGRES_DB)=/ { print }
    ' "$deploy_dir/.env.example" > "$candidate"

if [ "$existing" -eq 1 ]; then
    awk '
        FILENAME == ARGV[1] {
            print
            if ($0 ~ /^[A-Za-z_][A-Za-z0-9_]*=/) {
                key = $0; sub(/=.*/, "", key); seen[key] = 1
            }
            next
        }
        /^[A-Za-z_][A-Za-z0-9_]*=/ {
            key = $0; sub(/=.*/, "", key)
            if (!(key in seen)) { print; seen[key] = 1 }
        }
    ' "$original" "$candidate" > "$merged"
    if ! cmp -s "$original" "$deploy_dir/.env"; then
        printf 'deploy-init-env: .env изменён другим процессом; повтори init\n' >&2
        exit 1
    fi
    mv -T "$merged" "$deploy_dir/.env"
elif ! ln -T "$candidate" "$deploy_dir/.env"; then
    if [ -e "$deploy_dir/.env" ] || [ -L "$deploy_dir/.env" ]; then
        printf 'deploy-init-env: %s/.env уже существует — не перезаписываю\n' "$deploy_dir"
        exit 0
    fi
    exit 1
fi
printf 'deploy-init-env: %s/.env дополнен без замены существующих значений\n' "$deploy_dir"
