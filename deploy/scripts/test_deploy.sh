#!/usr/bin/env bash
# Проверки настоящих make-рецептов; подмена внешних сбоев без запуска контейнеров.
set -euo pipefail

case "${0##*/}" in
    deploy-test-build)
        exit "${DEPLOY_TEST_BUILD_STATUS:-0}"
        ;;
    awk)
        case "${DEPLOY_TEST_WRITE:-}:${!#}" in
            "fail:$DEPLOY_TEST_ENV/.env.example")
                printf 'POSTGRES_PASSWORD=partial\n'
                exit 73
                ;;
            "race:$DEPLOY_TEST_ENV/.env.example")
                printf 'existing-secret\n' > "$DEPLOY_TEST_ENV/.env"
                ;;
        esac
        exec /usr/bin/awk "$@"
        ;;
    docker)
        case " $* " in
            *' image inspect '*) exit 0 ;;
            *' image rm '*)
                printf '%s\n' "$*" >> "$DEPLOY_TEST_ENV/image-actions"
                ;;
            *' up '*)
                if [ "${DEPLOY_TEST_REQUIRE_WAIT:-0}" = 1 ]; then
                    [[ " $* " == *' --wait-timeout '* ]] || exit 96
                fi
                touch "$DEPLOY_TEST_ENV/running"
                exit "${DEPLOY_TEST_UP_STATUS:-0}"
                ;;
            *' port '*) printf '127.0.0.1:23456\n' ;;
            *' logs '*) printf 'container logs\n' ;;
            *' down '*)
                if [ "${DEPLOY_TEST_DOWN_STATUS:-0}" -ne 0 ]; then
                    exit "$DEPLOY_TEST_DOWN_STATUS"
                fi
                rm "$DEPLOY_TEST_ENV/running"
                ;;
            *) exit 95 ;;
        esac
        exit 0
        ;;
    curl)
        connect_timeout=0
        max_time=0
        retry_max_time=0
        outfile=''
        url="${!#}"
        while [ "$#" -gt 0 ]; do
            case "$1" in
                --connect-timeout) connect_timeout="$2"; shift ;;
                --max-time) max_time="$2"; shift ;;
                --retry-max-time) retry_max_time="$2"; shift ;;
                --output) outfile="$2"; shift ;;
            esac
            shift
        done
        if [ "${DEPLOY_TEST_REQUIRE_TIMEOUT:-1}" = 1 ]; then
            [ "$connect_timeout" -gt 0 ] && [ "$max_time" -gt 0 ] || exit 97
        fi
        case "$url" in
            */health)
                if [ "${DEPLOY_TEST_REQUIRE_TIMEOUT:-1}" = 1 ]; then
                    [ "$retry_max_time" -gt 0 ] || exit 98
                fi
                printf '{"status":"ok"}' > "$outfile"
                printf '200'
                ;;
            */api/v1/nope)
                printf '{"error_code":"not_found"}' > "$outfile"
                printf '404'
                ;;
            *)
                printf '<title>app</title><div id="root"></div>' > "$outfile"
                printf '200'
                ;;
        esac
        exit 0
        ;;
esac

deploy_dir="${1:?каталог deploy}"
backend="${2:?тип бэкенда}"
script="$(realpath "$0")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export DEPLOY_TEST_ENV="$work"
mkdir "$work/bin"
ln -s "$(realpath .env.example)" "$work/.env.example"
ln -s "$(realpath "$deploy_dir/scripts")" "$work/scripts"
for command in awk docker curl deploy-test-build; do
    ln -s "$script" "$work/bin/$command"
done

fail() {
    printf 'deploy-test: %s\n' "$*" >&2
    exit 1
}

init_env() {
    make --no-print-directory deploy-init-env "DEPLOY_DIR=$work" "ENV_ROOT=$work"
}

smoke() {
    PATH="$work/bin:$PATH" DEPLOY_TEST_REQUIRE_TIMEOUT=0 make --no-print-directory deploy-smoke \
        -o "$backend-test" -o e2e-test-complete "MAKE=$work/bin/deploy-test-build" \
        DEPLOY_IMAGE=manual-app:local DEPLOY_BACKEND_IMAGE=manual-backend:local
}

