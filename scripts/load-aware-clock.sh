# Живые часы cgroup v2. Подключается через source, сама не запускается.
# Ожидание своей cgroup — формула контракта load-aware-cpu-wait.json; на его векторах шаблон
# сверяет эту реализацию с load-aware-timeouts.js и load_aware_pytest_timeout.py.
# Чужие cgroup не учитываются:
# timeout и команда делят cgroup scope. Нет источника — выход 125, отката на wall нет.
# Результат функций — глобальные LOAD_AWARE_*: command substitution съел бы exit.

load_aware_die() {
    printf 'load-aware: %s\n' "$1" >&2
    exit 125
}

load_aware_cgroup_dir() {
    local line path

    if [[ ! -r /proc/self/cgroup ]]; then
        load_aware_die "Тесты требуют cgroup v2: не читается /proc/self/cgroup."
    fi
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            0::/*)
                path="${line#0::}"
                LOAD_AWARE_CGROUP_DIR="/sys/fs/cgroup${path}"
                return 0
                ;;
        esac
    done < /proc/self/cgroup
    load_aware_die "Тесты требуют cgroup v2: в /proc/self/cgroup нет строки 0::/путь."
}

load_aware_read_wall_usec() {
    local up seconds fraction

    if [[ ! -r /proc/uptime ]]; then
        load_aware_die "Тесты требуют монотонные часы /proc/uptime."
    fi
    IFS=' ' read -r up _ < /proc/uptime || load_aware_die "Тесты требуют монотонные часы /proc/uptime."
    if [[ "$up" == *.* ]]; then
        seconds="${up%%.*}"
        fraction="${up#*.}"
    else
        seconds="$up"
        fraction="0"
    fi
    if [[ ! "$seconds" =~ ^[0-9]+$ ]]; then
        load_aware_die "Тесты требуют монотонные часы /proc/uptime, прочитано: ${up}."
    fi
    # /proc/uptime даёт доли секунды; дополняем до микросекунд.
    fraction="${fraction}000000"
    fraction="${fraction:0:6}"
    LOAD_AWARE_WALL_USEC="$(( seconds * 1000000 + 10#$fraction ))"
}

# Процесс в cgroup без CPU-контроллера считается в cfs_rq ближайшего предка с контроллером:
# квота предка throttle-ит и его. Общая cgroup предка учитывает и соседей, оценка ожидания
# верхняя, потолок wall - usage в load_aware_live_usec её ограничивает. Предка со счётчиком
# нет — квоты нет нигде, тесты не могут мерить ожидание CPU. Результат в LOAD_AWARE_ANCESTOR_THROTTLED.
load_aware_ancestor_throttled() {
    local directory="$LOAD_AWARE_CGROUP_DIR" stat_file line value

    while directory="${directory%/*}"; [[ "$directory" == /sys/fs/cgroup/* ]]; do
        stat_file="${directory}/cpu.stat"
        if [[ ! -r "$stat_file" ]]; then
            load_aware_die "Тесты требуют cpu.stat в cgroup v2 (${stat_file}). Проверь монтирование /sys/fs/cgroup."
        fi
        while IFS= read -r line || [[ -n "$line" ]]; do
            case "$line" in
                throttled_usec[[:space:]]*)
                    value="${line#throttled_usec}"
                    value="${value#"${value%%[![:space:]]*}"}"
                    if [[ "$value" =~ ^[0-9]+$ ]]; then
                        LOAD_AWARE_ANCESTOR_THROTTLED="$value"
                        return 0
                    fi
                    ;;
            esac
        done < "$stat_file"
    done
    load_aware_die "Тесты требуют счётчик throttled_usec в cgroup v2."
}

load_aware_read_snapshot() {
    local pressure_file stat_file line rest total="" throttled="" usage=""

    load_aware_cgroup_dir
    pressure_file="${LOAD_AWARE_CGROUP_DIR}/cpu.pressure"
    stat_file="${LOAD_AWARE_CGROUP_DIR}/cpu.stat"
    if [[ ! -r "$pressure_file" ]]; then
        load_aware_die "Тесты требуют PSI cpu.pressure в cgroup v2 (${pressure_file}). Проверь монтирование /sys/fs/cgroup."
    fi
    if [[ ! -r "$stat_file" ]]; then
        load_aware_die "Тесты требуют cpu.stat в cgroup v2 (${stat_file}). Проверь монтирование /sys/fs/cgroup."
    fi
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            some\ *total=*)
                rest="${line##*total=}"
                rest="${rest%%[^0-9]*}"
                if [[ "$rest" =~ ^[0-9]+$ ]]; then
                    total="$rest"
                fi
                ;;
        esac
    done < "$pressure_file"
    if [[ -z "$total" ]]; then
        load_aware_die "Тесты требуют счётчик some total в cgroup v2."
    fi
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            throttled_usec[[:space:]]*)
                throttled="${line#throttled_usec}"
                throttled="${throttled#"${throttled%%[![:space:]]*}"}"
                ;;
            usage_usec[[:space:]]*)
                usage="${line#usage_usec}"
                usage="${usage#"${usage%%[![:space:]]*}"}"
                ;;
        esac
    done < "$stat_file"
    if [[ ! "$throttled" =~ ^[0-9]+$ ]]; then
        load_aware_ancestor_throttled
        throttled="$LOAD_AWARE_ANCESTOR_THROTTLED"
    fi
    if [[ ! "$usage" =~ ^[0-9]+$ ]]; then
        load_aware_die "Тесты требуют счётчик usage_usec в cgroup v2."
    fi
    load_aware_read_wall_usec
    LOAD_AWARE_PRESSURE_USEC="$total"
    LOAD_AWARE_THROTTLED_USEC="$throttled"
    LOAD_AWARE_USAGE_USEC="$usage"
}

# Живые микросекунды по дельтам одной cgroup. Результат в LOAD_AWARE_ELAPSED.
# Аргументы: Δwall, Δsome, Δthrottled, Δusage, все в микросекундах.
# Ожидание и live — по контракту load-aware-cpu-wait.json.
load_aware_live_usec() {
    local wall_usec="$1" some_usec="$2" throttled_usec="$3" usage_usec="$4"
    local some throttled usage idle throttle_wait wait_delta

    if (( some_usec > 0 )); then
        some=$some_usec
    else
        some=0
    fi
    if (( throttled_usec > 0 )); then
        throttled=$throttled_usec
    else
        throttled=0
    fi
    if (( usage_usec > 0 )); then
        usage=$usage_usec
    else
        usage=0
    fi
    if (( wall_usec > usage )); then
        idle=$(( wall_usec - usage ))
    else
        idle=0
    fi
    if (( throttled < idle )); then
        throttle_wait=$throttled
    else
        throttle_wait=$idle
    fi
    if (( some > throttle_wait )); then
        wait_delta=$some
    else
        wait_delta=$throttle_wait
    fi
    if (( wall_usec > wait_delta )); then
        LOAD_AWARE_ELAPSED=$(( wall_usec - wait_delta ))
    else
        LOAD_AWARE_ELAPSED=0
    fi
}

load_aware_elapsed_usec() {
    local start_wall="$1" start_pressure="$2" start_throttled="$3" start_usage="$4"
    local end_wall end_pressure end_throttled end_usage
    local wall_delta pressure_delta throttled_delta usage_delta

    load_aware_read_snapshot
    end_wall="$LOAD_AWARE_WALL_USEC"
    end_pressure="$LOAD_AWARE_PRESSURE_USEC"
    end_throttled="$LOAD_AWARE_THROTTLED_USEC"
    end_usage="$LOAD_AWARE_USAGE_USEC"
    wall_delta=$(( end_wall - start_wall ))
    pressure_delta=$(( end_pressure - start_pressure ))
    throttled_delta=$(( end_throttled - start_throttled ))
    usage_delta=$(( end_usage - start_usage ))
    load_aware_live_usec "$wall_delta" "$pressure_delta" "$throttled_delta" "$usage_delta"
}

# DURATION как у GNU timeout: число с необязательной дробью и суффиксом s/m/h/d.
# Без суффикса — секунды. Результат в LOAD_AWARE_DURATION_USEC.
load_aware_duration_usec() {
    local raw="$1" number suffix whole fraction usec

    if [[ ! "$raw" =~ ^([0-9]+([.][0-9]+)?)([smhd]?)$ ]]; then
        load_aware_die "непонятная длительность: ${raw}."
    fi
    number="${BASH_REMATCH[1]}"
    suffix="${BASH_REMATCH[3]}"
    whole="${number%%.*}"
    if [[ "$number" == *.* ]]; then
        fraction="${number#*.}"
    else
        fraction="0"
    fi
    fraction="${fraction}000000"
    fraction="${fraction:0:6}"
    usec=$(( whole * 1000000 + 10#$fraction ))
    case "$suffix" in
        ""|s) ;;
        m) usec=$(( usec * 60 )) ;;
        h) usec=$(( usec * 3600 )) ;;
        d) usec=$(( usec * 86400 )) ;;
    esac
    LOAD_AWARE_DURATION_USEC="$usec"
}

# Повтор flock -n, пока живой бюджет в секундах не вышел. 0 — лок взят, 1 — нет.
load_aware_flock() {
    local seconds="$1" fd="$2"
    local budget start_wall start_pressure start_throttled start_usage

    load_aware_duration_usec "$seconds"
    budget="$LOAD_AWARE_DURATION_USEC"
    load_aware_read_snapshot
    start_wall="$LOAD_AWARE_WALL_USEC"
    start_pressure="$LOAD_AWARE_PRESSURE_USEC"
    start_throttled="$LOAD_AWARE_THROTTLED_USEC"
    start_usage="$LOAD_AWARE_USAGE_USEC"
    while true; do
        if flock -n "$fd"; then
            return 0
        fi
        load_aware_elapsed_usec "$start_wall" "$start_pressure" "$start_throttled" "$start_usage"
        if (( LOAD_AWARE_ELAPSED >= budget )); then
            return 1
        fi
        sleep 0.1
    done
}
