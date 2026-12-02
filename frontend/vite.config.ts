import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backend = process.env.JARVIS_BACKEND_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  define: {
    // O WebSocket conecta direto no backend (sem passar pelo proxy do Vite),
    // o que evita os avisos "ws proxy socket error" quando uma aba recarrega.
    __JARVIS_WS_URL__: JSON.stringify(`${backend.replace(/^http/, "ws")}/ws`),
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: backend, changeOrigin: false },
    },
  },
});
