// Devpost gallery: composes the designed images (cover, results, architecture, mobile) from real
// captures and verified benchmark figures, then copies the app captures under their final names.
// Every image is 1800x1200 (3:2). Usage: node scripts/gallery-compose.mjs  (after gallery-capture.mjs)
import { chromium } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "../..");
const RAW = path.join(root, "docs/devpost/gallery/raw");
const OUT = path.join(root, "docs/devpost/gallery");
const RES = path.join(root, "benchmarks/results");
const uri = (f) => "data:image/png;base64," + fs.readFileSync(path.join(RAW, f)).toString("base64");
const svgUri = (f) => "data:image/svg+xml;base64," + fs.readFileSync(f).toString("base64");

// Figures are read from the result files, not typed in.
const live = JSON.parse(fs.readFileSync(path.join(RES, "p3_live_20261221T225639Z.json"), "utf8"));
const det = JSON.parse(fs.readFileSync(path.join(RES, "p3_benchmarks.json"), "utf8"));
const p2 = JSON.parse(fs.readFileSync(path.join(RES, "reliability_live_20261220T214728Z.json"), "utf8"));
const C = live.conditions.C.rescored_2026_12_22.score, A = live.conditions.A.rescored_2026_12_22.score;
const D = det.scenarios.condition_D.aggregate, comp = det.compiler_reference, cons = det.consistency.totals;
const p2a = p2.conditions.unassisted, p2b = p2.conditions.assisted;
const tokens = (cond) => Object.values(live.conditions[cond].runs).reduce((s, r) => s + (r.ai_calls || []).reduce((t, a) => t + (a.usage?.total_tokens || 0), 0), 0);
const contraRows = (cond) => live.conditions[cond].score.rows.filter((r) => r.expected === "contradiction");
const fig = {
  cCorrect: C.correct, aCorrect: A.correct, n: C.attempted, aUnanswered: A.failed,
  cContra: C.contradiction_detection.hit, contraN: contraRows("C").length,
  aContra: contraRows("A").filter((r) => r.got === "contradiction").length,
  aContraUnanswered: contraRows("A").filter((r) => !r.completed).length,
  cFalse: C.false_contradictions, aFalse: A.false_contradictions,
  cUnsup: C.unsupported_conclusions, aUnsup: A.unsupported_conclusions,
  cTok: Math.round(tokens("C") / C.attempted),
  dCorrect: D.correct, dN: D.attempted, compM: comp.matches, compN: comp.cases, compCmp: comp.comparisons,
  consPass: cons.pass, consFail: cons.fail, consInv: det.consistency.investigations,
  p2aC: Math.round(p2a.verdict_accuracy * p2a.runs), p2aN: p2a.runs, p2bC: Math.round(p2b.verdict_accuracy * p2b.runs), p2bN: p2b.runs,
  p2aU: p2a.unsupported_conclusions, p2bU: p2b.unsupported_conclusions,
};
const fmt = (n) => n.toLocaleString("en-US");
const pct = (a, b) => Math.round((100 * a) / b);

const LOGO = `<svg viewBox="0 0 32 32" width="64" height="64" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#FFFFFF" fill-opacity="0.12"/><path d="M16 6.5a9.5 9.5 0 0 0 0 19z" fill="#FFFFFF"/><path d="M16 6.5a9.5 9.5 0 0 1 0 19" fill="none" stroke="#FFFFFF" stroke-width="1.8" stroke-dasharray="2.2 2.2" stroke-linecap="round"/><circle cx="20.2" cy="12.6" r="1.3" fill="#A3CABC"/><circle cx="21.6" cy="17" r="1.3" fill="#D7A5A0"/><circle cx="19.4" cy="21" r="1.3" fill="#A3CABC"/></svg>`;
const BASE_CSS = `*{box-sizing:border-box;margin:0;padding:0}html,body{width:1500px;height:1000px;overflow:hidden}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#1E293B;background:#F5F7FA;-webkit-font-smoothing:antialiased}`;

