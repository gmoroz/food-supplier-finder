#!/usr/bin/env bash
set -euo pipefail

# Git-зависимости членов workspace загружает системный git с его SSH-ключами: встроенный в Cargo
# git ходит только через ssh-agent и приватный репозиторий без ключа в агенте не читает.
export CARGO_NET_GIT_FETCH_WITH_CLI=true

readonly ROOT_MANIFEST="Cargo.toml"
readonly ROOT_LOCK="Cargo.lock"
readonly ROOT_NEXTEST=".config/nextest.toml"
# shellcheck source=nextest_config.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/nextest_config.sh"

declare -a workspace_members=()
declare -a member_locks=()
declare -a member_nextest=()
declare -a present_nextest=()
declare -a lock_seeds=()
declare -a release_tui_members=()
declare -a workspace_excludes=()
declare -a workspace_package_fields=(version edition rust-version license publish)
temporary_manifest=""
temporary_lock=""

cleanup() {
    [ -z "$temporary_manifest" ] || rm -f "$temporary_manifest"
    [ -z "$temporary_lock" ] || rm -f "$temporary_lock"
}

trap cleanup EXIT

fail() {
    printf 'sync-rust-workspace: %s\n' "$1" >&2
    exit 1
}

read_answer() {
    local answers_file="$1"
    local key="$2"

    sed -n "s/^${key}:[[:space:]]*//p" "$answers_file" | head -n 1 | tr -d '\r"'
}

validate_relative_directory() {
    local directory="$1"

    case "$directory" in
        "" | /* | . | .. | ../* | */.. | */../* | *'//'*)
            fail "некорректный относительный каталог: ${directory}"
            ;;
    esac

    case "$directory" in
        *$'\n'* | *$'\r'* | *'"'* | *'\\'*)
            fail "каталог содержит недопустимый символ: ${directory}"
            ;;
    esac
}

append_unique() {
    local value="$1"
    local existing

    for existing in "${workspace_members[@]}"; do
        [ "$existing" = "$value" ] && return
    done
    workspace_members+=("$value")
}

append_member() {
    local member="$1"

    validate_relative_directory "$member"
    [ -f "$member/Cargo.toml" ] || fail "не найден Cargo.toml члена workspace: ${member}"
    append_unique "$member"
    append_nextest "$member/.config/nextest.toml"
}

append_nextest() {
    local path="$1"
    local existing

    for existing in "${member_nextest[@]}"; do
        [ "$existing" = "$path" ] && return
    done
    member_nextest+=("$path")
}

append_member_from_answer() {
    local answers_file="$1"
    local key="$2"
    local member

    member="$(read_answer "$answers_file" "$key")"
    [ -n "$member" ] || fail "в ${answers_file} нет ответа ${key}"
    append_member "$member"
    member_locks+=("$member/Cargo.lock")
}

collect_workspace_members() {
    local answers_file
    local layer
    local member
    local godot_directory

    shopt -s nullglob
    for answers_file in .copier-answers-*.yml; do
        layer="$(read_answer "$answers_file" layer)"
        case "$layer" in
            rust-cli)
                append_member_from_answer "$answers_file" rust_cli_dir
                ;;
            rust-api)
                append_member_from_answer "$answers_file" rust_api_dir
                ;;
            rust-service)
                append_member_from_answer "$answers_file" rust_service_dir
                ;;
            rust-tui)
                member="$(read_answer "$answers_file" rust_tui_dir)"
                [ -n "$member" ] || fail "в ${answers_file} нет ответа rust_tui_dir"
                append_member "$member"
                member_locks+=("$member/Cargo.lock")
                release_tui_members+=("$member")
                ;;
            pyo3-ext)
                append_member_from_answer "$answers_file" pyo3_ext_dir
                ;;
            godot-rust)
                godot_directory="$(read_answer "$answers_file" godot_rust_dir)"
                [ -n "$godot_directory" ] || fail "в ${answers_file} нет ответа godot_rust_dir"
                validate_relative_directory "$godot_directory"
                # До обновления godot-rust использует вложенный workspace. Он исчезнет при
                # обновлении его кубика; до этого не включаем два workspace в один.
                if [ -f "$godot_directory/rust/Cargo.toml" ]; then
                    continue
                fi
                append_member "$godot_directory/rust/rules"
                append_member "$godot_directory/rust/bridge"
                member_locks+=("$godot_directory/rust/Cargo.lock")
                # Старый шаблон клал nextest рядом с каталогом rust, а не в rules/bridge.
                append_nextest "$godot_directory/rust/.config/nextest.toml"
                ;;
        esac
        case "$layer" in
            rust-cli | rust-api | rust-tui | rust-service | pyo3-ext | godot-rust)
                lock_seeds+=("scripts/rust-lock-seeds/$layer.lock")
                ;;
        esac
    done
}

has_workspace_registration() {
    local makefile

    shopt -s nullglob
    for makefile in mk/*.mk; do
        grep -qE '^RUST_WORKSPACE_MEMBERS[[:space:]]*\+=' "$makefile" && return
    done
    return 1
}

# Каталоги со своим workspace внутри корня проекта (crate из submodule, отдельный sidecar):
# path-зависимость из корня Cargo иначе делает членом корневого workspace. Список читается из
# mk/, а не из make: migration copier update вызывает скрипт без make-переменных.
collect_workspace_excludes() {
    local makefile
    local line
    local directory
    local existing
    local -a directories

    shopt -s nullglob
    for makefile in mk/*.mk; do
        while IFS= read -r line; do
            read -ra directories <<< "$line"
            for directory in "${directories[@]}"; do
                validate_relative_directory "$directory"
                for existing in "${workspace_excludes[@]}"; do
                    [ "$existing" = "$directory" ] && continue 2
                done
                workspace_excludes+=("$directory")
            done
        done < <(sed -nE 's/^RUST_WORKSPACE_EXCLUDE[[:space:]]*[+:]?=[[:space:]]*//p' "$makefile")
    done
}

