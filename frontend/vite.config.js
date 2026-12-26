import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Fonts as files: the content security policy refuses embedded ones.
  build: { assetsInlineLimit: 0 },
  server: {
    // While developing, pass API calls on to the backend.
    proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" },
  },
});
