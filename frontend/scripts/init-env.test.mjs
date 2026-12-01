import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";

const projectRoot = execFileSync("git", ["rev-parse", "--show-toplevel"], {
  cwd: import.meta.dirname,
  encoding: "utf8",
}).trim();
const { spawnWithLoadAwareTimeout } = createRequire(import.meta.url)(
  path.join(projectRoot, "scripts/load-aware-spawn.js"),
);

test("init-env дописывает SPA_PORT в .env без него и сохраняет остальные строки", async () => {
  const envProjectRoot = mkdtempSync(path.join(os.tmpdir(), "spa-env-"));
  try {
    const envPath = path.join(envProjectRoot, ".env");
    const examplePath = path.join(envProjectRoot, ".env.example");
    writeFileSync(examplePath, readFileSync(new URL("../../.env.example", import.meta.url)));
    writeFileSync(envPath, "VITE_API_TOKEN=main-tree-token");
    const command = await spawnWithLoadAwareTimeout(
      process.execPath,
      [path.join(import.meta.dirname, "init-env.mjs"), envProjectRoot, envPath, examplePath],
      { encoding: "utf8", timeout: 10000 },
    );
    assert.equal(command.status, 0, command.stdout + command.stderr);
    assert.match(
      readFileSync(envPath, "utf8"),
      /^VITE_API_TOKEN=main-tree-token\nSPA_PORT=\d{5}\n$/,
    );
  } finally {
    rmSync(envProjectRoot, { recursive: true, force: true });
  }
});

for (const quote of ["'", '"']) {
  test(`init-env учитывает порты в кавычках ${quote}`, async () => {
    const envProjectRoot = mkdtempSync(path.join(os.tmpdir(), "spa-env-"));
    try {
      const envPath = path.join(envProjectRoot, ".env");
      const examplePath = path.join(envProjectRoot, ".env.example");
      const reserved = Array.from(
        { length: 12768 },
        (_, i) => `PORT_${String(i)}=${quote}${String(20000 + i)}${quote}`,
      );
      writeFileSync(path.join(envProjectRoot, ".env.reserved"), reserved.join("\n"));
      writeFileSync(examplePath, readFileSync(new URL("../../.env.example", import.meta.url)));
      const command = await spawnWithLoadAwareTimeout(
        process.execPath,
        [path.join(import.meta.dirname, "init-env.mjs"), envProjectRoot, envPath, examplePath],
        { encoding: "utf8", timeout: 10000 },
      );
      assert.equal(command.status, 1, command.stdout + command.stderr);
      assert.match(command.stderr, /не удалось выделить свободный порт/);
    } finally {
      rmSync(envProjectRoot, { recursive: true, force: true });
    }
  });
}
