/* global require, module */

const { spawn, spawnSync } = require("node:child_process");
const { clearTimeout: clearNativeTimeout, setTimeout: setNativeTimeout } = require("node:timers");

const { createLoadAwareDeadline } = require("./load-aware-timeouts.js");

const TIMER_POLL_MS = 100;

/**
 * Запускает процесс и ждёт завершения по живому времени.
 * Параметры: команда, аргументы, опции spawn (timeout — бюджет живых мс, killSignal — сигнал по бюджету).
 * Возврат: объект как у spawnSync (status, signal, stdout, stderr, error, pid).
 */
function spawnWithLoadAwareTimeout(command, args = [], options = {}) {
    const timeoutMs = options.timeout;
    if (timeoutMs === undefined || timeoutMs === 0) {
        return Promise.resolve(spawnSync(command, args, options));
    }
    if (!Number.isFinite(timeoutMs) || timeoutMs < 0) {
        return Promise.reject(
            new Error("spawnWithLoadAwareTimeout: timeout должен быть неотрицательным числом."),
        );
    }

    const killSignal = options.killSignal ?? "SIGTERM";
    const { timeout: _timeout, killSignal: _killSignal, encoding, ...spawnOptions } = options;
    const deadline = createLoadAwareDeadline(timeoutMs);

    return new Promise((resolve) => {
        const child = spawn(command, args, {
            ...spawnOptions,
            stdio: spawnOptions.stdio ?? ["pipe", "pipe", "pipe"],
        });
        const stdoutChunks = [];
        const stderrChunks = [];
        let timedOut = false;
        let settled = false;
        let pollTimer;

        if (child.stdout !== null) {
            child.stdout.on("data", (chunk) => {
                stdoutChunks.push(Buffer.from(chunk));
            });
        }
        if (child.stderr !== null) {
            child.stderr.on("data", (chunk) => {
                stderrChunks.push(Buffer.from(chunk));
            });
        }

        const finish = (code, signal, error) => {
            if (settled) {
                return;
            }
            settled = true;
            if (pollTimer !== undefined) {
                clearNativeTimeout(pollTimer);
            }
            const stdoutBuffer = Buffer.concat(stdoutChunks);
            const stderrBuffer = Buffer.concat(stderrChunks);
            resolve({
                pid: child.pid ?? undefined,
                status: code,
                signal,
                output: [null, stdoutBuffer, stderrBuffer],
                stdout: encoding === undefined ? stdoutBuffer : stdoutBuffer.toString(encoding),
                stderr: encoding === undefined ? stderrBuffer : stderrBuffer.toString(encoding),
                error:
                    error ??
                    (timedOut
                        ? Object.assign(
                              new Error("spawnWithLoadAwareTimeout: истёк бюджет ожидания"),
                              { code: "ETIMEDOUT", killed: true },
                          )
                        : null),
            });
        };

        const poll = () => {
            if (settled) {
                return;
            }
            if (deadline.expired()) {
                timedOut = true;
                child.kill(killSignal);
                return;
            }
            pollTimer = setNativeTimeout(poll, TIMER_POLL_MS);
        };
        pollTimer = setNativeTimeout(poll, TIMER_POLL_MS);

        child.on("error", (error) => {
            finish(null, null, error);
        });
        child.on("close", (code, signal) => {
            finish(code, signal, null);
        });
    });
}

/**
 * Ставит колбэк по живому бюджету; возврат — функция отмены.
 */
function setLoadAwareTimeout(callback, timeoutMs) {
    const deadline = createLoadAwareDeadline(timeoutMs);
    let cancelled = false;
    let nativeTimer;

    const schedule = () => {
        if (cancelled) {
            return;
        }
        const remainingMs = timeoutMs - deadline.elapsedMilliseconds();
        nativeTimer = setNativeTimeout(() => {
            if (cancelled) {
                return;
            }
            if (deadline.elapsedMilliseconds() < timeoutMs) {
                schedule();
                return;
            }
            callback();
        }, Math.max(0, Math.min(remainingMs, TIMER_POLL_MS)));
    };

    schedule();
    return () => {
        cancelled = true;
        if (nativeTimer !== undefined) {
            clearNativeTimeout(nativeTimer);
        }
    };
}

module.exports = {
    setLoadAwareTimeout,
    spawnWithLoadAwareTimeout,
};
