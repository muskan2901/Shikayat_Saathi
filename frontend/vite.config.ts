import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  // In Docker Compose this is http://backend:8000; locally it defaults to 127.0.0.1.
  const apiTarget = env.VITE_API_PROXY_TARGET || "http://127.0.0.1:8000";
  const port = Number(env.VITE_PORT) || 5173;
  const proxy = {
    // xfwd: add X-Forwarded-For so the backend can rate-limit each browser separately.
    // The backend only trusts it from TRUSTED_PROXIES (set to localhost by `make dev`).
    "/api": { target: apiTarget, changeOrigin: true, xfwd: true },
  };

  return {
    plugins: [react(), tailwindcss()],
    server: { host: true, port, strictPort: true, proxy },
    // `vite preview` serves the production build with the same API proxy (used by the E2E tests).
    // allowedHosts: the Docker image serves this build, so it must answer on any hostname (container name, LAN IP,
    // a hosted domain), not only localhost.
    preview: { host: "127.0.0.1", port, strictPort: true, proxy, allowedHosts: true },
  };
});
