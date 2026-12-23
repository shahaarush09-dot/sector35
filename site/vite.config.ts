import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  root: at("."),
  build: { outDir: at("../dist"), emptyOutDir: true },
  server: {
    fs: {
      // Never the project root: that would let any visitor read private/ and data/.
      allow: [at("."), at("../config"), at("../node_modules")],
    },
  },
});
