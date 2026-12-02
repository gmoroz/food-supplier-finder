/* global require, module, __filename */

const { clearTimeout: clearNativeTimeout, setTimeout: setNativeTimeout } = require("node:timers");
const { createLoadAwareTimers } = require("./load-aware-timers.cjs");

/**
 * Фабрика runner Vitest: TestRunner и vi передаёт shim тестового проекта (там резолвится vitest).
 * Параметры preload URL: timeout (тест), hookTimeout (хук, по умолчанию = timeout).
 */
const STATE_SYMBOL = Symbol.for("food-supplier-finder.load-aware-timeouts");
const SCOPE_SYMBOL = Symbol.for("food-supplier-finder.load-aware-timeouts.scope");
const MAIN_TIMERS_SYMBOL = Symbol.for("food-supplier-finder.load-aware-main-timers");
const HOOK_NAMES = ["beforeAll", "afterAll", "aroundAll", "beforeEach", "afterEach", "aroundEach"];
const TIMEOUT_QUERY_PARAMETER = "timeout";
const HOOK_TIMEOUT_QUERY_PARAMETER = "hookTimeout";

/**
 * Ставит load-aware таймеры в главном процессе Vitest.
 * Вызовы setTimeout/setInterval из vitest/dist/ идут через живой бюджет; остальные — нативные.
 * Повторный вызов в том же процессе ничего не делает.
 * Параметры: нет.
 * Возврат: undefined.
 */
function installLoadAwareMainTimers() {
    if (Reflect.get(globalThis, MAIN_TIMERS_SYMBOL) === true) {
        return;
    }

    const nativeTimers = {
        clearInterval: globalThis.clearInterval,
        clearTimeout: globalThis.clearTimeout,
        setInterval: globalThis.setInterval,
        setTimeout: globalThis.setTimeout,
    };
    const loadAwareTimers = createLoadAwareTimers(nativeTimers);

    globalThis.setTimeout = (...arguments_) =>
        isVitestDistTimer()
            ? loadAwareTimers.setTimeout(...arguments_)
            : nativeTimers.setTimeout(...arguments_);
    globalThis.setInterval = (...arguments_) =>
        isVitestDistTimer()
            ? loadAwareTimers.setInterval(...arguments_)
            : nativeTimers.setInterval(...arguments_);
    globalThis.clearTimeout = loadAwareTimers.clearTimeout;
    globalThis.clearInterval = loadAwareTimers.clearInterval;

    Reflect.set(globalThis, MAIN_TIMERS_SYMBOL, true);
}

function isVitestDistTimer() {
    const stack = new Error().stack;
    return (
        stack?.includes("vitest/dist/") === true || stack?.includes("vitest\\dist\\") === true
    );
}

/**
 * Читает бюджеты из preload URL и кладёт таймеры в globalThis.
 * Параметр: URL модуля-shim (import.meta.url вызывающего).
 */
function installLoadAwarePreload(shimUrl) {
    const timeoutParameter = new URL(shimUrl).searchParams.get(TIMEOUT_QUERY_PARAMETER);
    if (timeoutParameter === null) {
        return;
    }
    const timeoutMs = Number(timeoutParameter);
    if (!Number.isSafeInteger(timeoutMs) || timeoutMs <= 0) {
        throw new Error("Тесты требуют положительный бюджет таймаута в preload URL.");
    }
    const hookTimeoutParameter = new URL(shimUrl).searchParams.get(HOOK_TIMEOUT_QUERY_PARAMETER);
    const hookTimeoutMs =
        hookTimeoutParameter === null ? timeoutMs : Number(hookTimeoutParameter);
    if (!Number.isSafeInteger(hookTimeoutMs) || hookTimeoutMs <= 0) {
        throw new Error("Тесты требуют положительный бюджет hookTimeout в preload URL.");
    }

    const runnerTimers = createLoadAwareTimers({
        clearInterval: clearNativeTimeout,
        clearTimeout: clearNativeTimeout,
        setInterval: setNativeTimeout,
        setTimeout: setNativeTimeout,
    });
    Reflect.set(globalThis, STATE_SYMBOL, {
        clearTimeout: runnerTimers.clearTimeout,
        hookTimeoutMs,
        setTimeout: runnerTimers.setTimeout,
        timeoutMs,
        withLoadAwareTimers,
    });
}

