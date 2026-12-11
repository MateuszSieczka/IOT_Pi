import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webUiDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.resolve(webUiDir, "..");

function findPython() {
  const candidates = [
    path.join(repoRoot, ".venv", "Scripts", "python.exe"),
    path.join(repoRoot, ".venv", "bin", "python"),
  ];
  for (const candidate of candidates) {
    if (existsSync(candidate)) {
      return candidate;
    }
  }
  return process.platform === "win32" ? "python" : "python3";
}

const python = findPython();
const exportScript = path.join(repoRoot, "scripts", "export_openapi.py");
const openapiPath = path.join(webUiDir, "openapi.json");
const outPath = path.join(webUiDir, "src", "types", "openapi.gen.ts");

execFileSync(python, [exportScript, openapiPath], { stdio: "inherit" });

const openapiTsCli = path.join(webUiDir, "node_modules", "openapi-typescript", "bin", "cli.js");
execFileSync(process.execPath, [openapiTsCli, openapiPath, "-o", outPath], {
  stdio: "inherit",
});
