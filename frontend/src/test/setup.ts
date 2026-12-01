import "@testing-library/jest-dom/vitest";
import { cleanup, configure, getConfig } from "@testing-library/react";
import { afterEach } from "vitest";

interface LoadAwareTimeoutRuntime {
  timeoutMs: number;
  withLoadAwareTimers: <Value>(callback: () => Value | Promise<Value>) => Promise<Value>;
}

const timeoutRuntime = Reflect.get(
  globalThis,
  Symbol.for("scaffold-cubes.load-aware-timeouts"),
) as unknown;
if (!isLoadAwareTimeoutRuntime(timeoutRuntime)) {
  throw new Error("Тесты требуют preload таймаутов. Проверь execArgv в vitest.config.ts.");
}
const testingLibraryConfig = getConfig();
configure({
  asyncWrapper: (callback) =>
    timeoutRuntime.withLoadAwareTimers(() => testingLibraryConfig.asyncWrapper(callback)),
});

function isLoadAwareTimeoutRuntime(value: unknown): value is LoadAwareTimeoutRuntime {
  return (
    typeof value === "object" &&
    value !== null &&
    "withLoadAwareTimers" in value &&
    typeof value.withLoadAwareTimers === "function" &&
    "timeoutMs" in value &&
    typeof value.timeoutMs === "number"
  );
}

afterEach(cleanup);
