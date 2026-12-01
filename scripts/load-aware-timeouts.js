/* global require, module */

const fs = require("node:fs");
const fsp = require("node:fs/promises");
const path = require("node:path");
const process = require("node:process");

const cgroupRoot = "/sys/fs/cgroup";
const throttledUsecPattern = /^throttled_usec\s+(\d+)$/m;
const realHrtime = process.hrtime.bigint.bind(process.hrtime);
const trackedCgroupDirectories = new Set();
const trackedCgroupProcesses = new Set();

function readCgroupDirectory(pid = process.pid) {
    return parseCgroupDirectory(readRequiredFile(`/proc/${String(pid)}/cgroup`, "cgroup v2"), pid);
}

async function readCgroupDirectoryAsync(pid = process.pid) {
    const contents = await readRequiredFileAsync(`/proc/${String(pid)}/cgroup`, "cgroup v2");
    return parseCgroupDirectory(contents, pid);
}

function trackCgroupProcess(pid) {
    readCgroupDirectory(pid);
    trackedCgroupProcesses.add(pid);
    return () => {
        trackedCgroupProcesses.delete(pid);
    };
}

function trackCgroupDirectory(directory) {
    trackedCgroupDirectories.add(directory);
    return () => {
        trackedCgroupDirectories.delete(directory);
    };
}

function readCounters(cgroupDirectories) {
    return {
        wallTime: realHrtime(),
        ...sumCounterGroups(readCounterGroups(cgroupDirectories, false)),
    };
}

function readLoadCounters() {
    // Путь текущего процесса перечитывается: collect scope может перенести его в другую cgroup.
    const currentDirectory = readCgroupDirectory();
    const currentCounters = readCounters([currentDirectory]);
    const foreignGroups = readCounterGroups(
        foreignCgroupDirectories().filter((directory) => directory !== currentDirectory),
        true,
    );
    return loadCounterSnapshot(currentCounters, foreignGroups);
}

async function readLoadCountersAsync() {
    const currentDirectory = await readCgroupDirectoryAsync();
    const currentCounters = await readCountersAsync([currentDirectory]);
    const foreignGroups = await readForeignCounterGroupsAsync(
        [...trackedCgroupDirectories].filter((directory) => directory !== currentDirectory),
    );
    return loadCounterSnapshot(currentCounters, foreignGroups);
}

function loadCounterSnapshot(currentCounters, foreignGroups) {
    const foreign = sumCounterGroups(foreignGroups);
    return {
        wallTime: currentCounters.wallTime,
        pressureUsec: currentCounters.pressureUsec + foreign.pressureUsec,
        throttledUsec: currentCounters.throttledUsec + foreign.throttledUsec,
        ownPressureUsec: currentCounters.pressureUsec,
        ownThrottledUsec: currentCounters.throttledUsec,
        ownUsageUsec: currentCounters.usageUsec,
        foreignGroups,
    };
}

function elapsedMilliseconds(start, end) {
    const wallElapsedUsec = (end.wallTime - start.wallTime) / 1_000n;
    let cpuWaitUsec = groupCpuWaitUsec(
        wallElapsedUsec,
        end.ownPressureUsec - start.ownPressureUsec,
        end.ownThrottledUsec - start.ownThrottledUsec,
        end.ownUsageUsec - start.ownUsageUsec,
    );
    // Сумма usage параллельных чужих cgroup может превысить wall: общий idle обнуляет
    // throttle. Ожидание — по каждой cgroup своим usage и throttled.
    for (const directory of Object.keys(end.foreignGroups)) {
        const startGroup = start.foreignGroups[directory];
        if (startGroup === undefined) {
            continue;
        }
        const endGroup = end.foreignGroups[directory];
        cpuWaitUsec += groupCpuWaitUsec(
            wallElapsedUsec,
            endGroup.pressureUsec - startGroup.pressureUsec,
            endGroup.throttledUsec - startGroup.throttledUsec,
            endGroup.usageUsec - startGroup.usageUsec,
        );
    }
    return Number(wallElapsedUsec > cpuWaitUsec ? wallElapsedUsec - cpuWaitUsec : 0n) / 1_000;
}

// Формула контракта load-aware-cpu-wait.json; на его векторах шаблон сверяет эту реализацию
// с load-aware-clock.sh и load_aware_pytest_timeout.py.
function groupCpuWaitUsec(wallUsec, someUsec, throttledUsec, usageUsec) {
    const some = someUsec > 0n ? someUsec : 0n;
    const throttled = throttledUsec > 0n ? throttledUsec : 0n;
    const usage = usageUsec > 0n ? usageUsec : 0n;
    const idleUsec = wallUsec > usage ? wallUsec - usage : 0n;
    const throttleWaitUsec = throttled < idleUsec ? throttled : idleUsec;
    return some > throttleWaitUsec ? some : throttleWaitUsec;
}

