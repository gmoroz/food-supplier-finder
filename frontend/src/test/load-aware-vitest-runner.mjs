import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import * as vitest from "vitest";

// Каталог SPA может быть вложенным: глубину до корня проекта задаёт react_spa_dir.
const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const require = createRequire(import.meta.url);
const { createLoadAwareRunner, installLoadAwarePreload } = require(
  path.join(projectRoot, "scripts", "load-aware-vitest-runner.cjs"),
);

installLoadAwarePreload(import.meta.url);
export default createLoadAwareRunner(vitest);
