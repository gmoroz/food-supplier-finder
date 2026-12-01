#!/usr/bin/env bash
# Проверки серверной выкладки с подменой Docker и HTTP-клиента.
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
server_script="$script_dir/server_deploy.sh"

fail() {
    printf 'test_server_deploy: %s\n' "$*" >&2
    exit 1
}

run_test() {
    local scenario="$1"
    local work
    work="$(mktemp -d)"
    trap 'rm -rf -- "$work"' RETURN

    mkdir -p "$work/deploy/scripts" "$work/bin"
    cp -- "$server_script" "$work/deploy/scripts/server_deploy.sh"
    printf 'compose for test\n' > "$work/deploy/compose.yml"
    : > "$work/deploy/.env"

    cat > "$work/bin/docker" <<'FAKE_DOCKER'
#!/usr/bin/env bash
set -euo pipefail
printf 'docker %s IMAGE=%s\n' "$*" "${DEPLOY_IMAGE:-}" >> "$DEPLOY_TEST_LOG"

if [ "$1" = compose ]; then
    operation=''
    for argument in "$@"; do
        case "$argument" in
            up|ps|logs|stop) operation="$argument"; break ;;
        esac
    done
    case "$operation" in
        up)
            if [ "${DEPLOY_TEST_FAIL_IMAGE:-}" = "${DEPLOY_IMAGE:-}" ]; then
                exit 42
            fi
            ;;
        ps)
            printf 'test-container\n'
            ;;
        logs)
            printf 'application log tail\n'
            ;;
        stop)
            ;;
        *)
            exit 90
            ;;
    esac
    exit 0
fi

case "$1" in
    load)
        cat >/dev/null
        printf 'Loaded image: %s\n' "${DEPLOY_TEST_IMAGE:?}"
        ;;
    inspect)
        printf '23456\n'
        ;;
    image)
        case "$2" in
            inspect)
                [ "${!#}" = "${DEPLOY_TEST_IMAGE:?}" ]
                ;;
            ls)
                printf '%s\n' \
                    "food-supplier-finder-deploy:${DEPLOY_TEST_SHA:?}" \
                    'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' \
                    'food-supplier-finder-deploy:cccccccccccccccccccccccccccccccccccccccc'
                ;;
            rm)
                printf 'removed %s\n' "${!#}" >> "$DEPLOY_TEST_REMOVED"
                ;;
            *)
                exit 91
                ;;
        esac
        ;;
    *)
        exit 92
        ;;
esac
FAKE_DOCKER

    cat > "$work/bin/curl" <<'FAKE_CURL'
#!/usr/bin/env bash
set -euo pipefail
printf 'curl %s\n' "$*" >> "$DEPLOY_TEST_LOG"
if [ "${DEPLOY_TEST_CURL_FAIL:-0}" = 1 ]; then
    exit 22
