import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/noto-sans/400.css";
import "@fontsource/noto-sans/600.css";
import "@fontsource/noto-sans/700.css";
import "@fontsource/noto-sans-devanagari/400.css";
import "@fontsource/noto-sans-devanagari/600.css";
import "@fontsource/noto-sans-devanagari/700.css";
import "@fontsource/noto-sans-mono/400.css";
import "@fontsource/noto-sans-mono/600.css";
import "./index.css";
import App from "./App";

// The national console is a separate bundle, loaded only on /admin.
const ConsoleApp = lazy(() => import("./console/ConsoleApp"));
const isAdmin = window.location.pathname === "/admin" || window.location.pathname.startsWith("/admin/");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {isAdmin ? (
      <Suspense fallback={<p role="status" className="grid min-h-dvh place-items-center text-sm font-medium text-slate-600">Loading the officer console…</p>}>
        <ConsoleApp />
      </Suspense>
    ) : (
      <App />
    )}
  </StrictMode>,
);
