import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const spaDir = import.meta.dirname;

/** Корень монорепы: каталог с .copier-answers-core.yml. */
function projectRootFrom(startDir: string): string {
  let current = startDir;
  while (!existsSync(path.join(current, ".copier-answers-core.yml"))) {
    const parent = path.dirname(current);
    if (parent === current) {
      throw new Error("vite: нет .copier-answers-core.yml выше каталога SPA");
    }
    current = parent;
  }
  return current;
}

/** Значение PORT из dotenv-файла; пустое или отсутствие — ошибка. */
function portFromEnvFile(envPath: string, hint: string, environmentVariable?: string): string {
  if (environmentVariable !== undefined) {
    const environmentValue = process.env[environmentVariable];
    if (environmentValue !== undefined) {
      if (environmentValue.trim() === "") {
        throw new Error(`vite: пустой ${environmentVariable} в окружении — ${hint}`);
      }
      return environmentValue.trim();
    }
  }
  if (!existsSync(envPath)) {
    throw new Error(`vite: нет ${envPath} — ${hint}`);
  }
  for (const raw of readFileSync(envPath, "utf8").split("\n")) {
    if (!raw.startsWith("PORT=")) {
      continue;
    }
    const port = raw.slice("PORT=".length).trim();
    if (port === "") {
      throw new Error(`vite: пустой PORT в ${envPath} — ${hint}`);
    }
    return port;
  }
  throw new Error(`vite: нет PORT в ${envPath} — ${hint}`);
}

/**
 * Proxy /api/v1 и /health → PORT бэкенда. Нет answers/бэкенда — proxy не нужен (vite build).
 */
function backendProxyTarget(projectRoot: string): string | undefined {
  const cubes: Array<[answers: string, dirKey: string, makeHint: string]> = [
    [".copier-answers-python-api.yml", "python_api_dir", "make python-api-init-env"],
    [".copier-answers-rust-api.yml", "rust_api_dir", "make rust-api-init-env"],
    [".copier-answers-node-api.yml", "node_api_dir", "make node-api-init-env"],
  ];
  for (const [answersFile, dirKey, makeHint] of cubes) {
    const answersPath = path.join(projectRoot, answersFile);
    if (!existsSync(answersPath)) {
      continue;
    }
    const dirLine = readFileSync(answersPath, "utf8")
      .split("\n")
      .find((row) => row.startsWith(`${dirKey}:`));
    if (dirLine === undefined) {
      throw new Error(`vite: в ${answersFile} нет ${dirKey}`);
    }
    let dirValue = dirLine.slice(dirKey.length + 1).trim();
    if (
      (dirValue.startsWith('"') && dirValue.endsWith('"')) ||
      (dirValue.startsWith("'") && dirValue.endsWith("'"))
    ) {
      dirValue = dirValue.slice(1, -1);
    }
    const port = portFromEnvFile(path.join(projectRoot, dirValue, ".env"), makeHint);
    return `http://127.0.0.1:${port}`;
  }
  return undefined;
}

export default defineConfig(({ command }) => {
  // Docker deploy-build копирует только SPA: .env и answers нет. server.* нужны лишь для serve.
  if (command !== "serve") {
    return {
      plugins: [react(), tailwindcss()],
      resolve: { alias: { "@": path.resolve(spaDir, "src") } },
      build: { outDir: "dist" },
    };
  }

  const vitePort = Number(
    portFromEnvFile(path.join(spaDir, ".env"), "make react-spa-init-env", "PORT"),
  );
  if (!Number.isInteger(vitePort) || vitePort <= 0) {
    throw new Error(`vite: некорректный PORT в ${spaDir}/.env`);
  }
  const apiProxyTarget = backendProxyTarget(projectRootFrom(spaDir));

  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": path.resolve(spaDir, "src") } },
    server: {
      port: vitePort,
      strictPort: true,
      ...(apiProxyTarget === undefined
        ? {}
        : { proxy: { "/api/v1": apiProxyTarget, "/health": apiProxyTarget } }),
    },
    build: { outDir: "dist" },
  };
});
