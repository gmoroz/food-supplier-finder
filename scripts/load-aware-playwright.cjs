/* global require, module, performance, process */

const { elapsedMilliseconds, readLoadCounters } = require("./load-aware-timeouts.js");
const { createLoadAwareTimers } = require("./load-aware-timers.cjs");

// Пути собранного пакета @playwright/test 1.63.0, не исходников:
// playwright/lib/{runner,worker,matchers} и playwright-core/lib/coreBundle.js (monotonicTime, expect, driver).
const PLAYWRIGHT_FRAME =
    /[/\\]playwright[/\\]lib[/\\]|[/\\]playwright-core[/\\]lib[/\\]coreBundle\.js/;
const INSTALLED = Symbol.for("scaffold-cubes.load-aware-playwright");

/**
 * Подменяет таймеры и performance.now у Playwright на живой бюджет.
 * Повторный вызов в том же процессе ничего не делает.
 * Параметры: нет.
 * Возврат: undefined.
 */
function installLoadAwarePlaywright() {
    if (Reflect.get(globalThis, INSTALLED) === true) {
        return;
    }

    const nativeTimers = {
        clearInterval: globalThis.clearInterval,
        clearTimeout: globalThis.clearTimeout,
        setInterval: globalThis.setInterval,
        setTimeout: globalThis.setTimeout,
    };
    const loadAwareTimers = createLoadAwareTimers(nativeTimers);
    const started = readLoadCounters();
    const realNow = performance.now.bind(performance);
    const origin = realNow();

    globalThis.setTimeout = (callback, timeout, ...args) =>
        calledFromPlaywright()
            ? loadAwareTimers.setTimeout(callback, timeout, ...args)
            : nativeTimers.setTimeout(callback, timeout, ...args);
    globalThis.setInterval = (callback, timeout, ...args) =>
        calledFromPlaywright()
            ? loadAwareTimers.setInterval(callback, timeout, ...args)
            : nativeTimers.setInterval(callback, timeout, ...args);
    globalThis.clearTimeout = (timer) => {
        loadAwareTimers.clearTimeout(timer);
    };
    globalThis.clearInterval = (timer) => {
        loadAwareTimers.clearInterval(timer);
    };
    performance.now = () =>
        calledFromPlaywright() ? origin + elapsedMilliseconds(started, readLoadCounters()) : realNow();

    Reflect.set(globalThis, INSTALLED, true);
}

function calledFromPlaywright() {
    const stack = new Error().stack;
    return stack !== undefined && PLAYWRIGHT_FRAME.test(stack);
}

installLoadAwarePlaywright();

const preloadPath = __filename;
if (/\s/u.test(preloadPath)) {
    throw new Error(
        `путь к load-aware-playwright.cjs содержит пробел и не помещается в NODE_OPTIONS: ${preloadPath}`,
    );
}
const currentNodeOptions = process.env.NODE_OPTIONS ?? "";
if (!currentNodeOptions.includes(preloadPath)) {
    const prefix = currentNodeOptions === "" ? "" : `${currentNodeOptions} `;
    process.env.NODE_OPTIONS = `${prefix}--require ${preloadPath}`;
}

module.exports = {
    installLoadAwarePlaywright,
};
