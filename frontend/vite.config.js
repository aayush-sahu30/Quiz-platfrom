import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the backend runs on :8000; Vite forwards API and WebSocket calls to it.
//
// `host` is intentionally left at its default (localhost only), NOT `true`. The Vite dev
// server is not meant to be reachable by other devices on the same network: a dev server
// reachable from the network, combined with a known Vite vulnerability (patched in 6.4.6+),
// let an unauthenticated attacker on the same Wi-Fi read files and run code on the
// developer's machine. If you genuinely need to test from your phone during development,
// run `npm run dev -- --host` for that one session only, on a network you trust, and stop it
// afterward rather than leaving `host: true` on permanently in this file.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/ws": { target: "ws://localhost:8000", ws: true },
    },
  },
});
