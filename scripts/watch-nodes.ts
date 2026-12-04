import { watch } from "node:fs";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const dir = join(dirname(fileURLToPath(import.meta.url)), "../packages/portal-registry/src");

watch(dir, { recursive: true }, (_event, file) => {
  if (file?.endsWith(".ts")) {
    execSync("node scripts/gen-nodes.ts nodes.json", { stdio: "inherit" });
  }
});
console.log("Watching packages/portal-registry/src/ ...");
