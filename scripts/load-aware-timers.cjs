/* global require, module */

const { elapsedMilliseconds, readLoadCounters } = require("./load-aware-timeouts.js");

const TIMER_POLL_MS = 100;

/**
 * Таймеры setTimeout/setInterval с бюджетом по живому времени (без ожидания CPU).
 * Параметр: нативные clear/set Interval/Timeout.
 * Возврат: обёртки clear/set Interval/Timeout.
 */
function createLoadAwareTimers(timerFunctions) {
    const counters = readLoadCounters;
    const activeTimers = new Set();
    const timersById = new Map();
    let nextTimerId = 1;

    // Проверка источников до запуска тестов: откат к wall clock запрещён.
    counters();

    const cancel = (timer) => {
        timer.cancelled = true;
        activeTimers.delete(timer);
        timersById.delete(timer.id);
        if (timer.nativeTimer !== undefined) {
            timerFunctions.clearTimeout(timer.nativeTimer);
            timer.nativeTimer = undefined;
        }
    };

    const timerFor = (timer) => {
        if (activeTimers.has(timer)) {
            return timer;
        }
        return timersById.get(timer);
    };

    const setTimer = (callback, timeout, repeat, arguments_) => {
        const delayMs = normalizedTimeout(timeout);
        if (delayMs === 0) {
            return repeat
                ? timerFunctions.setInterval(callback, delayMs, ...arguments_)
                : timerFunctions.setTimeout(callback, delayMs, ...arguments_);
        }

        const timer = {
            cancelled: false,
            id: nextTimerId,
            nativeTimer: undefined,
            referenced: true,
            snapshot: counters(),
        };
        nextTimerId += 1;

        const schedule = () => {
            if (timer.cancelled) {
                return;
            }
            const remainingMs = delayMs - elapsedMilliseconds(timer.snapshot, counters());
            timer.nativeTimer = timerFunctions.setTimeout(
                run,
                Math.max(0, Math.min(remainingMs, TIMER_POLL_MS)),
            );
            if (!timer.referenced) {
                unref(timer.nativeTimer);
            }
        };

        const run = () => {
            if (timer.cancelled) {
                return;
            }
            if (elapsedMilliseconds(timer.snapshot, counters()) < delayMs) {
                schedule();
                return;
            }
            if (typeof callback !== "function") {
                throw new TypeError("Таймер теста требует функцию обратного вызова.");
            }
            if (!repeat) {
                activeTimers.delete(timer);
                timersById.delete(timer.id);
                timer.nativeTimer = undefined;
            }
            callback(...arguments_);
            if (repeat && !timer.cancelled) {
                timer.snapshot = counters();
                schedule();
            }
        };

        timer.ref = () => {
            timer.referenced = true;
            if (typeof timer.nativeTimer === "object" && timer.nativeTimer !== null) {
                timer.nativeTimer.ref?.();
            }
            return timer;
        };
        timer.unref = () => {
            timer.referenced = false;
            unref(timer.nativeTimer);
            return timer;
        };
        timer.hasRef = () => timer.referenced;
        timer.refresh = () => {
            if (!timer.cancelled) {
                if (timer.nativeTimer !== undefined) {
                    timerFunctions.clearTimeout(timer.nativeTimer);
                }
                timer.snapshot = counters();
                activeTimers.add(timer);
                timersById.set(timer.id, timer);
                schedule();
            }
            return timer;
        };
        timer[Symbol.toPrimitive] = () => timer.id;

        activeTimers.add(timer);
        timersById.set(timer.id, timer);
        schedule();
        return timer;
    };

    const setTimeout = (callback, timeout, ...arguments_) =>
        setTimer(callback, timeout, false, arguments_);
    const clearTimeout = (timer) => {
        const loadAwareTimer = timerFor(timer);
        if (loadAwareTimer !== undefined) {
            cancel(loadAwareTimer);
            return;
        }
        timerFunctions.clearTimeout(timer);
    };
    const setInterval = (callback, timeout, ...arguments_) =>
        setTimer(callback, timeout, true, arguments_);
    const clearInterval = (timer) => {
        const loadAwareTimer = timerFor(timer);
        if (loadAwareTimer !== undefined) {
            cancel(loadAwareTimer);
            return;
        }
        timerFunctions.clearInterval(timer);
    };

    return { clearInterval, clearTimeout, setInterval, setTimeout };
}

function normalizedTimeout(timeout) {
    if (timeout === undefined || !Number.isFinite(timeout)) {
        return 0;
    }
    return Math.max(0, timeout);
}

function unref(timer) {
    if (typeof timer === "object" && timer !== null && typeof timer.unref === "function") {
        timer.unref();
    }
}

module.exports = {
    createLoadAwareTimers,
};