const cover = `<style>${BASE_CSS}
body{background:radial-gradient(1200px 800px at 85% 20%,#2E5E7E 0%,#163449 55%,#0E2536 100%);color:#fff}
.l{position:absolute;left:84px;top:96px;width:640px}
.brand{display:flex;align-items:center;gap:18px;font-size:30px;font-weight:650;letter-spacing:-.2px}
.brand small{display:block;font-size:17px;font-weight:450;color:#B9CCDB;letter-spacing:0}
h1{margin-top:64px;font-size:56px;line-height:1.08;font-weight:720;letter-spacing:-1.2px}
h1 em{font-style:normal;color:#A3CABC}
p.s{margin-top:26px;font-size:21px;line-height:1.5;color:#D3E0EA}
.chips{margin-top:40px;display:flex;flex-wrap:wrap;gap:10px}
.chip{border:1px solid rgba(255,255,255,.28);border-radius:999px;padding:8px 16px;font-size:16px;color:#E6EEF4;background:rgba(255,255,255,.06)}
.foot{position:absolute;left:84px;bottom:64px;font-size:17px;color:#9FB6C8}
.foot b{color:#fff;font-weight:600}
.win{position:absolute;left:790px;top:120px;width:660px;border-radius:14px;overflow:hidden;box-shadow:0 30px 80px rgba(0,0,0,.45);border:1px solid rgba(255,255,255,.18)}
.win img{display:block;width:100%}
.bar{height:30px;background:#E9EEF3;display:flex;align-items:center;gap:7px;padding-left:14px}.bar i{width:11px;height:11px;border-radius:50%;background:#C9D3DD}
.crop{position:absolute;left:730px;top:610px;width:740px;height:210px;border-radius:12px;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,.5);border:1px solid rgba(255,255,255,.25);background:#fff}
.crop img{position:absolute;width:${Math.round(1800 * 0.71)}px;left:${-Math.round(730 * 0.71)}px;top:${-Math.round(358 * 0.71)}px}
</style>
<div class="l">
  <div class="brand">${LOGO}<div>MissingWorld AI<small>Evidence Intelligence &amp; Decision Integrity</small></div></div>
  <h1>An AI agent that finds what a report's numbers <em>cannot support</em>, and proves it.</h1>
  <p class="s">Gemini extracts every claim from a report. Exact solvers check the claims together, find contradictions and the hidden outcomes that would reverse the decision. Every result is a signed certificate that anyone can verify.</p>
  <div class="chips"><span class="chip">Gemini, schema-bound</span><span class="chip">Z3 + exact arithmetic</span><span class="chip">29 typed agent tools</span><span class="chip">8 cross-engine checks</span><span class="chip">Ed25519-signed proofs</span></div>
</div>
<div class="win"><div class="bar"><i></i><i></i><i></i></div><img src="${uri("02-verdict.png")}"></div>
<div class="crop"><img src="${uri("02-verdict.png")}"></div>
<div class="foot"><b>missingworld-ai.onrender.com</b> · open source (MIT)</div>`;

