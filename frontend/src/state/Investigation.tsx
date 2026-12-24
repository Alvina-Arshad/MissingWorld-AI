import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "../lib/api";
import type {
  AgentResult, AnalysisResult, AppConfig, Assumptions, Claim, DataMapping, Dataset, DemoDetail, DocumentT, ExtractionResult, GroundTruth,
} from "../lib/types";

export const DEFAULT_ASSUMPTIONS: Assumptions = {
  missing_rate_min: 0, missing_rate_max: 1, assumed_missing_rate: null, group_bounds: [], treat_invalid_as_unknown: true, rounding_mode: "half_up",
};
export const EMPTY_MAPPING: DataMapping = {
  observed_dataset_id: null, observed_key: null, reference_dataset_id: null, reference_key: null, manual_population_total: null,
  manual_group_totals: {}, apply_filters_to_reference: true,
};

export interface Settings { highContrast: boolean; textScale: number; reducedMotion: boolean; decimals: number; model: string | null }
const DEFAULT_SETTINGS: Settings = { highContrast: false, textScale: 1, reducedMotion: false, decimals: 1, model: null };

export type Milestone = "evidence" | "claim" | "review" | "reproduce" | "unknowns" | "worlds" | "export";

export interface AutoInvRef { id: string; title: string; state: string; terminal: boolean }

interface Toast { id: number; text: string; kind: "ok" | "error" | "info" }

interface Ctx {
  config: AppConfig | null; configError: string | null;
  datasets: Dataset[]; documents: DocumentT[]; refreshLists: () => Promise<void>;
  demoId: string | null; documentId: string | null; setDocumentId: (id: string | null) => void;
  claim: Claim | null; setClaim: (c: Claim | null) => void; updateClaim: (p: Partial<Claim>) => void;
  candidates: Claim[]; setCandidates: (c: Claim[]) => void;
  mapping: DataMapping; setMapping: (p: Partial<DataMapping>) => void;
  assumptions: Assumptions; setAssumptions: (p: Partial<Assumptions>) => void; resetAssumptions: () => void;
  analysis: AnalysisResult | null; analyzing: boolean; analysisError: string | null; rerun: () => void;
  extraction: ExtractionResult | null; setExtraction: (e: ExtractionResult | null) => void;
  agent: AgentResult | null; setAgent: (a: AgentResult | null) => void;
  groundTruth: GroundTruth | null;
  loadDemo: (id: string) => Promise<void>; clearInvestigation: (serverToo?: boolean) => Promise<void>;
  hasUserWork: boolean;
  /** Autonomous Investigation (separate from the dataset investigation above): its server id and a short label. */
  autoInv: AutoInvRef | null; setAutoInv: (r: AutoInvRef | null) => void;
  /** Dataset investigation being switched (header shows a loading state). */
  switching: boolean;
  settings: Settings; setSettings: (p: Partial<Settings>) => void;
  milestones: Set<Milestone>; mark: (m: Milestone) => void;
  toasts: Toast[]; toast: (text: string, kind?: Toast["kind"]) => void; dismiss: (id: number) => void;
}

const C = createContext<Ctx | null>(null);

function load<T>(k: string, d: T): T {
  try { const v = localStorage.getItem(k); return v ? (JSON.parse(v) as T) : d; } catch { return d; }
}

