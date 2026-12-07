import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// apps/<app_id>/ -> repo root
const repo = fileURLToPath(new URL("../../", import.meta.url));
const api = process.env.AISEI_API ?? "http://localhost:8000";

export default defineConfig({
  plugins: [vue()],
  base: "./",
  resolve: {
    alias: {
      "@skills": `${repo}skills`,
      "@shell": fileURLToPath(new URL("./src/shell", import.meta.url)),
    },
    // skill modules live outside this folder; keep one copy of vue
    dedupe: ["vue", "vue-router"],
  },
  server: { fs: { allow: [repo] }, proxy: { "/api": api } },
});
