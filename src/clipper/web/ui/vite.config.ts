import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// studio-flow / ui-react card R0 (2026-12-10): the SPA bundle is built on
// the dev box and COMMITTED under dist/ (FastAPI mounts it — prod never
// runs Node). `base` points every emitted asset URL at the FastAPI mount.
export default defineConfig({
  base: "/ui/assets/",
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});