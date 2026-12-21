import { readdir } from "node:fs/promises";
import { createServer } from "vite";

const files = (await readdir("src", { recursive: true }))
  .filter(file => file.endsWith(".test.ts")).sort();
if (!files.length) throw new Error("No frontend tests were found.");
const vite = await createServer({ appType: "custom", server: { middlewareMode: true, ws: false } });
try {
  for (const file of files) await vite.ssrLoadModule("/src/" + file);
} finally {
  await vite.close();
}
