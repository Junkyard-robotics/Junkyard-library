// Copy the library build (../dist) into public/ so the site serves the same files
// agents read: catalog.json, api/v1/*, md/*, motion/*, plates/*, models/*, llms.txt.
import { cpSync, existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const dist = join(here, "..", "..", "dist");
const pub = join(here, "..", "public");
if (!existsSync(join(dist, "catalog.json"))) {
  console.error("dist/catalog.json not found: run `uv run junkyard build` in the repository root first");
  process.exit(1);
}
const items = ["catalog.json", "llms.txt", "llms-full.txt", "api", "md", "motion", "plates", "models", "thumbs"];
for (const name of items) {
  rmSync(join(pub, name), { recursive: true, force: true });
  cpSync(join(dist, name), join(pub, name), { recursive: true });
}
// Colour roles come from the Python side, so plates look the same everywhere.
mkdirSync(join(here, "..", "src", "styles"), { recursive: true });
try {
  const css = execFileSync("uv", ["run", "junkyard", "tokens"], { cwd: join(here, "..", ".."), encoding: "utf8" });
  writeFileSync(join(here, "..", "src", "styles", "tokens.css"), css);
} catch {
  if (!existsSync(join(here, "..", "src", "styles", "tokens.css"))) throw new Error("cannot generate tokens.css");
}
console.log(`synced ${items.length} items from dist/`);
