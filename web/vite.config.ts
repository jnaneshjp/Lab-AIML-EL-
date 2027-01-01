import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  // During development the page comes from Vite and the data from `python -m jewelinspect serve`.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
