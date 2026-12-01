#!/usr/bin/env bash
# Общий кэш хранит отдельную установку каждого name@version; target содержит только ссылки проекта.
set -euo pipefail

cache_dir="${1:?каталог кэша Cargo-инструментов}"
bin_dir="${2:?каталог ссылок проекта}"
shift 2
mkdir -p "$cache_dir" "$bin_dir"

install_tool() {
    local package="$1"
    local tool_root="$cache_dir/$package"
    local executable lock_fd
    local -a options=()

    [[ "$package" =~ ^[a-zA-Z0-9_-]+@[0-9]+\.[0-9]+\.[0-9]+([-+][a-zA-Z0-9.-]+)?$ ]] || {
        printf 'cargo-tools: нужен name@version, получено %s\n' "$package" >&2
        return 1
    }
    mkdir -p "$tool_root"
    # Несколько проектов могут одновременно устанавливать одну версию.
    exec {lock_fd}>"$tool_root/install.lock"
    flock "$lock_fd"
    if [[ ! -f "$tool_root/installed" ]]; then
        case "$package" in
            sqlx-cli@*) options=(--no-default-features --features rustls,postgres) ;;
        esac
        env -u CARGO_TARGET_DIR cargo install --locked --root "$tool_root" "$package" "${options[@]}"
        touch "$tool_root/installed"
    fi
    for executable in "$tool_root"/bin/*; do
        [[ -x "$executable" ]] || {
            printf 'cargo-tools: повреждён кэш %s; удали %s и повтори make install\n' "$package" "$tool_root/installed" >&2
            return 1
        }
        ln -sfn "$executable" "$bin_dir/${executable##*/}"
    done
    printf 'cargo-tools: %s -> %s\n' "$package" "$tool_root/bin"
    exec {lock_fd}>&-
}

for package in "$@"; do
    install_tool "$package"
done
