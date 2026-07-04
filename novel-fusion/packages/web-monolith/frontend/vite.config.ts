import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// Vite dev server proxies /api/* to the FastAPI backend on :8765.
// Build output goes to ./dist which FastAPI mounts at GET /.
export default defineConfig({
  plugins: [vue()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
  },
  server: {
    port: 5173,
    host: "127.0.0.1",
    proxy: {
      "/api": {
        target: "http://localhost:8765",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});