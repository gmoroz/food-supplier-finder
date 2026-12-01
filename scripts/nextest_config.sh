# Дефолт .config/nextest.toml и миграция stock wall-таймаутов на живые часы.
# Подключается из sync_rust_workspace.sh. Сам по себе не запускается.
# sync_nextest не перезаписывает уже лежащий файл: старый stock
# (slow-timeout 10s×3 и global-timeout 150s) меняется здесь, локальные строки остаются.

# 30 с живого времени на тест, затем SIGTERM и через 10 с SIGKILL (grace nextest).
LOAD_AWARE_TEST_COMMAND='scripts/load-aware-timeout --foreground -k 10s 30s'

write_load_aware_script_table() {
    cat <<EOF
[scripts.wrapper.load-aware]
command = { command-line = "${LOAD_AWARE_TEST_COMMAND}", relative-to = "workspace-root" }
EOF
}

write_load_aware_profile_scripts() {
    cat <<'EOF'
[[profile.default.scripts]]
filter = 'all()'
run-wrapper = "load-aware"
EOF
}

# Дефолт для нового workspace. fail-fast = false и nextest-version взяты из rust-tui:
# у nextest fail-fast по умолчанию true, а минимум версии совпадает с пином cargo-nextest.
write_default_nextest() {
    mkdir -p .config
    {
        printf '%s\n\n' 'nextest-version = "0.9.146"'
        printf '%s\n\n' 'experimental = ["wrapper-scripts"]'
        write_load_aware_script_table
        cat <<'EOF'

[profile.default]
retries = 0
fail-fast = false
# Бюджет владельца 2–3 мин на полный прогон: не разгонять на все ядра.
test-threads = 4
# Wall slow-timeout и global-timeout не ставятся: под чужой нагрузкой они убивают живой тест.
# Убивает обёртка load-aware (30 с на тест). 150 с на прогон — scripts/load-aware-nextest.

EOF
        write_load_aware_profile_scripts
        printf '\n'
    } > "$ROOT_NEXTEST"
}

write_migration_header() {
    local file="$1"

    if ! grep -F -q 'experimental = ["wrapper-scripts"]' "$file"; then
        printf '%s\n\n' 'experimental = ["wrapper-scripts"]'
    fi
    write_load_aware_script_table
    printf '\n'
}

# Меняет только stock-строки wall-таймаутов. Уже мигрированный файл и чужой текст не трогает.
migrate_nextest_timeouts() {
    local file="$1" temporary="" line inserted=0

    [[ -f "$file" ]] || return 0
    grep -F -q 'run-wrapper = "load-aware"' "$file" && return 0
    grep -F -q 'slow-timeout = { period = "10s", terminate-after = 3 }' "$file" || return 0
    grep -F -q 'global-timeout = "150s"' "$file" || return 0

    temporary="$(mktemp)"
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            'slow-timeout = { period = "10s", terminate-after = 3 }'|'global-timeout = "150s"')
                continue
                ;;
        esac
        if (( inserted == 0 )) && [[ "$line" == \[* ]]; then
            write_migration_header "$file" >> "$temporary"
            inserted=1
        fi
        printf '%s\n' "$line" >> "$temporary"
    done < "$file"
    if (( inserted == 0 )); then
        write_migration_header "$file" >> "$temporary"
    fi
    printf '\n' >> "$temporary"
    write_load_aware_profile_scripts >> "$temporary"
    printf '\n' >> "$temporary"
    mv "$temporary" "$file"
}
