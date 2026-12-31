import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// A interface é servida pelo backend local em /static/ (app/static).
// `base` faz o Vite gerar URLs /static/assets/* e o index.html com o
// placeholder __CSRF_TOKEN__, que o servidor substitui a cada requisição.
export default defineConfig({
  base: "/static/",
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "app/static",
    emptyOutDir: false,
    assetsDir: "assets",
  },
  server: {
    proxy: {
      "/api": process.env.VESPER_API || "http://127.0.0.1:8765",
    },
  },
});
