import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backendUrl = process.env.VITE_BACKEND_URL || "http://localhost:8000";
const devPort = Number(process.env.PORT) || 5173;

// In dev, proxy API calls to the FastAPI backend.
export default defineConfig({
  plugins: [react()],
  server: { port: devPort, proxy: { "/api": backendUrl, "/health": backendUrl } },
});
