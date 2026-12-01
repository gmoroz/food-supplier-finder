import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const spaDir = import.meta.dirname;

/** Значение PORT из dotenv-файла; пустое или отсутствие — ошибка. */
function portFromEnvFile(envPath: string, hint: string, environmentVariable: string): string {
  const environmentValue = process.env[environmentVariable];
  if (environmentValue !== undefined) {
    if (environmentValue.trim() === "") {
      throw new Error(`vite: пустой ${environmentVariable} в окружении — ${hint}`);
    }
    return environmentValue.trim();
  }
  if (!existsSync(envPath)) {
    throw new Error(`vite: нет ${envPath} — ${hint}`);
  }
  for (const raw of readFileSync(envPath, "utf8").split("\n")) {
    if (!raw.startsWith(`${environmentVariable}=`)) {
      continue;
    }
    const port = raw.slice(environmentVariable.length + 1).trim();
    if (port === "") {
      throw new Error(`vite: пустой ${environmentVariable} в ${envPath} — ${hint}`);
    }
    return port;
  }
  throw new Error(`vite: нет ${environmentVariable} в ${envPath} — ${hint}`);
}

export default defineConfig(({ command }) => {
  // Docker deploy-build копирует только SPA: server.* нужны лишь для serve.
  if (command !== "serve") {
    return {
      plugins: [react(), tailwindcss()],
      resolve: { alias: { "@": path.resolve(spaDir, "src") } },
      build: { outDir: "dist" },
    };
  }

  const vitePort = Number(
    portFromEnvFile(path.resolve(spaDir, "../.env"), "make react-spa-init-env", "SPA_PORT"),
  );
  if (!Number.isInteger(vitePort) || vitePort <= 0) {
    throw new Error(`vite: некорректный SPA_PORT в корневом .env`);
  }
  const apiPort = portFromEnvFile(
    path.resolve(spaDir, "../.env"),
    "make python-api-init-env",
    "PORT",
  );
  const apiProxyTarget = `http://127.0.0.1:${apiPort}`;

  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": path.resolve(spaDir, "src") } },
    server: {
      port: vitePort,
      strictPort: true,
      proxy: { "/api/v1": apiProxyTarget, "/health": apiProxyTarget },
    },
    build: { outDir: "dist" },
  };
});