const bar = (label, val, n, color, note = "") => {
  const w = n ? (560 * val) / n : 0;
  return `<div class="row"><div class="lab">${label}</div><div class="track"><div class="fill" style="width:${Math.max(w, 4)}px;background:${color}"></div></div><div class="val"><b>${val}</b> of ${n}${note ? `<span>${note}</span>` : ""}</div></div>`;
};
const NAVY = "#244B65", PURPLE = "#8A6A9E";
const results = `<style>${BASE_CSS}
.wrap{padding:60px 72px}
h1{font-size:40px;font-weight:720;letter-spacing:-.6px}
.sub{margin-top:8px;font-size:19px;color:#526174}
.grid{margin-top:34px;display:grid;grid-template-columns:1.55fr 1fr;gap:24px}
.card{background:#fff;border:1px solid #DCE4ED;border-radius:14px;padding:28px 32px}
.tag{display:inline-block;font-size:13px;font-weight:650;letter-spacing:.6px;text-transform:uppercase;padding:5px 10px;border-radius:6px}
.live{background:#E4EDF5;color:#18384F}.det{background:#E6F2EE;color:#1D5A4B}.hist{background:#F1F5F9;color:#526174}
h2{margin-top:14px;font-size:24px;font-weight:680}
.meta{margin-top:4px;font-size:15px;color:#64748B}
.legend{margin-top:18px;display:flex;gap:22px;font-size:15px;color:#334155}.legend i{display:inline-block;width:14px;height:14px;border-radius:3px;vertical-align:-2px;margin-right:7px}
.metric{margin-top:22px;font-size:17px;font-weight:620}
.row{display:grid;grid-template-columns:130px 560px 1fr;align-items:center;gap:14px;margin-top:9px}
.lab{font-size:15px;color:#526174}.track{height:22px;background:#F1F5F9;border-radius:4px;overflow:hidden}.fill{height:100%;border-radius:0 4px 4px 0}
.val{font-size:16px;color:#334155;white-space:nowrap}.val b{font-size:18px;color:#1E293B}.val span{display:block;font-size:13px;color:#64748B}
.also{margin-top:24px;padding-top:16px;border-top:1px solid #E6ECF2;font-size:15.5px;color:#334155;line-height:1.75}
.big{margin-top:16px}.big div{margin-top:14px}.big b{display:block;font-size:34px;font-weight:740;color:#1D5A4B;line-height:1.1}.big span{display:block;font-size:15.5px;color:#334155;line-height:1.35;margin-top:2px}
.hist2{margin-top:24px}.hist2 b{font-size:30px;font-weight:720;color:#334155}
.read{margin-top:22px;background:#E4EDF5;border-radius:10px;padding:16px 20px;font-size:16.5px;line-height:1.5;color:#18384F}
.disc{position:absolute;left:72px;right:72px;bottom:38px;font-size:15px;color:#526174}
</style>
<div class="wrap">
  <h1>What we measured</h1>
  <div class="sub">Same frozen scenarios, the same model with and without MissingWorld, scored against brute-force ground truth.</div>
  <div class="grid">
    <div class="card">
      <span class="tag live">Live AI · 2026-12-21</span>
      <h2>Gemini alone vs. the MissingWorld pipeline</h2>
      <div class="meta">gemini-3.5-flash-lite · ${fig.n} frozen developer-authored scenarios</div>
      <div class="legend"><span><i style="background:${NAVY}"></i>MissingWorld pipeline</span><span><i style="background:${PURPLE}"></i>Gemini alone</span></div>
      <div class="metric">Correct verdict</div>
      ${bar("Pipeline", fig.cCorrect, fig.n, NAVY)}
      ${bar("Alone", fig.aCorrect, fig.n, PURPLE, `${fig.aUnanswered} unanswered (rate-limited)`)}
      <div class="metric">Contradictions found</div>
      ${bar("Pipeline", fig.cContra, fig.contraN, NAVY)}
      ${bar("Alone", fig.aContra, fig.contraN, PURPLE, `${fig.aContraUnanswered} unanswered`)}
      <div class="also">False contradictions: pipeline <b>${fig.cFalse}</b>, alone <b>${fig.aFalse}</b> · Unsupported conclusions: pipeline <b>${fig.cUnsup}</b>, alone <b>${fig.aUnsup}</b><br>
      Pipeline cost: about ${fmt(fig.cTok)} tokens per scenario. Its 7 misses: 5 rounded-percentage cases (a documented schema limit) and 2 scope readings.</div>
      <div class="read"><b>Reading:</b> overall accuracy is about the same. The gain is in what matters for audits: every contradiction found, no false alarms, and every number traced to a tool result and certified.</div>
    </div>
    <div style="display:flex;flex-direction:column;gap:24px">
      <div class="card">
        <span class="tag det">Deterministic · reproducible</span>
        <h2>Engines, no AI</h2>
        <div class="big">
          <div><b>${fig.dCorrect}/${fig.dN}</b><span>correct verdicts with the reference extraction</span></div>
          <div><b>${fig.compM}/${fig.compN}</b><span>compiler cases equal to brute-force enumeration (${fmt(fig.compCmp)} comparisons)</span></div>
          <div><b>${fmt(fig.consPass)}</b><span>cross-engine checks passed, <strong>${fig.consFail}</strong> failed, over ${fig.consInv} investigations</span></div>
        </div>
      </div>
      <div class="card">
        <span class="tag hist">Historical · 2026-12-20</span>
        <h2>Earlier version, single claims</h2>
        <div class="hist2"><b>${pct(fig.p2aC, fig.p2aN)}% → ${pct(fig.p2bC, fig.p2bN)}%</b></div>
        <div class="meta" style="font-size:15.5px;color:#334155;margin-top:6px">correct verdicts (${fig.p2aC}/${fig.p2aN} → ${fig.p2bC}/${fig.p2bN}); unsupported conclusions ${fig.p2aU} → ${fig.p2bU}</div>
      </div>
    </div>
  </div>
</div>
<div class="disc">All scenarios are synthetic and were written by the developer, so this is not an independent evaluation. Raw outputs, hashes and scorers are in benchmarks/results/.</div>`;

