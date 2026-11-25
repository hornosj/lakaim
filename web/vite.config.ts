import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Em dev o Vite serve o front em :5173 e repassa /api (e o download do gravador) ao backend Python em :8000.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000", "/download": "http://127.0.0.1:8000" },
  },
});
