// Self-host Monaco: copy node_modules/monaco-editor/min/vs → public/monaco/vs
// so the editor never depends on a CDN (works offline / behind strict proxies).
import { cpSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const pkg = dirname(require.resolve("monaco-editor/package.json"));
const src = join(pkg, "min", "vs");
const dest = join(process.cwd(), "public", "monaco", "vs");
if (!existsSync(src)) {
  console.error(`monaco-editor not found at ${src}`);
  process.exit(1);
}
rmSync(dest, { recursive: true, force: true });
mkdirSync(dirname(dest), { recursive: true });
cpSync(src, dest, { recursive: true });
console.log(`monaco copied to ${dest}`);