const arch = `<style>${BASE_CSS}
.card{position:absolute;left:30px;top:50px;width:1440px;height:900px;background:#F8FAFC;border:1px solid #DCE4ED;border-radius:16px;overflow:hidden;display:flex;align-items:center;justify-content:center}
.card img{width:1400px}
</style><div class="card"><img src="${svgUri(path.join(root, "docs/architecture-final.svg"))}"></div>`;

const phone = (f) => `<div class="ph"><img src="${uri(f)}"></div>`;
const mobile = `<style>${BASE_CSS}
.t{position:absolute;left:0;right:0;top:34px;text-align:center}
h1{font-size:38px;font-weight:720;letter-spacing:-.6px}
p{margin-top:8px;font-size:18px;color:#526174}
.phones{position:absolute;left:0;right:0;top:150px;display:flex;justify-content:center;gap:44px}
.ph{width:378px;border-radius:40px;background:#0F172A;padding:9px;box-shadow:0 20px 50px rgba(15,23,42,.22)}
.ph img{display:block;width:360px;height:auto;border-radius:31px}
</style>
<div class="t"><h1>The whole investigation works on a phone</h1><p>The same production build at 390 px wide: start screen, verdict with its key numbers, cross-engine checks and signed certificates.</p></div>
<div class="phones">${phone("m0-overview.png")}${phone("m1-verdict.png")}${phone("m2-checks.png")}</div>`;

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1500, height: 1000 }, deviceScaleFactor: 1.2 });
const page = await ctx.newPage();
for (const [name, html] of [["01-cover", cover], ["07-results", results], ["08-architecture", arch], ["15-mobile", mobile]]) {
  await page.setContent(`<!doctype html><html lang="en"><head><meta charset="utf-8"></head><body>${html}</body></html>`, { waitUntil: "load" });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(OUT, `${name}.png`) });
  console.log(name);
}
await browser.close();
for (const f of ["02-verdict", "03-contradiction", "04-constraints", "05-material-question", "06-checks-certificates", "09-multiclaim",
  "10-adversarial", "11-decision", "12-sensitivity", "13-certificates-tamper", "14-reliability"]) {
  fs.copyFileSync(path.join(RAW, `${f}.png`), path.join(OUT, `${f}.png`));
}
console.log(JSON.stringify(fig));
