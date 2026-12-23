import { Bot,
  BookOpen, ChevronsLeft, ChevronsRight, Crosshair, Database, History, Swords, Wrench, FileCheck2, FileSearch, FileText, FlaskConical, Microscope, Blocks, GitBranch, Gauge, HelpCircle, Layers, LayoutDashboard,
  Menu, Network, PlayCircle, Route, Scale, Settings as SettingsIcon, ShieldCheck, SlidersHorizontal, Trophy, Users, X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import PageBoundary from "./PageBoundary";
import { useInv } from "../state/Investigation";
import { Logo } from "./Logo";
import { Modal, Toaster } from "./ui";
import { useTour } from "./Tour";

interface Item { to: string; label: string; icon: ReactNode }
const NAV: { section: string; items: Item[] }[] = [
  { section: "Investigate", items: [
    { to: "/", label: "Overview", icon: <LayoutDashboard size={16} /> },
    { to: "/investigate", label: "Autonomous Investigation", icon: <Bot size={16} /> },
    { to: "/data", label: "Data Workspace", icon: <Database size={16} /> },
    { to: "/investigator", label: "AI Claim Investigator", icon: <FileSearch size={16} /> },
    { to: "/multiclaim", label: "Multi-Claim Reality Engine", icon: <Layers size={16} /> },
    { to: "/graph", label: "Evidence Graph", icon: <Network size={16} /> },
    { to: "/verification", label: "Statistical Verification", icon: <ShieldCheck size={16} /> },
  ] },
  { section: "Analyze", items: [
    { to: "/population", label: "Population Explorer", icon: <Users size={16} /> },
    { to: "/reality", label: "Reality Split", icon: <GitBranch size={16} /> },
    { to: "/adversarial", label: "Adversarial Evidence", icon: <Swords size={16} /> },
    { to: "/tipping", label: "Tipping Point Lab", icon: <FlaskConical size={16} /> },
    { to: "/sensitivity", label: "Sensitivity Laboratory", icon: <SlidersHorizontal size={16} /> },
    { to: "/robustness", label: "Decision Robustness", icon: <Scale size={16} /> },
  ] },
  { section: "Decide", items: [
    { to: "/decision", label: "Decision Strategy", icon: <Route size={16} /> },
    { to: "/optimizer", label: "Evidence Optimizer", icon: <Crosshair size={16} /> },
    { to: "/repair", label: "Evidence Repair Studio", icon: <Wrench size={16} /> },
  ] },
  { section: "Research", items: [{ to: "/arena", label: "AI Challenge Arena", icon: <Trophy size={16} /> }, { to: "/reliability", label: "AI Reliability Lab", icon: <Microscope size={16} /> }, { to: "/builder", label: "Scenario Builder", icon: <Blocks size={16} /> }] },
  { section: "Verify & export", items: [
    { to: "/reports", label: "Integrity Reports", icon: <FileText size={16} /> },
    { to: "/certificates", label: "Proof Certificates", icon: <FileCheck2 size={16} /> },
    { to: "/replay", label: "Investigation Replay", icon: <History size={16} /> },
    { to: "/settings", label: "Settings", icon: <SettingsIcon size={16} /> },
    { to: "/methodology", label: "Help & Methodology", icon: <BookOpen size={16} /> },
  ] },
];
const ALL = NAV.flatMap((s) => s.items);

function SideNav({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  return (
    <div className="flex-1 min-h-0 overflow-y-auto flex flex-col">
    <nav aria-label="Primary" className="px-2 py-3">
      {NAV.map((sec) => (
        <div key={sec.section} className="mb-3 lg:mb-2">
          {!collapsed && <div className="px-2.5 pb-1 text-[0.6875rem] font-semibold tracking-wider text-muted uppercase">{sec.section}</div>}
          <ul>
            {sec.items.map((it) => (
              <li key={it.to}>
                <NavLink to={it.to} end={it.to === "/"} onClick={onNavigate} title={collapsed ? it.label : undefined}
                  className={({ isActive }) => `relative flex items-center gap-2.5 rounded-md px-2.5 h-9 lg:h-8 text-[0.8125rem] font-medium transition-colors ${
                    isActive ? "bg-brand-soft text-brand" : "text-ink2 hover:bg-subtle hover:text-ink"} ${collapsed ? "justify-center" : ""}`}>
                  {({ isActive }) => (<>
                    {isActive && <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-brand" aria-hidden />}
                    <span aria-hidden className="shrink-0">{it.icon}</span>
                    {collapsed ? <span className="sr-only">{it.label}</span> : <span className="truncate">{it.label}</span>}
                  </>)}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
    <Workspace collapsed={collapsed} />
    </div>
  );
}

function Workspace({ collapsed }: { collapsed: boolean }) {
  const { demoId, claim } = useInv();
  if (collapsed) return null;
  return (
    <div className="mx-3 mt-auto mb-3 rounded-md border border-line bg-subtle px-3 py-2">
      <div className="label">Workspace</div>
      <div className="text-[0.75rem] text-ink truncate font-medium">{demoId ? (demoId === "aldermoor" ? "Aldermoor demo (synthetic)" : "UCI controlled experiment") : claim ? "Custom investigation" : "No investigation"}</div>
      <div className="text-[0.6875rem] text-muted">Session data held in server memory</div>
    </div>
  );
}

export default function Layout() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("mw.nav") === "1");
  const [drawer, setDrawer] = useState(false);
  const [switchTo, setSwitchTo] = useState<string | null>(null);
  const loc = useLocation();
  const inv = useInv();
  const tour = useTour();
  useEffect(() => localStorage.setItem("mw.nav", collapsed ? "1" : "0"), [collapsed]);
  const firstRoute = useRef(true);
  useEffect(() => {
    setDrawer(false);
    // Move focus to the content on navigation, but not on first load, so "Skip to content" stays the first Tab stop.
    if (firstRoute.current) { firstRoute.current = false; return; }
    document.getElementById("main")?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [loc.pathname]);

  const current = ALL.find((i) => (i.to === "/" ? loc.pathname === "/" : loc.pathname.startsWith(i.to)));
  const section = NAV.find((s) => s.items.includes(current!))?.section;
  const obs = inv.datasets.find((d) => d.id === inv.mapping.observed_dataset_id);
  const ai = inv.config?.ai;
  const isDemo = inv.demoId !== null;
  const selectValue = inv.demoId ?? (inv.claim ? "custom" : "");

  const doSwitch = (id: string) => {
    inv.loadDemo(id).then(() => inv.toast("Investigation loaded")).catch((e) => inv.toast(e.message, "error"));
  };

  return (
    <div className="min-h-screen flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[70] btn-primary">Skip to content</a>
      <aside className={`hidden lg:flex flex-col shrink-0 border-r border-line bg-surface sticky top-0 h-screen transition-[width] ${collapsed ? "w-[64px]" : "w-[228px]"}`}>
        <div className={`h-[60px] flex items-center border-b border-line ${collapsed ? "justify-center px-2" : "px-4"}`}><Logo collapsed={collapsed} /></div>
        <SideNav collapsed={collapsed} />
        <button className="btn-ghost mx-2 mb-3 justify-start" onClick={() => setCollapsed((c) => !c)} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
          {collapsed ? <ChevronsRight size={16} /> : <><ChevronsLeft size={16} />Collapse</>}
        </button>
      </aside>

      {drawer && (
        <div className="lg:hidden fixed inset-0 z-50 flex" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="w-[260px] max-w-[85vw] bg-surface border-r border-line flex flex-col h-full">
            <div className="h-[60px] flex items-center justify-between px-4 border-b border-line">
              <Logo /><button className="btn-ghost btn-sm" onClick={() => setDrawer(false)} aria-label="Close navigation"><X size={16} /></button>
            </div>
            <SideNav collapsed={false} onNavigate={() => setDrawer(false)} />
          </div>
          <div className="flex-1 bg-[rgba(15,23,42,0.4)]" onClick={() => setDrawer(false)} />
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-[60px] sticky top-0 z-30 bg-surface border-b border-line flex items-center gap-2 sm:gap-3 px-2 sm:px-3 md:px-5">
          <button className="lg:hidden btn-ghost btn-sm" onClick={() => setDrawer(true)} aria-label="Open navigation"><Menu size={18} /></button>
          <nav aria-label="Breadcrumb" className="min-w-0 hidden sm:block">
            <ol className="flex items-center gap-1.5 text-[0.8125rem] text-muted">
              {section && <li className="hidden md:block">{section}</li>}
              {section && <li aria-hidden className="hidden md:block">/</li>}
              <li className="text-ink font-medium truncate" aria-current="page">{current?.label ?? "Page"}</li>
            </ol>
          </nav>
          <div className="hidden sm:block flex-1" />
          <label className="sr-only" htmlFor="inv-select">Investigation</label>
          <select id="inv-select" className="select h-8 min-w-0 flex-1 sm:flex-none sm:w-[220px] text-[0.75rem]" value={selectValue}
            onChange={(e) => { const v = e.target.value; if (!v || v === "custom") return; if (inv.hasUserWork) setSwitchTo(v); else doSwitch(v); }}>
            <option value="" disabled>Select investigation…</option>
            {inv.claim && !inv.demoId && <option value="custom">Custom investigation</option>}
            <option value="aldermoor">Aldermoor (synthetic)</option>
            <optgroup label="UCI Student Performance (public)">
              <option value="uci-mnar">UCI · outcome-dependent mask</option>
              <option value="uci-random">UCI · random mask</option>
            </optgroup>
            <optgroup label="UCI Adult income (public)">
              <option value="adult-mnar">Adult · outcome-dependent</option>
              <option value="adult-random">Adult · random</option>
            </optgroup>
            <optgroup label="UCI Bank Marketing (public)">
              <option value="bank-mnar">Bank · selective reporting</option>
              <option value="bank-random">Bank · random</option>
            </optgroup>
          </select>
          <div className="hidden xl:flex min-w-0 items-center gap-1.5 text-[0.75rem] text-ink2 max-w-[200px]" title={obs ? `Current observed dataset: ${obs.label}` : "Current observed dataset"}>
            <Database size={14} className="text-muted shrink-0" aria-hidden /><span className="truncate">{obs ? obs.label.replace(/\s*\([^)]*\)\s*$/, "") : "No dataset"}</span>
          </div>
          <span className={`hidden md:inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded px-2 h-7 text-[0.6875rem] font-medium border ${ai?.configured ? "border-[#C3DDD3] text-pos bg-[#E7F2EE]" : "border-line text-muted bg-subtle"}`}
            title={ai?.configured ? `Live AI configured: ${ai.provider} ${ai.model}. If its quota is used up the server falls back to: ${(ai.allowed_models ?? []).filter((m) => m !== ai.model).join(", ") || "none"}. Each result shows the model that actually answered.` : "No AI key configured on the server"}>
            <Gauge size={13} aria-hidden />{ai ? (ai.configured ? <>AI on<span className="hidden xl:inline">&nbsp;· {ai.model}</span></> : "AI offline") : "AI …"}
          </span>
          <span className={`hidden md:inline-flex shrink-0 whitespace-nowrap items-center rounded px-2 h-7 text-[0.6875rem] font-medium border ${isDemo ? "border-[#F1D9B5] text-warn bg-warnbg" : "border-line text-ink2 bg-subtle"}`}>
            {isDemo ? (inv.demoId === "aldermoor" ? "Synthetic demo data" : "Public data · controlled mask") : inv.claim ? "Your data" : "No data"}
          </span>
          <button className="btn-secondary btn-sm" onClick={tour.start}><PlayCircle size={15} /><span className="hidden sm:inline">Guided demo</span></button>
          <NavLink to="/methodology" className="btn-ghost btn-sm" aria-label="Help and methodology"><HelpCircle size={16} /></NavLink>
        </header>
        <main id="main" tabIndex={-1} className="flex-1 min-w-0 p-4 md:p-6 outline-none pb-40 sm:pb-24">
          <PageBoundary key={loc.pathname}><Outlet /></PageBoundary>
        </main>
      </div>
      <Modal open={switchTo !== null} onClose={() => setSwitchTo(null)} title="Replace current investigation?"
        footer={<>
          <button className="btn-secondary" onClick={() => setSwitchTo(null)}>Cancel</button>
          <button className="btn-primary" onClick={() => { const v = switchTo!; setSwitchTo(null); doSwitch(v); }}>Load investigation</button>
        </>}>
        <p>Your current claim, mapping and assumptions will be replaced. Uploaded files remain available in the Data Workspace.</p>
      </Modal>
      <Toaster />
    </div>
  );
}
