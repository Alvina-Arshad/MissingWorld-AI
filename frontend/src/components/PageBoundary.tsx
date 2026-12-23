import { Component, Suspense, type ErrorInfo, type ReactNode } from "react";
import { RotateCcw } from "lucide-react";
import { Card, Empty, Spinner } from "./ui";

// A page's code is loaded on demand. After a redeploy, a tab opened earlier asks for file names that no longer
// exist, and the import fails. Reload once to fetch the current version; never loop.
const RELOAD_KEY = "mw.chunkReload";
export const isChunkError = (e: unknown) =>
  /dynamically imported module|Importing a module script failed|error loading dynamically imported module|Loading chunk|Unable to preload CSS/i
    .test(String((e as Error)?.message ?? e));

export function reloadOnceForNewVersion(): boolean {
  try {
    const last = Number(sessionStorage.getItem(RELOAD_KEY) || 0);
    if (Date.now() - last < 30_000) return false;
    sessionStorage.setItem(RELOAD_KEY, String(Date.now()));
  } catch { /* storage unavailable: still reload once per page load */ }
  window.location.reload();
  return true;
}

class Boundary extends Component<{ children: ReactNode }, { error: unknown }> {
  state = { error: null as unknown };
  static getDerivedStateFromError(error: unknown) { return { error }; }
  componentDidCatch(error: unknown, info: ErrorInfo) {
    if (isChunkError(error) && reloadOnceForNewVersion()) return;
    console.error("Page failed to render", error, info.componentStack);
  }
  render() {
    if (this.state.error == null) return this.props.children;
    const chunk = isChunkError(this.state.error);
    return (
      <Card>
        <Empty title={chunk ? "This page could not be loaded" : "Something went wrong on this page"}
          action={<div className="flex flex-wrap gap-2 justify-center">
            <button className="btn-primary" onClick={() => window.location.reload()}><RotateCcw size={15} />Reload</button>
            <a className="btn-secondary" href="/">Back to Overview</a></div>}>
          {chunk
            ? "The site was probably updated while this tab was open. Reloading fetches the current version."
            : "The rest of the app still works. Reload the page, or go back to the Overview."}
        </Empty>
      </Card>
    );
  }
}

/** Error boundary and loading state for one routed page. Key it by path so a new page starts clean. */
export default function PageBoundary({ children }: { children: ReactNode }) {
  return <Boundary><Suspense fallback={<div className="p-8"><Spinner /></div>}>{children}</Suspense></Boundary>;
}