read_package_name() {
    local manifest="$1"

    sed -nE 's/^name[[:space:]]*=[[:space:]]*"([^"]*)"$/\1/p' "$manifest" | head -n 1
}

workspace_package_field_is_inherited() {
    local field="$1"
    local member
    local pattern="^${field}([[:space:]]*\\.workspace[[:space:]]*=[[:space:]]*true|[[:space:]]*=[[:space:]]*\\{[[:space:]]*workspace[[:space:]]*=[[:space:]]*true[[:space:]]*\\})[[:space:]]*$"

    for member in "${workspace_members[@]}"; do
        grep -qE "$pattern" "$member/Cargo.toml" && return
    done
    return 1
}

write_workspace_package() {
    local field
    local has_inherited_field=false

    for field in "${workspace_package_fields[@]}"; do
        if workspace_package_field_is_inherited "$field"; then
            has_inherited_field=true
            break
        fi
    done
    [ "$has_inherited_field" = true ] || return 0

    printf '\n[workspace.package]\n'
    for field in "${workspace_package_fields[@]}"; do
        workspace_package_field_is_inherited "$field" || continue
        case "$field" in
            version)
                printf '%s\n' 'version = "0.1.0"'
                ;;
            edition)
                printf '%s\n' 'edition = "2024"'
                ;;
            rust-version)
                printf '%s\n' 'rust-version = "1.98"'
                ;;
            license)
                printf '%s\n' 'license = "MIT"'
                ;;
            publish)
                printf '%s\n' 'publish = false'
                ;;
        esac
    done
}

