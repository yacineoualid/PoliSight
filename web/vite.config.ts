import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The bundle is written where the Python application serves it from. It is a build
// product: it is not committed (see .gitignore).
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../src/polisight/api/static",
    emptyOutDir: true,
    sourcemap: false,
    assetsInlineLimit: 0,
  },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