/**
 * Собирает класс runner Vitest на переданном TestRunner.
 * Параметр: модуль vitest проекта ({ TestRunner, vi }).
 * Возврат: класс runner.
 */
function createLoadAwareRunner(vitest) {
    const { TestRunner, vi } = vitest;
    if (typeof TestRunner !== "function") {
        throw new Error("createLoadAwareRunner: нужен TestRunner из vitest.");
    }

    return class LoadAwareRunner extends TestRunner {
        async onCollected(files) {
            patchVitestWaitFor(vi);
            for (const file of files) {
                wrapSuiteHooks(TestRunner, file, this.hookTimeoutMs);
            }
        }

        async runTask(test) {
            const testCallback = TestRunner.getTestFn(test);
            if (typeof testCallback !== "function") {
                throw new Error(`Не найдена функция теста ${test.name}.`);
            }
            await withTimeout(() => testCallback(), this.timeoutMs, "Test");
        }

        get timeoutMs() {
            return timeoutRuntime().timeoutMs;
        }

        get hookTimeoutMs() {
            return timeoutRuntime().hookTimeoutMs;
        }
    };
}

function timeoutRuntime() {
    const runtime = Reflect.get(globalThis, STATE_SYMBOL);
    if (
        typeof runtime !== "object" ||
        runtime === null ||
        typeof runtime.clearTimeout !== "function" ||
        typeof runtime.setTimeout !== "function" ||
        typeof runtime.timeoutMs !== "number" ||
        typeof runtime.hookTimeoutMs !== "number" ||
        typeof runtime.withLoadAwareTimers !== "function"
    ) {
        throw new Error(
            "Тесты требуют preload таймаутов. Проверь execArgv в vitest.config.ts.",
        );
    }
    return runtime;
}

async function withLoadAwareTimers(callback) {
    const existingScope = Reflect.get(globalThis, SCOPE_SYMBOL);
    if (typeof existingScope === "object" && existingScope !== null) {
        existingScope.depth += 1;
        try {
            return await callback();
        } finally {
            existingScope.depth -= 1;
        }
    }

    // asyncWrapper зовут и waitFor, и userEvent: гардим только вызов из wait-for.js.
    const expectWaitForTimer = isWaitForTimer();
    const nativeTimers = {
        clearInterval: globalThis.clearInterval,
        clearTimeout: globalThis.clearTimeout,
        setInterval: globalThis.setInterval,
        setTimeout: globalThis.setTimeout,
    };
    const loadAwareTimers = createLoadAwareTimers(nativeTimers);
    const scope = { depth: 1, waitForTimers: 0 };
    const timers = {
        clearInterval: loadAwareTimers.clearInterval,
        clearTimeout: loadAwareTimers.clearTimeout,
        setInterval: (...arguments_) =>
            isWaitForTimer()
                ? loadAwareTimers.setInterval(...arguments_)
                : nativeTimers.setInterval(...arguments_),
        setTimeout: (...arguments_) => {
            if (!isWaitForTimer()) {
                return nativeTimers.setTimeout(...arguments_);
            }
            scope.waitForTimers += 1;
            return loadAwareTimers.setTimeout(...arguments_);
        },
    };
    Reflect.set(globalThis, SCOPE_SYMBOL, scope);
    globalThis.clearTimeout = timers.clearTimeout;
    globalThis.setTimeout = timers.setTimeout;
    globalThis.clearInterval = timers.clearInterval;
    globalThis.setInterval = timers.setInterval;

    let waited;
    try {
        waited = await callback();
    } finally {
        scope.depth -= 1;
        if (scope.depth === 0) {
            globalThis.clearTimeout = nativeTimers.clearTimeout;
            globalThis.setTimeout = nativeTimers.setTimeout;
            globalThis.clearInterval = nativeTimers.clearInterval;
            globalThis.setInterval = nativeTimers.setInterval;
            Reflect.deleteProperty(globalThis, SCOPE_SYMBOL);
        }
    }
    // waitFor первым делом ставит общий таймер срока: ноль перехватов значит, что стек не узнал
    // wait-for.js, и ожидание тихо ушло бы на wall clock.
    if (expectWaitForTimer && scope.waitForTimers === 0) {
        throw new Error(
            "RTL waitFor не поставил load-aware таймер: путь wait-for.js в стеке не распознан. " +
                "Проверь версию @testing-library/dom и isWaitForTimer в load-aware-vitest-runner.cjs.",
        );
    }
    return waited;
}