export function InvestigationProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [documents, setDocuments] = useState<DocumentT[]>([]);
  const [demoId, setDemoId] = useState<string | null>(() => load("mw.demo", null));
  const [documentId, setDocumentId] = useState<string | null>(() => load("mw.doc", null));
  const [claim, setClaimS] = useState<Claim | null>(() => load("mw.claim", null));
  const [candidates, setCandidates] = useState<Claim[]>(() => load("mw.candidates", []));
  const [mapping, setMappingS] = useState<DataMapping>(() => load("mw.mapping", EMPTY_MAPPING));
  const [assumptions, setAssumptionsS] = useState<Assumptions>(() => load("mw.assumptions", DEFAULT_ASSUMPTIONS));
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [extraction, setExtraction] = useState<ExtractionResult | null>(null);
  const [agent, setAgent] = useState<AgentResult | null>(null);
  const [groundTruth, setGroundTruth] = useState<GroundTruth | null>(null);
  const [settings, setSettingsS] = useState<Settings>(() => ({ ...DEFAULT_SETTINGS, ...load("mw.settings", {}) }));
  const [milestones, setMilestones] = useState<Set<Milestone>>(() => new Set(load<Milestone[]>("mw.milestones", [])));
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [tick, setTick] = useState(0);
  const [autoInv, setAutoInvS] = useState<AutoInvRef | null>(() => load("mw.autoInv", null));
  const [switching, setSwitching] = useState(false);
  const seq = useRef(0);

  const toast = useCallback((text: string, kind: Toast["kind"] = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-3), { id, text, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5000);
  }, []);
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);

  const refreshLists = useCallback(async () => {
    const [d, docs] = await Promise.all([api.get<Dataset[]>("/api/datasets"), api.get<DocumentT[]>("/api/documents")]);
    setDatasets(d); setDocuments(docs);
  }, []);

  useEffect(() => {
    api.get<AppConfig>("/api/config").then(setConfig).catch((e: ApiError) => setConfigError(e.message));
    refreshLists().catch(() => undefined);
  }, [refreshLists]);

  // persistence
  useEffect(() => { localStorage.setItem("mw.demo", JSON.stringify(demoId)); }, [demoId]);
  useEffect(() => { localStorage.setItem("mw.doc", JSON.stringify(documentId)); }, [documentId]);
  useEffect(() => { localStorage.setItem("mw.claim", JSON.stringify(claim)); }, [claim]);
  useEffect(() => { localStorage.setItem("mw.candidates", JSON.stringify(candidates)); }, [candidates]);
  useEffect(() => { localStorage.setItem("mw.mapping", JSON.stringify(mapping)); }, [mapping]);
  useEffect(() => { localStorage.setItem("mw.assumptions", JSON.stringify(assumptions)); }, [assumptions]);
  useEffect(() => { localStorage.setItem("mw.milestones", JSON.stringify([...milestones])); }, [milestones]);
  useEffect(() => { localStorage.setItem("mw.autoInv", JSON.stringify(autoInv)); }, [autoInv]);
  useEffect(() => {
    localStorage.setItem("mw.settings", JSON.stringify(settings));
    const h = document.documentElement;
    h.classList.toggle("hc", settings.highContrast);
    h.classList.toggle("rm", settings.reducedMotion);
    h.style.setProperty("--text-scale", String(settings.textScale));
  }, [settings]);

  const mark = useCallback((m: Milestone) => setMilestones((s) => (s.has(m) ? s : new Set([...s, m]))), []);

  // deterministic analysis: runs only for a confirmed claim (review gate)
  useEffect(() => {
    if (!claim || claim.status !== "confirmed" || !mapping.observed_dataset_id || claim.claim_type === "unsupported") {
      setAnalysis(null); setAnalysisError(null); return;
    }
    const my = ++seq.current;
    setAnalyzing(true);
    const t = setTimeout(() => {
      api.analysis<AnalysisResult>({ claim, mapping, assumptions })
        .then((r) => { if (my === seq.current) { setAnalysis(r); setAnalysisError(null); } })
        .catch((e: ApiError) => { if (my === seq.current) { setAnalysis(null); setAnalysisError(e.message); } })
        .finally(() => { if (my === seq.current) setAnalyzing(false); });
    }, 200);
    return () => clearTimeout(t);
  }, [claim, mapping, assumptions, tick]);

  useEffect(() => {
    if (analysis?.verification.status === "observed_statistic_verified") mark("reproduce");
  }, [analysis, mark]);

  useEffect(() => {
    setGroundTruth(null);
    // controlled-masking demos on public data have hidden ground truth (shown only for comparison)
    if (demoId && /^(uci|adult|bank)-/.test(demoId)) api.get<GroundTruth>(`/api/demos/${demoId}/ground-truth`).then(setGroundTruth).catch(() => undefined);
  }, [demoId]);

  const setClaim = useCallback((c: Claim | null) => setClaimS(c), []);
  const updateClaim = useCallback((p: Partial<Claim>) => setClaimS((c) => (c ? { ...c, ...p } : c)), []);
  const setMapping = useCallback((p: Partial<DataMapping>) => setMappingS((m) => ({ ...m, ...p })), []);
  const setAssumptions = useCallback((p: Partial<Assumptions>) => setAssumptionsS((a) => ({ ...a, ...p })), []);
  const resetAssumptions = useCallback(() => setAssumptionsS(DEFAULT_ASSUMPTIONS), []);
  const setSettings = useCallback((p: Partial<Settings>) => setSettingsS((s) => ({ ...s, ...p })), []);

  const setAutoInv = useCallback((r: AutoInvRef | null) => setAutoInvS(r), []);

  const loadDemo = useCallback(async (id: string) => {
    setSwitching(true);
    const d = await api.get<DemoDetail>(`/api/demos/${id}`).finally(() => setSwitching(false));
    setDemoId(id); setDocumentId(d.document_id); setClaimS(d.claim); setCandidates([d.claim]); setMappingS({ ...EMPTY_MAPPING, ...d.mapping });
    setAssumptionsS(DEFAULT_ASSUMPTIONS); setExtraction(null); setAgent(null); setMilestones(new Set(["evidence", "claim"]));
    await refreshLists();
  }, [refreshLists]);

  const clearInvestigation = useCallback(async (serverToo = false) => {
    if (serverToo) await api.del("/api/session").catch(() => undefined);
    setDemoId(null); setDocumentId(null); setClaimS(null); setCandidates([]); setMappingS(EMPTY_MAPPING); setAssumptionsS(DEFAULT_ASSUMPTIONS);
    setExtraction(null); setAgent(null); setAnalysis(null); setMilestones(new Set()); setAutoInvS(null);
    await refreshLists().catch(() => undefined);
  }, [refreshLists]);

  const hasUserWork = useMemo(() => {
    const own = datasets.some((d) => !d.builtin) || documents.some((d) => !d.builtin);
    return own || (claim !== null && demoId === null);
  }, [datasets, documents, claim, demoId]);

  const value: Ctx = {
    config, configError, datasets, documents, refreshLists, demoId, documentId, setDocumentId, claim, setClaim, updateClaim,
    candidates, setCandidates, mapping, setMapping, assumptions, setAssumptions, resetAssumptions, analysis, analyzing, analysisError,
    rerun: () => setTick((t) => t + 1), extraction, setExtraction, agent, setAgent, groundTruth, loadDemo, clearInvestigation, hasUserWork,
    autoInv, setAutoInv, switching,
    settings, setSettings, milestones, mark, toasts, toast, dismiss,
  };
  return <C.Provider value={value}>{children}</C.Provider>;
}

export function useInv(): Ctx {
  const v = useContext(C);
  if (!v) throw new Error("useInv outside provider");
  return v;
}