function createLoadAwareDeadline(timeoutMs) {
    const start = readLoadCounters();
    return {
        elapsedMilliseconds: () => elapsedMilliseconds(start, readLoadCounters()),
        expired: () => elapsedMilliseconds(start, readLoadCounters()) >= timeoutMs,
    };
}

async function createLoadAwareDeadlineAsync(timeoutMs) {
    const start = await readLoadCountersAsync();
    return {
        elapsedMilliseconds: async () => elapsedMilliseconds(start, await readLoadCountersAsync()),
        expired: async () => elapsedMilliseconds(start, await readLoadCountersAsync()) >= timeoutMs,
    };
}

function foreignCgroupDirectories() {
    const directories = new Set();
    for (const directory of trackedCgroupDirectories) {
        // sync-io: тестовый дедлайн проверяет, не исчезла ли cgroup после остановки чужого процесса.
        if (fs.existsSync(directory)) {
            directories.add(directory);
        } else {
            trackedCgroupDirectories.delete(directory);
        }
    }
    for (const pid of trackedCgroupProcesses) {
        // sync-io: тестовый дедлайн проверяет, не завершился ли чужой процесс.
        if (fs.existsSync(`/proc/${String(pid)}`)) {
            const directory = readCgroupDirectory(pid);
            if (fs.existsSync(directory)) {
                directories.add(directory);
            } else {
                trackedCgroupProcesses.delete(pid);
            }
        } else {
            trackedCgroupProcesses.delete(pid);
        }
    }
    return [...directories];
}

function sumCounterGroups(groups) {
    let pressureUsec = 0n;
    let throttledUsec = 0n;
    let usageUsec = 0n;
    for (const group of Object.values(groups)) {
        pressureUsec += group.pressureUsec;
        throttledUsec += group.throttledUsec;
        usageUsec += group.usageUsec;
    }
    return { pressureUsec, throttledUsec, usageUsec };
}

function readCounterGroups(cgroupDirectories, allowUnthrottled) {
    const groups = Object.create(null);
    for (const directory of new Set(cgroupDirectories)) {
        let pressureFile;
        let cpuStat;
        try {
            pressureFile = readRequiredFile(`${directory}/cpu.pressure`, "PSI cpu.pressure");
            cpuStat = readRequiredFile(`${directory}/cpu.stat`, "cpu.stat");
        } catch (error) {
            // Чужой каталог мог исчезнуть между existsSync и чтением (ENODEV после SIGKILL юнита).
            if (allowUnthrottled && vanishedCgroupError(error)) {
                trackedCgroupDirectories.delete(directory);
                continue;
            }
            throw error;
        }
        const group = parseCounterGroup(pressureFile, cpuStat);
        // Чужую cgroup без CPU-контроллера не считаем throttled: своей квоты у неё нет.
        group.throttledUsec ??= allowUnthrottled ? 0n : readAncestorThrottledUsec(directory);
        groups[directory] = group;
    }
    return groups;
}

function parseCounterGroup(pressureFile, cpuStat) {
    const throttled = cpuStat.match(throttledUsecPattern)?.[1];
    return {
        pressureUsec: readCounter(pressureFile, /^some .*\btotal=(\d+)$/m, "some total"),
        // undefined: CPU-контроллер в cgroup не включён, счётчика throttle у неё нет.
        throttledUsec: throttled === undefined ? undefined : BigInt(throttled),
        usageUsec: readCounter(cpuStat, /^usage_usec\s+(\d+)$/m, "usage_usec"),
    };
}

function ancestorCgroupDirectories(directory) {
    const ancestors = [];
    // Сам корень cgroup не берём: у него нет квоты и throttled_usec.
    for (
        let ancestor = path.dirname(directory);
        ancestor.startsWith(`${cgroupRoot}/`);
        ancestor = path.dirname(ancestor)
    ) {
        ancestors.push(ancestor);
    }
    return ancestors;
}

// Процесс в cgroup без CPU-контроллера считается в cfs_rq ближайшего предка с контроллером:
// квота предка throttle-ит и его. Общая cgroup предка учитывает и соседей: оценка ожидания
// верхняя, потолок wall - usage в groupCpuWaitUsec её ограничивает. Ни у одного предка нет
// счётчика — квоты нет нигде, тесты не могут мерить ожидание CPU, это ошибка.
function readAncestorThrottledUsec(directory) {
    for (const ancestor of ancestorCgroupDirectories(directory)) {
        const throttled = readRequiredFile(`${ancestor}/cpu.stat`, "cpu.stat").match(
            throttledUsecPattern,
        )?.[1];
        if (throttled !== undefined) {
            return BigInt(throttled);
        }
    }
    throw new Error("Тесты требуют счётчик throttled_usec в cgroup v2.");
}

