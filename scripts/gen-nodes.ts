import { writeFileSync } from "node:fs";
import { PORTAL_NODES } from "../packages/portal-registry/src/index.ts";

const outPath = process.argv[2] ?? "nodes.json";
try {
  writeFileSync(outPath, JSON.stringify(PORTAL_NODES, null, 2) + "\n", "utf8");
  console.log(`Successfully exported ${PORTAL_NODES.length} nodes to ${outPath}`);
} catch (err) {
  console.error(`Export failed: ${err}`);
  process.exit(1);
}
