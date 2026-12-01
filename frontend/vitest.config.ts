import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const TEST_TIMEOUT_MS = 5_000;
const HOOK_TIMEOUT_MS = 10_000;
const configDir = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.resolve(configDir, "..");
// Главный процесс Vitest ждёт воркер по wall clock — под CPUQuota старт jsdom не укладывается.
const loadAwareRunnerModule: unknown = createRequire(import.meta.url)(
  path.join(projectRoot, "scripts", "load-aware-vitest-runner.cjs"),
);
if (
  typeof loadAwareRunnerModule !== "object" ||
  loadAwareRunnerModule === null ||
  !("installLoadAwareMainTimers" in loadAwareRunnerModule) ||
  typeof loadAwareRunnerModule.installLoadAwareMainTimers !== "function"
) {
  throw new Error("нет installLoadAwareMainTimers в load-aware-vitest-runner.cjs");
}
Reflect.apply(loadAwareRunnerModule.installLoadAwareMainTimers, loadAwareRunnerModule, []);
const loadAwareRunner = path.resolve(configDir, "src/test/load-aware-vitest-runner.mjs");
const loadAwareTimeoutPreload = pathToFileURL(loadAwareRunner);

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(configDir, "src") } },
  test: {
    environment: "jsdom",
    testTimeout: Number.POSITIVE_INFINITY,
    hookTimeout: Number.POSITIVE_INFINITY,
    // Бюджет владельца: полный прогон без загрузки всех ядер.
    maxWorkers: 4,
    runner: loadAwareRunner,
    execArgv: [
      "--import",
      `${loadAwareTimeoutPreload.href}?timeout=${String(TEST_TIMEOUT_MS)}&hookTimeout=${String(HOOK_TIMEOUT_MS)}`,
    ],
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    coverage: {
      provider: "v8",
      // Только text: html/lcov пишут артефакты, которые подхватывают core-гейты.
      reporter: ["text"],
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/main.tsx", "src/test/**", "src/generated/**", "src/**/*.test.{ts,tsx}"],
      thresholds: {
        // perFile: новый файл не прячется за средним по проекту.
        perFile: true,
        lines: 80,
        functions: 80,
        branches: 70,
        statements: 80,
      },
    },
  },
});