case "${3:-all}" in
    compose_config)
        env_file="$work/compose.env"
        printf 'POSTGRES_USER=app\nPOSTGRES_PASSWORD=testpass\nPOSTGRES_DB=app\nAPP_HOST_PORT=20000\nPOSTGRES_HOST_PORT=20001\nSECRET_KEY=testsecret\nDB_URL=postgresql://dev@localhost/dev\nDEPLOY_DB_URL=postgresql://app:testpass@postgres:5432/app\nDEBUG=true\nPORT=23456\n' > "$env_file"
        COMPOSE_ENV_FILE="$env_file" docker compose -f "$deploy_dir/compose.yml" --env-file "$env_file" config --format json > "$work/config.json"
        jq -e '.services.app.environment.DEBUG == "false" and .services.app.environment.DB_URL == "postgresql://app:testpass@postgres:5432/app" and .services.app.environment.PORT == "8000" and .services.app.ports[0].target == 8000' "$work/config.json" > /dev/null || fail 'compose не изолирует настройки контейнера от dev'
        ;;
    compose_encoded_password)
        env_file="$work/compose.env"
        printf 'POSTGRES_USER=app\nPOSTGRES_PASSWORD=foo@bar\nPOSTGRES_DB=app\nAPP_HOST_PORT=20000\nPOSTGRES_HOST_PORT=20001\nSECRET_KEY=testsecret\nDEPLOY_DB_URL=postgresql://app:foo%%40bar@postgres:5432/app\n' > "$env_file"
        COMPOSE_ENV_FILE="$env_file" docker compose -f "$deploy_dir/compose.yml" --env-file "$env_file" config --format json > "$work/config.json"
        jq -e '.services.app.environment.DB_URL == "postgresql://app:foo%40bar@postgres:5432/app"' "$work/config.json" > /dev/null || fail 'compose не кодирует пароль в DB_URL'
        ;;
    permissions)
        umask 022
        init_env
        [ "$(stat -c %a "$work/.env")" = 600 ] || fail '.env должен иметь права 0600 при umask 022'
        ;;
    existing)
        init_env
        checksum="$(sha256sum "$work/.env")"
        init_env
        [ "$(sha256sum "$work/.env")" = "$checksum" ] || fail 'повторный init изменил существующий .env'
        ;;
    missing_keys)
        init_env
        cp "$work/.env" "$work/original.env"
        sed -i '/^POSTGRES_HOST_PORT=/d; /^POSTGRES_PASSWORD=/d; /^SECRET_KEY=/d' "$work/.env"
        checksum="$(sha256sum "$work/.env")"
        init_env
        [ "$(sha256sum "$work/.env")" != "$checksum" ] || fail 'init не дописал отсутствующие ключи'
        [ "$(stat -c %a "$work/.env")" = 600 ] || fail 'обновление изменило права 0600'
        while IFS= read -r assignment; do
            case "$assignment" in
                ''|'#'*) continue ;;
                *) grep -Fxq "$assignment" "$work/.env" || fail "init изменил существующее значение: ${assignment%%=*}" ;;
            esac
        done < <(sed '/^POSTGRES_HOST_PORT=/d; /^POSTGRES_PASSWORD=/d; /^SECRET_KEY=/d' "$work/original.env")
        grep -Eq '^POSTGRES_PASSWORD=[a-f0-9]{32}$' "$work/.env" || fail 'новый пароль не сгенерирован'
        port="$(sed -n 's/^POSTGRES_HOST_PORT=//p' "$work/.env")"
        [ "$port" -ge 20000 ] && [ "$port" -le 32767 ] || fail 'новый порт вне диапазона'
        [ "$port" != "$(sed -n 's/^APP_HOST_PORT=//p' "$work/.env")" ] || fail 'порты совпали'
        if [ "$backend" = python-api ]; then
            grep -Eq '^SECRET_KEY=[a-f0-9]{64}$' "$work/.env" || fail 'новый SECRET_KEY не сгенерирован'
        fi
        init_env
        [ "$(grep -c '^POSTGRES_HOST_PORT=' "$work/.env")" = 1 ] || fail 'init продублировал ключ'
        ;;
    missing_url)
        init_env
        password="$(sed -n 's/^POSTGRES_PASSWORD=//p' "$work/.env")"
        sed -i '/^DEPLOY_DB_URL=/d;s/^POSTGRES_USER=.*/POSTGRES_USER=interview/; s/^POSTGRES_DB=.*/POSTGRES_DB=interview_db/' "$work/.env"
        if COMPOSE_ENV_FILE="$work/.env" docker compose -f "$deploy_dir/compose.yml" --env-file "$work/.env" config -q > "$work/compose-error" 2>&1; then
            fail 'compose принял отсутствующий DEPLOY_DB_URL'
        fi
        grep -Fq 'DEPLOY_DB_URL' "$work/compose-error" || fail 'нет сообщения об отсутствующем DEPLOY_DB_URL'
        init_env
        grep -Fq "//interview:$password@postgres:5432/interview_db" "$work/.env" || fail 'новый URL не использует существующие реквизиты'
        grep -Fxq 'POSTGRES_USER=interview' "$work/.env" || fail 'init изменил пользователя'
        grep -Fxq 'POSTGRES_DB=interview_db' "$work/.env" || fail 'init изменил имя БД'
        ;;
    missing_credentials)
        init_env
        password="$(sed -n 's/^POSTGRES_PASSWORD=//p' "$work/.env")"
        sed -i '/^DEPLOY_DB_URL=/d;/^POSTGRES_USER=/d; /^POSTGRES_DB=/d' "$work/.env"
        init_env
        grep -Fq "//app:$password@postgres:5432/app" "$work/.env" || fail 'новый URL не использует реквизиты из примера'
        grep -Fxq 'POSTGRES_USER=app' "$work/.env" || fail 'init не восстановил пользователя из примера'
        grep -Fxq 'POSTGRES_DB=app' "$work/.env" || fail 'init не восстановил имя БД из примера'
        ;;
    password_slash|password_ampersand|password_backslash|password_at|password_colon)
        case "$3" in
            password_slash) password='ab/cd'; encoded_password='ab%2Fcd' ;;
            password_ampersand) password='ab&cd'; encoded_password='ab%26cd' ;;
            password_backslash) password='ab\cd'; encoded_password='ab%5Ccd' ;;
            password_at) password='ab@cd'; encoded_password='ab%40cd' ;;
            password_colon) password='ab:cd'; encoded_password='ab%3Acd' ;;
        esac
        init_env
        sed -i '/^DEPLOY_DB_URL=/d;/^POSTGRES_PASSWORD=/d' "$work/.env"
        printf 'POSTGRES_PASSWORD=%s\n' "$password" >> "$work/.env"
        init_env
        expected_url="DEPLOY_DB_URL=postgresql://app:$encoded_password@postgres:5432/app"
        grep -Fxq "$expected_url" "$work/.env" || fail 'пароль в URL не закодирован'
        COMPOSE_ENV_FILE="$work/.env" docker compose -f "$deploy_dir/compose.yml" --env-file "$work/.env" config --format json > "$work/config.json"
        jq -e --arg url "${expected_url#*=}" '.services.app.environment.DB_URL == $url' "$work/config.json" > /dev/null || fail 'compose изменил закодированный пароль'
        grep -Fxq "POSTGRES_PASSWORD=$password" "$work/.env" || fail 'init изменил существующий пароль'
        sed -i '/^POSTGRES_HOST_PORT=/d' "$work/.env"
        init_env
        grep -Fxq "$expected_url" "$work/.env" || fail 'дополнение порта изменило URL'
        grep -Fxq "POSTGRES_PASSWORD=$password" "$work/.env" || fail 'дополнение порта изменило пароль'
        ;;
    existing_atomic_failure)
        init_env
        sed -i '/^POSTGRES_HOST_PORT=/d' "$work/.env"
        checksum="$(sha256sum "$work/.env")"
        if PATH="$work/bin:$PATH" DEPLOY_TEST_WRITE=fail init_env; then
            fail 'обновление скрыло ошибку записи'
        fi
        [ "$(sha256sum "$work/.env")" = "$checksum" ] || fail 'ошибка обновления изменила .env'
        ;;
    atomic_failure)
        if PATH="$work/bin:$PATH" DEPLOY_TEST_WRITE=fail init_env; then
            fail 'init скрыл ошибку записи'
        fi
        [ ! -e "$work/.env" ] || fail 'ошибка записи оставила частичный .env'
        ;;
    concurrent_existing)
        PATH="$work/bin:$PATH" DEPLOY_TEST_WRITE=race init_env
        [ "$(< "$work/.env")" = existing-secret ] || fail 'init перезаписал параллельно созданный .env'
        ;;
    request_deadlines)
        PATH="$work/bin:$PATH" APP_HOST_PORT=23456 bash "$deploy_dir/scripts/smoke.sh"
        ;;
    readiness_deadline)
        DEPLOY_TEST_REQUIRE_WAIT=1 smoke
        [ ! -e "$work/running" ] || fail 'smoke не очистил контейнеры'
        ;;
    image_cleanup)
        smoke
        [ "$(wc -l < "$work/image-actions")" -eq 2 ] || fail 'smoke не удалил оба образа'
        grep -Eq '^image rm .+-smoke-[[:xdigit:]]{12}:local$' "$work/image-actions" || fail 'smoke не удалил свой образ приложения'
        grep -Eq '^image rm .+-smoke-backend-[[:xdigit:]]{12}:local$' "$work/image-actions" || fail 'smoke не удалил свой образ бэкенда'
        ;;
    build_failure)
        if DEPLOY_TEST_BUILD_STATUS=43 smoke > "$work/smoke.log" 2>&1; then
            fail 'smoke скрыл ошибку сборки'
        fi
        grep -Fq 'Error 43' "$work/smoke.log" || { cat "$work/smoke.log"; fail 'код ошибки сборки потерян'; }
        [ "$(wc -l < "$work/image-actions")" -eq 2 ] || fail 'smoke не удалил образы после ошибки сборки'
        [ ! -e "$work/running" ] || fail 'smoke запустил контейнеры после ошибки сборки'
        ;;
    cleanup_failure)
        if DEPLOY_TEST_DOWN_STATUS=74 smoke > "$work/smoke.log" 2>&1; then
            fail 'smoke завершился успешно после ошибки очистки'
        fi
        grep -Fq 'deploy-smoke: ошибка очистки (код 74)' "$work/smoke.log" || { cat "$work/smoke.log"; fail 'нет сообщения об ошибке очистки'; }
        grep -Fq 'Error 74' "$work/smoke.log" || { cat "$work/smoke.log"; fail 'код ошибки очистки потерян'; }
        ;;
    original_failure)
        if DEPLOY_TEST_UP_STATUS=42 DEPLOY_TEST_DOWN_STATUS=74 smoke > "$work/smoke.log" 2>&1; then
            fail 'smoke скрыл исходную ошибку'
        fi
        grep -Fq 'deploy-smoke: ошибка очистки (код 74)' "$work/smoke.log" || { cat "$work/smoke.log"; fail 'нет дополнительной ошибки очистки'; }
        grep -Fq 'Error 42' "$work/smoke.log" || { cat "$work/smoke.log"; fail 'код исходной ошибки потерян'; }
        ;;
    all)
        failed=0
        for scenario in compose_config compose_encoded_password permissions existing missing_keys missing_url missing_credentials password_slash password_ampersand password_backslash password_at password_colon existing_atomic_failure atomic_failure concurrent_existing request_deadlines readiness_deadline image_cleanup build_failure cleanup_failure original_failure; do
            if bash "$script" "$deploy_dir" "$backend" "$scenario"; then
                printf 'deploy-test: %s OK\n' "$scenario"
            else
                printf 'deploy-test: %s FAIL\n' "$scenario" >&2
                failed=1
            fi
        done
        exit "$failed"
        ;;
    *) fail "неизвестный сценарий: $3" ;;
esac
