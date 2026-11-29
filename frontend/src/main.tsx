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
import LandingPage, { COMPLAINT_PATH, STAFF_PATH } from "./landing/LandingPage";

// "/" is the public landing page (static, in the main bundle so it paints at once).
// The citizen chat (/complaint) and the national console (/admin) are separate bundles loaded on demand.
const App = lazy(() => import("./App"));
const ConsoleApp = lazy(() => import("./console/ConsoleApp"));

const path = window.location.pathname;
const under = (base: string) => path === base || path.startsWith(`${base}/`);

function Loading({ children }: { children: string }) {
  return (
    <p role="status" className="grid min-h-dvh place-items-center text-sm font-medium text-slate-600">
      {children}
    </p>
  );
}

function Root() {
  if (under(STAFF_PATH)) {
    return (
      <Suspense fallback={<Loading>Loading the officer console…</Loading>}>
        <ConsoleApp />
      </Suspense>
    );
  }
  if (under(COMPLAINT_PATH)) {
    return (
      <Suspense fallback={<Loading>Loading Shikayat Saathi…</Loading>}>
        <App />
      </Suspense>
    );
  }
  return <LandingPage />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
