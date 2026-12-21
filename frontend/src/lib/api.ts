import type { AnalysisRequest } from "./types";

// Split hosting: the static frontend on Deployxa calls the API on Render (CORS allows only that origin).
// Everywhere else (Render, Docker, local, CI) the API is same-origin unless VITE_API_BASE is set at build time.
const SPLIT_HOSTS: Record<string, string> = { "missingworld-ai.deployxa.online": "https://missingworld-ai.onrender.com" };
const host = typeof window !== "undefined" ? window.location.hostname : "";
export const API_BASE = ((import.meta.env.VITE_API_BASE as string | undefined) || SPLIT_HOSTS[host] || "").replace(/\/$/, "");
const BASE = API_BASE;

function sessionId(): string {
  let s = localStorage.getItem("mw.session");
  if (!s) {
    s = (crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36)).replace(/[^a-zA-Z0-9-]/g, "");
    localStorage.setItem("mw.session", s);
  }
  return s;
}

export class ApiError extends Error {
  constructor(public kind: string, message: string, public status: number) { super(message); }
}

async function req<T>(method: string, path: string, body?: unknown, raw: boolean | "blob" = false): Promise<T> {
  const headers: Record<string, string> = { "X-MW-Session": sessionId() };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  let r: Response;
  try {
    r = await fetch(`${BASE}${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError("network", "Cannot reach the MissingWorld server. Check your connection and retry.", 0);
  }
  if (!r.ok) {
    let kind = "error", message = `Request failed (HTTP ${r.status}).`;
    try { const j = await r.json(); kind = j.error ?? kind; message = j.message ?? j.detail ?? message; } catch { /* non-JSON */ }
    throw new ApiError(kind, message, r.status);
  }
  return (raw === "blob" ? r.blob() : raw ? r.text() : r.json()) as Promise<T>;
}

export const api = {
  get: <T,>(p: string) => req<T>("GET", p),
  post: <T,>(p: string, b?: unknown) => req<T>("POST", p, b),
  patch: <T,>(p: string, b?: unknown) => req<T>("PATCH", p, b),
  del: <T,>(p: string) => req<T>("DELETE", p),
  text: (p: string, b?: unknown) => req<string>("POST", p, b, true),
  blob: (p: string, b?: unknown) => req<Blob>("POST", p, b, "blob"),
  analysis: <T,>(r: AnalysisRequest) => req<T>("POST", "/api/analysis", r),
};

export function download(filename: string, content: string | Blob, type = "text/plain") {
  const blob = content instanceof Blob ? content : new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
