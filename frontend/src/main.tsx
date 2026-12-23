import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { reloadOnceForNewVersion } from "./components/PageBoundary";
import "./index.css";

// Vite reports a failed preload of a page's code (for example after a redeploy); fetch the current version once.
window.addEventListener("vite:preloadError", (e) => { if (reloadOnceForNewVersion()) e.preventDefault(); });

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