async function readAncestorThrottledUsecAsync(directory) {
    for (const ancestor of ancestorCgroupDirectories(directory)) {
        const throttled = (await readRequiredFileAsync(`${ancestor}/cpu.stat`, "cpu.stat")).match(
            throttledUsecPattern,
        )?.[1];
        if (throttled !== undefined) {
            return BigInt(throttled);
        }
    }
    throw new Error("Тесты требуют счётчик throttled_usec в cgroup v2.");
}

async function readForeignCounterGroupsAsync(cgroupDirectories) {
    const groups = Object.create(null);
    for (const directory of new Set(cgroupDirectories)) {
        let pressureFile;
        let cpuStat;
        try {
            pressureFile = await readRequiredFileAsync(
                `${directory}/cpu.pressure`,
                "PSI cpu.pressure",
            );
            cpuStat = await readRequiredFileAsync(`${directory}/cpu.stat`, "cpu.stat");
        } catch (error) {
            // Как sync: чужая cgroup исчезла к чтению — забыть и не учитывать.
            if (vanishedCgroupError(error)) {
                trackedCgroupDirectories.delete(directory);
                continue;
            }
            throw error;
        }
        const group = parseCounterGroup(pressureFile, cpuStat);
        group.throttledUsec ??= 0n;
        groups[directory] = group;
    }
    return groups;
}

function vanishedCgroupError(error) {
    let current = error;
    while (typeof current === "object" && current !== null) {
        if ("code" in current && (current.code === "ENOENT" || current.code === "ENODEV")) {
            return true;
        }
        current = "cause" in current ? current.cause : undefined;
    }
    return false;
}

function parseCgroupDirectory(contents, pid) {
    const cgroupPath = contents
        .split("\n")
        .find((line) => {
            const columns = line.split(":", 3);
            return columns[0] === "0" && columns[1] === "" && columns[2]?.startsWith("/");
        })
        ?.split(":", 3)[2];
    if (cgroupPath === undefined) {
        throw new Error(
            `Тесты требуют cgroup v2: в /proc/${String(pid)}/cgroup нет строки 0::/путь.`,
        );
    }
    return `${cgroupRoot}${cgroupPath}`;
}

async function readCountersAsync(cgroupDirectories) {
    const uniqueDirectories = new Set(cgroupDirectories);
    if (uniqueDirectories.size === 0) {
        throw new Error("Тесты требуют хотя бы один каталог cgroup v2.");
    }
    const groups = Object.create(null);
    for (const directory of uniqueDirectories) {
        const pressureFile = await readRequiredFileAsync(
            `${directory}/cpu.pressure`,
            "PSI cpu.pressure",
        );
        const cpuStat = await readRequiredFileAsync(`${directory}/cpu.stat`, "cpu.stat");
        const group = parseCounterGroup(pressureFile, cpuStat);
        group.throttledUsec ??= await readAncestorThrottledUsecAsync(directory);
        groups[directory] = group;
    }
    return { wallTime: realHrtime(), ...sumCounterGroups(groups) };
}

async function readRequiredFileAsync(filePath, source) {
    try {
        return await fsp.readFile(filePath, "utf8");
    } catch (error) {
        throw requiredFileError(filePath, source, error);
    }
}

function readRequiredFile(filePath, source) {
    try {
        // sync-io: синхронный снимок таймера теста должен атомарно читать пару cgroup-файлов.
        return fs.readFileSync(filePath, "utf8");
    } catch (error) {
        throw requiredFileError(filePath, source, error);
    }
}

function requiredFileError(filePath, source, cause) {
    const detail = cause instanceof Error ? ` ${cause.message}` : "";
    return new Error(
        `Тесты требуют ${source} в cgroup v2 (${filePath}). Проверь монтирование /sys/fs/cgroup.${detail}`,
        { cause },
    );
}

function readCounter(contents, pattern, counterName) {
    const counter = contents.match(pattern)?.[1];
    if (counter === undefined) {
        throw new Error(`Тесты требуют счётчик ${counterName} в cgroup v2.`);
    }
    return BigInt(counter);
}

module.exports = {
    createLoadAwareDeadline,
    createLoadAwareDeadlineAsync,
    elapsedMilliseconds,
    readCgroupDirectory,
    readCgroupDirectoryAsync,
    readCounters,
    readLoadCounters,
    readLoadCountersAsync,
    trackCgroupDirectory,
    trackCgroupProcess,
};