function isWaitForTimer() {
    const stack = new Error().stack;
    return (
        stack?.includes("@testing-library/dom/dist/wait-for.js") === true ||
        stack?.includes("@testing-library\\dom\\dist\\wait-for.js") === true
    );
}

function wrapSuiteHooks(TestRunner, suite, timeoutMs) {
    const hooks = TestRunner.getSuiteHooks(suite);
    if (hooks === undefined) {
        return;
    }
    for (const hookName of HOOK_NAMES) {
        hooks[hookName] = hooks[hookName].map((hook) => {
            if (typeof hook !== "function") {
                throw new Error(`Некорректный ${hookName} hook.`);
            }
            return (...arguments_) => withTimeout(() => hook(...arguments_), timeoutMs, "Hook");
        });
    }

    for (const task of suite.tasks) {
        if (task.type === "suite") {
            wrapSuiteHooks(TestRunner, task, timeoutMs);
        }
    }
}

async function withTimeout(callback, timeoutMs, timeoutKind) {
    const timerFunctions = timeoutRuntime();
    let timer;
    try {
        const callbackPromise = Promise.resolve().then(callback);
        await Promise.resolve();
        return await Promise.race([
            callbackPromise,
            new Promise((_, reject) => {
                timer = timerFunctions.setTimeout(() => {
                    reject(new Error(`${timeoutKind} timed out in ${timeoutMs}ms.`));
                }, timeoutMs);
            }),
        ]);
    } finally {
        if (timer !== undefined) {
            timerFunctions.clearTimeout(timer);
        }
    }
}

function patchVitestWaitFor(vi) {
    if (typeof vi !== "object" || vi === null || typeof vi.waitFor !== "function") {
        return;
    }
    if (vi.waitFor.__loadAwarePatched === true) {
        return;
    }
    const patched = (callback, options) => loadAwareWaitFor(vi, callback, options);
    patched.__loadAwarePatched = true;
    vi.waitFor = patched;
}

function loadAwareWaitFor(vi, callback, options = {}) {
    const timers = createLoadAwareTimers({
        clearInterval: clearNativeTimeout,
        clearTimeout: clearNativeTimeout,
        setInterval: setNativeTimeout,
        setTimeout: setNativeTimeout,
    });
    const { interval = 50, timeout = 1000 } =
        typeof options === "number" ? { timeout: options } : options;
    const stackTraceError = new Error("STACK_TRACE_ERROR");

    return new Promise((resolve, reject) => {
        let lastError;
        let promiseStatus = "idle";
        let timeoutId;
        let intervalId;

        const onResolve = (result) => {
            if (timeoutId !== undefined) {
                timers.clearTimeout(timeoutId);
            }
            if (intervalId !== undefined) {
                timers.clearInterval(intervalId);
            }
            resolve(result);
        };

        const handleTimeout = () => {
            if (intervalId !== undefined) {
                timers.clearInterval(intervalId);
            }
            let error = lastError;
            if (!error) {
                error = new Error("Timed out in waitFor!");
                if (stackTraceError.stack !== undefined) {
                    error.stack = stackTraceError.stack.replace(
                        stackTraceError.message,
                        error.message,
                    );
                }
            }
            reject(error);
        };

        const checkCallback = () => {
            if (vi.isFakeTimers()) {
                vi.advanceTimersByTime(interval);
            }
            if (promiseStatus === "pending") {
                return;
            }
            try {
                const result = callback();
                if (
                    result !== null &&
                    typeof result === "object" &&
                    typeof result.then === "function"
                ) {
                    promiseStatus = "pending";
                    result.then(
                        (resolvedValue) => {
                            promiseStatus = "resolved";
                            onResolve(resolvedValue);
                        },
                        (rejectedValue) => {
                            promiseStatus = "rejected";
                            lastError = rejectedValue;
                        },
                    );
                } else {
                    onResolve(result);
                    return true;
                }
            } catch (error) {
                lastError = error;
            }
            return undefined;
        };

        if (checkCallback() === true) {
            return;
        }

        timeoutId = timers.setTimeout(handleTimeout, timeout);
        intervalId = timers.setInterval(checkCallback, interval);
    });
}

module.exports = {
    createLoadAwareRunner,
    installLoadAwareMainTimers,
    installLoadAwarePreload,
};