fi
FAKE_CURL

    chmod +x "$work/bin/docker" "$work/bin/curl"
    export DEPLOY_TEST_LOG="$work/commands.log"
    export DEPLOY_TEST_REMOVED="$work/removed.log"
    export DEPLOY_TEST_SHA='aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
    export DEPLOY_TEST_IMAGE="food-supplier-finder-deploy:$DEPLOY_TEST_SHA"
    export PATH="$work/bin:$PATH"
    export DEPLOY_TEST_SERVER_DIR="$work/deploy"
    export DEPLOY_TEST_SCRIPT="$work/deploy/scripts/server_deploy.sh"
    DEPLOY_TEST_COMMAND="deploy $DEPLOY_TEST_SHA $(sha256sum "$work/deploy/compose.yml" | cut -d' ' -f1)"
    export DEPLOY_TEST_COMMAND

    case "$scenario" in
        invalid_commands)
            for command in '' 'shell' "deploy $DEPLOY_TEST_SHA" "deploy $DEPLOY_TEST_SHA $(sha256sum "$work/deploy/compose.yml" | cut -d' ' -f1) extra"; do
                printf 'must not be read\n' > "$work/input"
                exec 8<"$work/input"
                if SSH_ORIGINAL_COMMAND="$command" "$DEPLOY_TEST_SCRIPT" <&8; then
                    fail "команда принята: <$command>"
                fi
                IFS= read -r remaining <&8 || fail 'stdin прочитан при отказе'
                [ "$remaining" = 'must not be read' ] || fail 'stdin изменён при отказе'
                exec 8<&-
            done
            [ ! -s "$DEPLOY_TEST_LOG" ] || fail 'Docker вызван для некорректной команды'
            ;;
        compose_hash)
            if printf archive | SSH_ORIGINAL_COMMAND="deploy $DEPLOY_TEST_SHA $(printf '%064d' 0)" "$DEPLOY_TEST_SCRIPT" >"$work/output" 2>&1; then
                fail 'расхождение хеша принято'
            fi
            grep -Fq 'compose.yml на сервере нужно обновить' "$work/output" || fail 'нет сообщения об обновлении compose.yml'
            [ ! -s "$DEPLOY_TEST_LOG" ] || fail 'Docker вызван при расхождении хеша'
            ;;
        success)
            printf '%s\n' 'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' > "$work/deploy/.current-image"
            printf archive | SSH_ORIGINAL_COMMAND="$DEPLOY_TEST_COMMAND" "$DEPLOY_TEST_SCRIPT" >"$work/output" 2>&1 || { cat "$work/output"; fail 'успешная выкладка завершилась ошибкой'; }
            [ "$(< "$work/deploy/.current-image")" = "$DEPLOY_TEST_IMAGE" ] || fail 'новый образ не записан текущим'
            mapfile -t calls < "$DEPLOY_TEST_LOG"
            [[ ${calls[0]} = 'docker load '* ]] || fail 'сначала должен загружаться архив'
            [[ ${calls[1]} = 'docker image inspect '* ]] || fail 'после загрузки нужен inspect образа'
            [[ ${calls[2]} = *' up -d --wait --wait-timeout 420 '* ]] || fail 'затем должен запускаться compose с ожиданием'
            [[ ${calls[3]} = *' ps -q app '* ]] || fail 'после запуска нужен контейнер приложения'
            [[ ${calls[4]} = 'docker inspect '* ]] || fail 'после запуска нужен порт контейнера'
            [[ ${calls[5]} = 'curl '*'/health' ]] || fail 'проверка HTTP должна следовать за запуском'
            grep -Fq "removed food-supplier-finder-deploy:cccccccccccccccccccccccccccccccccccccccc" "$DEPLOY_TEST_REMOVED" || fail 'старый образ не удалён'
            ! grep -Fq 'removed food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' "$DEPLOY_TEST_REMOVED" || fail 'предыдущий образ удалён'
            ;;
        rollback)
            printf '%s\n' 'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' > "$work/deploy/.current-image"
            export DEPLOY_TEST_FAIL_IMAGE="$DEPLOY_TEST_IMAGE"
            if printf archive | SSH_ORIGINAL_COMMAND="$DEPLOY_TEST_COMMAND" "$DEPLOY_TEST_SCRIPT" >"$work/output" 2>&1; then
                fail 'выкладка с ошибкой нового образа завершилась успешно'
            fi
            [ "$(< "$work/deploy/.current-image")" = 'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' ] || fail 'состояние изменилось при откате'
            grep -Fq 'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' "$DEPLOY_TEST_LOG" || fail 'предыдущий образ не поднят'
            grep -Fq 'application log tail' "$work/output" || fail 'хвост логов не напечатан'
            ! grep -Fq ' stop app ' "$DEPLOY_TEST_LOG" || fail 'приложение остановлено после успешного отката'
            ;;
        first_failure)
            export DEPLOY_TEST_FAIL_IMAGE="$DEPLOY_TEST_IMAGE"
            if printf archive | SSH_ORIGINAL_COMMAND="$DEPLOY_TEST_COMMAND" "$DEPLOY_TEST_SCRIPT" >"$work/output" 2>&1; then
                fail 'первая неудачная выкладка завершилась успешно'
            fi
            ! grep -Fq 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' "$DEPLOY_TEST_LOG" || fail 'отсутствующий предыдущий образ поднят'
            [ ! -e "$work/deploy/.current-image" ] || fail 'состояние создано после первой неудачи'
            grep -Fq ' stop app ' "$DEPLOY_TEST_LOG" || fail 'приложение без рабочей версии не остановлено'
            ;;
        health_rollback)
            printf '%s\n' 'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' > "$work/deploy/.current-image"
            export DEPLOY_TEST_CURL_FAIL=1
            if printf archive | SSH_ORIGINAL_COMMAND="$DEPLOY_TEST_COMMAND" "$DEPLOY_TEST_SCRIPT" >"$work/output" 2>&1; then
                fail 'ошибка /health не привела к откату'
            fi
            [ "$(< "$work/deploy/.current-image")" = 'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' ] || fail 'состояние изменилось после ошибки /health'
            grep -Fq 'food-supplier-finder-deploy:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' "$DEPLOY_TEST_LOG" || fail 'откат после ошибки /health не выполнен'
            ;;
        lock)
            lock_file="$work/deploy/.deploy.lock"
            exec 9>"$lock_file"
            flock -n 9
            if printf archive | SSH_ORIGINAL_COMMAND="$DEPLOY_TEST_COMMAND" "$DEPLOY_TEST_SCRIPT" >"$work/output" 2>&1; then
                fail 'второй запуск принят при занятой блокировке'
            fi
            flock -u 9
            exec 9>&-
            grep -Fqi 'выкладка уже выполняется' "$work/output" || fail 'нет сообщения о занятой блокировке'
            [ ! -s "$DEPLOY_TEST_LOG" ] || fail 'Docker вызван при занятой блокировке'
            ;;
        *)
            fail "неизвестный сценарий: $scenario"
            ;;
    esac

    printf 'test_server_deploy: %s OK\n' "$scenario"
}

case "${1:-all}" in
    all)
        failed=0
        for scenario in invalid_commands compose_hash success rollback first_failure health_rollback lock; do
            if ! bash "$0" "$scenario"; then
                failed=1
            fi
        done
        exit "$failed"
        ;;
    *)
        run_test "$1"
        ;;
esac
