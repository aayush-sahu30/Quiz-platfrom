import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the backend runs on :8000; Vite forwards API and WebSocket calls to it.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    proxy: {
      "/api": "http://localhost:8000",
      "/ws": { target: "ws://localhost:8000", ws: true },
    },
  },
});