write_manifest() {
    local output_file="$1"
    local member
    local package_name

    {
        cat <<'EOF'
# Этот файл создаёт scripts/sync_rust_workspace.sh.
[workspace]
members = [
EOF
        for member in "${workspace_members[@]}"; do
            printf '    "%s",\n' "$member"
        done
        printf ']\n'
        if [ "${#workspace_excludes[@]}" -gt 0 ]; then
            printf 'exclude = [\n'
            for member in "${workspace_excludes[@]}"; do
                printf '    "%s",\n' "$member"
            done
            printf ']\n'
        fi
        cat <<'EOF'
resolver = "3"
EOF
        write_workspace_package
        cat <<'EOF'

[workspace.lints.clippy]
pedantic = { level = "warn", priority = -1 }
unwrap_used = "deny"
expect_used = "deny"
dbg_macro = "deny"
print_stdout = "deny"
print_stderr = "deny"
panic = "deny"
todo = "deny"
unimplemented = "deny"

[profile.dev]
debug = "line-tables-only"

[profile.dev.package."*"]
debug = false

[profile.test]
debug = "line-tables-only"

[profile.test.package."*"]
debug = false
EOF
        for member in "${release_tui_members[@]}"; do
            package_name="$(read_package_name "$member/Cargo.toml")"
            [ -n "$package_name" ] || fail "не найдено имя пакета TUI: $member/Cargo.toml"
            cat <<EOF

[profile.release.package."$package_name"]
codegen-units = 1
opt-level = "s"
strip = true
EOF
        done
    } > "$output_file"
}

collect_present_nextest() {
    local path

    present_nextest=()
    for path in "${member_nextest[@]}"; do
        [ -f "$path" ] || continue
        present_nextest+=("$path")
    done
}

nextest_files_match() {
    local baseline="$1"
    local path

    shift
    for path in "$@"; do
        cmp -s "$baseline" "$path" || fail "конфиги nextest различаются: ${baseline} и ${path}"
    done
}

remove_member_nextest() {
    local path="$1"
    local directory

    rm -f -- "$path"
    directory="$(dirname -- "$path")"
    rmdir -- "$directory" 2>/dev/null || true
}

sync_nextest() {
    local path

    collect_present_nextest
    if [ -f "$ROOT_NEXTEST" ]; then
        if [ "${#present_nextest[@]}" -eq 0 ]; then
            migrate_nextest_timeouts "$ROOT_NEXTEST"
            return
        fi
        nextest_files_match "$ROOT_NEXTEST" "${present_nextest[@]}"
        for path in "${present_nextest[@]}"; do
            remove_member_nextest "$path"
        done
        migrate_nextest_timeouts "$ROOT_NEXTEST"
        return
    fi
    if [ "${#present_nextest[@]}" -eq 0 ]; then
        write_default_nextest
        return
    fi
    nextest_files_match "${present_nextest[0]}" "${present_nextest[@]:1}"
    mkdir -p .config
    mv -- "${present_nextest[0]}" "$ROOT_NEXTEST"
    for path in "${present_nextest[@]}"; do
        remove_member_nextest "$path"
    done
    migrate_nextest_timeouts "$ROOT_NEXTEST"
}

check_nextest() {
    collect_present_nextest
    if [ "${#present_nextest[@]}" -gt 0 ]; then
        fail "лишний конфиг nextest члена workspace: ${present_nextest[*]}"
    fi
    [ -f "$ROOT_NEXTEST" ] || fail "не найден ${ROOT_NEXTEST}"
}

check_workspace() {
    local member
    local root_directory

    root_directory="$(pwd -P)"
    temporary_manifest="$(mktemp "${TMPDIR:-/tmp}/scaffold-cargo.XXXXXX")"
    write_manifest "$temporary_manifest"
    cmp -s "$temporary_manifest" "$ROOT_MANIFEST" || fail "${ROOT_MANIFEST} не соответствует Rust-кубикам"
    [ -f "$ROOT_LOCK" ] || fail "не найден ${ROOT_LOCK}"
    for member in "${member_locks[@]}"; do
        [ ! -f "$member" ] || fail "лишний lock-файл члена workspace: ${member}"
    done
    check_nextest
    (
        cd "${workspace_members[0]}"
        cargo metadata --locked --format-version 1 --no-deps --manifest-path "$root_directory/$ROOT_MANIFEST" >/dev/null
    )
}

merge_lock_seeds() {
    local seed
    local -a locks=()

    [ ! -f "$ROOT_LOCK" ] || locks+=("$ROOT_LOCK")
    for seed in "${lock_seeds[@]}"; do
        [ -f "$seed" ] || fail "не найден lock-seed: $seed"
        locks+=("$seed")
    done
    temporary_lock="$(mktemp "${TMPDIR:-/tmp}/scaffold-lock.XXXXXX")"
    awk -f scripts/merge_rust_locks.awk "${locks[@]}" writing=1 "${locks[@]}" > "$temporary_lock"
    mv "$temporary_lock" "$ROOT_LOCK"
    temporary_lock=""
}

sync_workspace() {
    local root_directory
    local member_lock

    root_directory="$(pwd -P)"
    temporary_manifest="$(mktemp "${TMPDIR:-/tmp}/scaffold-cargo.XXXXXX")"
    write_manifest "$temporary_manifest"
    if [ -f "$ROOT_MANIFEST" ] && cmp -s "$temporary_manifest" "$ROOT_MANIFEST"; then
        rm -f "$temporary_manifest"
        temporary_manifest=""
    else
        mv "$temporary_manifest" "$ROOT_MANIFEST"
        temporary_manifest=""
    fi
    if [ ! -f "$ROOT_LOCK" ]; then
        for member_lock in "${member_locks[@]}"; do
            if [ -f "$member_lock" ]; then
                # При переходе на root workspace Cargo должен начать с lock первого члена,
                # чтобы не разрешать заново уже закреплённые зависимости; остальные члены
                # Cargo доразрешит при чтении manifest.
                cp -- "$member_lock" "$ROOT_LOCK"
                break
            fi
        done
    fi
    merge_lock_seeds
    (
        cd "${workspace_members[0]}"
        cargo metadata --format-version 1 --manifest-path "$root_directory/$ROOT_MANIFEST" >/dev/null
    )
    for member in "${member_locks[@]}"; do
        rm -f "$member"
    done
    sync_nextest
}

main() {
    local member_lock

    [ "$#" -le 1 ] || fail "ожидается необязательный аргумент --check"
    case "${1:-}" in
        "" | --check)
            ;;
        *)
            fail "неизвестный аргумент: $1"
            ;;
    esac

    collect_workspace_members
    [ "${#workspace_members[@]}" -gt 0 ] || exit 0
    collect_workspace_excludes
    if ! has_workspace_registration; then
        # Старый Rust-проект ещё не регистрирует workspace, но его lock уже нужно
        # перенести в корень до обновления Rust-кубика, которое удалит lock члена.
        for member_lock in "${member_locks[@]}"; do
            if [ -f "$member_lock" ]; then
                [ "${1:-}" = --check ] || sync_workspace
                exit 0
            fi
        done
        exit 0
    fi

    if [ "${1:-}" = --check ]; then
        check_workspace
    else
        sync_workspace
    fi
}

main "$@"
