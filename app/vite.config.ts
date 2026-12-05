import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

const api = "http://localhost:8000";

export default defineConfig({
  plugins: [vue()],
  // generated/ is served by the FastAPI server, not bundled into dist
  publicDir: false,
  server: {
    proxy: {
      "/api": api,
      "/generated": api,
      "/factory": api,
    },
  },
});
