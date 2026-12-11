import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// studio-flow / ui-react card R0 (2026-12-10): the SPA bundle is built on
// the dev box and COMMITTED under dist/ (FastAPI mounts it — prod never
// runs Node). `base` + Vite's default assetsDir ("assets") must together
// produce URLs under the /ui/assets mount — base "/ui/assets/" doubled the
// segment (/ui/assets/assets/…, blank page — caught by the R1 browser
// check); base "/ui/" emits "/ui/assets/<file>" exactly.
export default defineConfig({
  base: "/ui/",
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});