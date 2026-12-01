import { randomInt } from "node:crypto";
import { appendFileSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import net from "node:net";
import path from "node:path";

const SPA_PORT_MIN = 20_000;
const SPA_PORT_MAX = 32_767;
const MAX_ATTEMPTS = 1_000;

const [projectRootArgument, envPathArgument, examplePathArgument] = process.argv.slice(2);

function fail(message, exitCode = 1) {
  console.error(`react-spa-init-env: ${message}`);
  process.exit(exitCode);
}

if (
  projectRootArgument === undefined ||
  envPathArgument === undefined ||
  examplePathArgument === undefined
) {
  fail("использование: init-env.mjs <project-root> <env-file> <example-file>", 2);
}

const projectRoot = path.resolve(projectRootArgument);
const envPath = path.resolve(envPathArgument);
const examplePath = path.resolve(examplePathArgument);

if (statSync(projectRoot, { throwIfNoEntry: false })?.isDirectory() !== true) {
  fail(`нет каталога проекта ${projectRoot}`);
}

if (statSync(examplePath, { throwIfNoEntry: false })?.isFile() !== true) {
  fail(`нет шаблона ${examplePath}`);
}

// Существующий .env без PORT — копия из главного дерева без его хост-порта: PORT дописывается.
const existing =
  statSync(envPath, { throwIfNoEntry: false })?.isFile() === true
    ? readFileSync(envPath, "utf8")
    : undefined;
if (existing !== undefined && /^\s*SPA_PORT\s*=/m.test(existing)) {
  console.log(`react-spa-init-env: SPA_PORT в ${envPath} уже есть — не трогаю`);
  process.exit(0);
}

function envFilesUnder(directory) {
  const files = [];
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    if (entry.name === ".git" || entry.name === "node_modules" || entry.name === ".output") {
      continue;
    }
    const entryPath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      files.push(...envFilesUnder(entryPath));
      continue;
    }
    if (
      entry.isFile() &&
      entry.name !== ".env.example" &&
      (entry.name === ".env" || entry.name.startsWith(".env."))
    ) {
      files.push(entryPath);
    }
  }
  return files;
}

function addPortValue(value, reserved) {
  const normalized = value.trim().replace(/^(['"])(.*)\1$/, "$2");
  const numericValue = Number(normalized);
  if (
    Number.isInteger(numericValue) &&
    numericValue >= SPA_PORT_MIN &&
    numericValue <= SPA_PORT_MAX
  ) {
    reserved.add(numericValue);
  }
  for (const match of normalized.matchAll(/:(\d{4,5})(?:\/|$)/g)) {
    const urlPort = Number(match[1]);
    if (urlPort >= SPA_PORT_MIN && urlPort <= SPA_PORT_MAX) {
      reserved.add(urlPort);
    }
  }
}

function collectReservedPorts() {
  const reserved = new Set();
  for (const filePath of envFilesUnder(projectRoot)) {
    for (const line of readFileSync(filePath, "utf8").split("\n")) {
      const separator = line.indexOf("=");
      if (separator < 0 || line.trimStart().startsWith("#")) {
        continue;
      }
      addPortValue(line.slice(separator + 1).replace(/\r$/, ""), reserved);
    }
  }
  return reserved;
}

function canListen(port) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once("error", () => resolve(false));
    server.listen({ host: "0.0.0.0", port }, () => {
      server.close((error) => resolve(error === undefined));
    });
  });
}

async function allocatePort(reserved) {
  for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt += 1) {
    const candidate = randomInt(SPA_PORT_MIN, SPA_PORT_MAX + 1);
    if (reserved.has(candidate) || !(await canListen(candidate))) {
      continue;
    }
    return candidate;
  }
  fail(`не удалось выделить свободный порт за ${MAX_ATTEMPTS} попыток`);
}

const reservedPorts = collectReservedPorts();
const port = await allocatePort(reservedPorts);
if (existing !== undefined) {
  const separator = existing === "" || existing.endsWith("\n") ? "" : "\n";
  appendFileSync(envPath, `${separator}SPA_PORT=${port}\n`);
  console.log(`react-spa-init-env: в ${envPath} дописан SPA_PORT=${port}`);
  process.exit(0);
}
const example = readFileSync(examplePath, "utf8");
if (!/^SPA_PORT=.*$/m.test(example)) {
  fail(`в шаблоне ${examplePath} нет строки SPA_PORT=`);
}
writeFileSync(envPath, `SPA_PORT=${port}\n`);
console.log(`react-spa-init-env: записан ${envPath} (SPA_PORT=${port})`);
