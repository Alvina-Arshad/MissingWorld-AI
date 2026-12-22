// Judges' PDF: docs/devpost/MissingWorld_AI_Alvina_SLAY_HACKS_2026.pdf (A4 landscape).
// Uses the production gallery captures and reads benchmark figures from benchmarks/results/.
// Usage: node scripts/judges-pdf.mjs  (after gallery-capture.mjs and gallery-compose.mjs)
import { chromium } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "../..");
const G = path.join(root, "docs/devpost/gallery");
const RES = path.join(root, "benchmarks/results");
const OUT = path.join(root, "docs/devpost/MissingWorld_AI_Alvina_SLAY_HACKS_2026.pdf");
const img = (f) => "data:image/png;base64," + fs.readFileSync(path.join(G, f)).toString("base64");
const J = (f) => JSON.parse(fs.readFileSync(path.join(RES, f), "utf8"));

const live = J("p3_live_20261221T225639Z.json"), det = J("p3_benchmarks.json"), p2 = J("reliability_live_20261220T214728Z.json");
const perf = J("p3_performance_production.json");
const C = live.conditions.C.rescored_2026_12_22.score, A = live.conditions.A.rescored_2026_12_22.score;
const D = det.scenarios.condition_D.aggregate, comp = det.compiler_reference, cons = det.consistency;
const p2a = p2.conditions.unassisted, p2b = p2.conditions.assisted;
const rows = (c) => live.conditions[c].score.rows;
const aContra = rows("A").filter((r) => r.expected === "contradiction");
const tokC = Object.values(live.conditions.C.runs).reduce((s, r) => s + (r.ai_calls || []).reduce((t, a) => t + (a.usage?.total_tokens || 0), 0), 0);
const f = (n) => n.toLocaleString("en-US");
const seqMedian = (perf.sequential?.p50_ms / 1000).toFixed(1);

const COMMIT = process.env.MW_COMMIT || "8f1e592";
const PROD = "https://missingworld-ai.onrender.com";
const REPO = "https://github.com/Alvina-Arshad/MissingWorld-AI";
const DX = "https://missingworld-ai.deployxa.online";

const css = `
@page{size:297mm 210mm;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#1E293B;-webkit-font-smoothing:antialiased;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.pg{width:297mm;height:210mm;position:relative;overflow:hidden;page-break-after:always;background:#F5F7FA;padding:15mm 17mm 14mm}
.pg:last-child{page-break-after:auto}
.k{font-size:9.5pt;font-weight:700;letter-spacing:.9pt;text-transform:uppercase;color:#244B65}
h1{font-size:25pt;font-weight:740;letter-spacing:-.4pt;line-height:1.12;margin-top:3mm}
h2{font-size:13pt;font-weight:700;margin-bottom:1.6mm}
p,li{font-size:10.6pt;line-height:1.48;color:#334155}
.lead{font-size:12pt;line-height:1.5;color:#334155;margin-top:3.5mm;max-width:225mm}
ul{padding-left:4.6mm}li{margin-top:1.1mm}
b,strong{color:#1E293B}
.card{background:#fff;border:1px solid #DCE4ED;border-radius:3.2mm;padding:5mm 5.6mm}
.shot{display:block;border:1px solid #DCE4ED;border-radius:2.4mm;box-shadow:0 1.2mm 4mm rgba(15,23,42,.08);background:#fff}
.foot{position:absolute;left:17mm;right:17mm;bottom:6.5mm;display:flex;justify-content:space-between;font-size:8pt;color:#64748B}
.num{font-size:19pt;font-weight:750;color:#244B65;line-height:1.05}
.tag{display:inline-block;font-size:7.6pt;font-weight:700;letter-spacing:.5pt;text-transform:uppercase;padding:.8mm 2mm;border-radius:1.2mm}
.t-live{background:#E4EDF5;color:#18384F}.t-det{background:#E6F2EE;color:#1D5A4B}.t-hist{background:#EEF1F5;color:#526174}.t-dev{background:#FFF4E5;color:#7A4A1C}
table{border-collapse:collapse;width:100%;font-size:9.6pt}
th{text-align:left;font-weight:650;color:#526174;border-bottom:1px solid #DCE4ED;padding:1.6mm 2mm}
td{border-bottom:1px solid #EEF2F6;padding:1.6mm 2mm;vertical-align:top;color:#334155}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:8.8pt;background:#EEF2F6;border-radius:1mm;padding:.2mm 1.2mm;color:#1E293B}
pre{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:8.6pt;line-height:1.5;background:#0F2536;color:#E2EAF1;border-radius:2.4mm;padding:3.6mm 4mm;white-space:pre-wrap}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:6mm}
.grid3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:5mm}
.step{display:flex;gap:3mm;align-items:flex-start;margin-top:3mm}
.dot{flex:none;width:7mm;height:7mm;border-radius:50%;background:#244B65;color:#fff;font-weight:700;font-size:10pt;display:flex;align-items:center;justify-content:center}
`;

const foot = (n) => `<div class="foot"><span>MissingWorld AI · Evidence Intelligence &amp; Decision Integrity · SLAY HACKS 2026</span><span>${n}</span></div>`;
const pages = [];

// 1 Cover
pages.push(`<div class="pg" style="padding:0;background:#0E2536">
<img src="${img("01-cover.png")}" style="width:297mm;height:198mm;display:block;object-fit:cover">
<div style="position:absolute;left:0;right:0;bottom:0;height:12mm;background:#0B1F2E;color:#B9CCDB;font-size:9pt;display:flex;align-items:center;justify-content:space-between;padding:0 17mm">
<span><b style="color:#fff">Live:</b> ${PROD.replace("https://", "")} &nbsp;·&nbsp; <b style="color:#fff">Code:</b> github.com/Alvina-Arshad/MissingWorld-AI</span><span>Judges' brief · Alvina · release v1.0.0-competition (commit ${COMMIT}) · December 2026</span></div></div>`);

// 2 Problem and idea
pages.push(`<div class="pg">
<div class="k">The problem</div>
<h1>A report's numbers can all be correct, and its conclusion still unsupported.</h1>
<p class="lead">"94% of respondents were satisfied, so 92% of our students are satisfied." That only holds if the 1,800 students who never answered look like the 600 who did. Several figures in one report can also quietly contradict each other. Language models are fluent at summarising such reports, and just as fluent when the arithmetic doesn't hold.</p>
<div class="grid3" style="margin-top:8mm">
<div class="card"><div class="k">1 · AI proposes</div><h2 style="margin-top:2mm">Gemini reads the report</h2><p>It extracts every numeric claim into a typed schema, each with a verbatim quote. The document is treated as data: instruction-like text is flagged and never followed.</p></div>
<div class="card"><div class="k">2 · Mathematics decides</div><h2 style="margin-top:2mm">Exact engines do all the reasoning</h2><p>A compiler turns the claims into integer constraints, and Z3 with exact rational arithmetic proves contradictions, bounds, tipping points and the worlds that would reverse the decision.</p></div>
<div class="card"><div class="k">3 · Anyone can check</div><h2 style="margin-top:2mm">Results ship as signed proofs</h2><p>Every number in the report is traced to the tool that computed it. Results are issued as Ed25519-signed certificates that a short standard-library Python program verifies, without trusting the server.</p></div>
</div>
<div class="card" style="margin-top:6mm;display:flex;gap:8mm;align-items:center">
<div style="flex:none"><div class="num">${C.contradiction_detection.hit}/${C.contradiction_detection.n}</div><p style="font-size:9pt">contradictions found live<br>(Gemini alone: ${aContra.filter((r) => r.got === "contradiction").length} of ${aContra.length})</p></div>
<div style="flex:none"><div class="num">${D.correct}/${D.attempted}</div><p style="font-size:9pt">deterministic verdicts,<br>reference extraction</p></div>
<div style="flex:none"><div class="num">${f(cons.totals.pass)}</div><p style="font-size:9pt">cross-engine checks passed,<br>${cons.totals.fail} failed</p></div>
<div style="flex:none"><div class="num">${comp.matches}/${comp.cases}</div><p style="font-size:9pt">compiler cases equal to<br>brute-force enumeration</p></div>
<p style="font-size:9pt;color:#64748B">All scenarios are synthetic and written by the developer, so this is not an independent evaluation. Details on page 7.</p>
</div>
${foot(2)}</div>`);

// 3 Innovations
const inn = [
  ["Typed document-to-constraint compiler", "AI output never executes. Each statement must be grounded in a verbatim quote with a matching number, typed into one of six quantities, and compiled to exact constraints. Anything ambiguous is rejected or asked about, never approximated. A denominator safeguard catches \"90% of customers\" when only some customers answered."],
  ["Questions only when they matter", "Every open modelling choice (who a percentage refers to, whether groups overlap, rounding) is solved both ways. The user is asked only if the answer changes. Otherwise the choice is recorded as a visible assumption."],
  ["Autonomous, bounded Evidence Discovery Agent", "A state machine with 18 states and at most 60 steps runs 29 typed tools: consistency, minimal conflicts, minimum corrections, bounds, pass/fail worlds, adversarial counterexamples, tipping points, sensitivity, evidence collection and decision strategy. It pauses for a person at the two points where judgement is needed."],
  ["Engines that check each other", "8 cross-engine checks compare independent computations of the same quantity, for example the tipping point against the threshold re-checked with exact arithmetic, or collection costs recomputed. Disagreements are shown, never hidden: 0 in 200 full benchmark runs."],
  ["Proofs anyone can verify", "Certificates carry witness worlds, Farkas infeasibility proofs and a SHA-256 digest, signed with Ed25519 (RFC 8032). The standalone verifier uses only the Python standard library and says exactly which parts it re-checked and which the solver reported."],
  ["Adversarial view of missing data", "Instead of one imputed answer, MissingWorld finds the smallest set of unknown outcomes whose values would flip the decision, proves it minimal, and costs the cheapest evidence collection that could settle it."],
];
pages.push(`<div class="pg">
<div class="k">What is new</div><h1>Six things MissingWorld does that a chatbot can't</h1>
<div class="grid3" style="margin-top:7mm;grid-template-rows:1fr 1fr;height:142mm">
${inn.map(([t, d], i) => `<div class="card"><div class="dot" style="margin-bottom:3mm">${i + 1}</div><h2>${t}</h2><p style="font-size:10pt">${d}</p></div>`).join("")}
</div>${foot(3)}</div>`);

// 4 Architecture
pages.push(`<div class="pg">
<div class="k">Architecture</div><h1>AI proposes, the compiler validates, engines prove, a person decides</h1>
<img class="shot" src="${img("08-architecture.png")}" style="width:205mm;margin-top:5mm;float:left">
<div style="margin-left:212mm;margin-top:5mm">
<h2>Boundaries</h2>
<ul><li><b>Gemini</b> (gemini-3.5-flash-lite on the public site) is called with a JSON schema. It never sees results it could rewrite, and never runs code.</li>
<li><b>Nothing AI-written executes</b>: no Python, SQL, shell or raw Z3. Only typed constraints are compiled.</li>
<li><b>Two human checkpoints</b>: confirm the constraint model; choose a hypothetical correction or stop.</li>
<li><b>Server:</b> FastAPI, Pydantic, Z3, pandas, DuckDB. <b>Frontend:</b> React, TypeScript, 24 pages.</li>
<li><b>Hosting:</b> Render (Docker). The Deployxa-hosted frontend calls the same Render API.</li></ul></div>
${foot(4)}</div>`);

// 5 Case study I
pages.push(`<div class="pg">
<div class="k">Signature case study · synthetic Halvern Institute report</div><h1>The report contradicts itself, and the agent proves it</h1>
<div style="display:grid;grid-template-columns:168mm 1fr;gap:7mm;margin-top:5mm">
<img class="shot" src="${img("03-contradiction.png")}" style="width:168mm">
<div>
<p>The report says 2,400 students were enrolled and 600 responded. It then gives satisfied counts for three faculties and finally says <i>"Overall, 94% of respondents were satisfied … this means that 92% of our students are satisfied."</i></p>
<div class="step"><div class="dot">1</div><p>The agent extracts <b>24 statements</b>, each with its quote, and the user confirms the constraint model.</p></div>
<div class="step"><div class="dot">2</div><p>Z3 proves the figures inconsistent. The faculty counts and the attached response data give 552 satisfied of 600 (92%), but the report states 94%. The minimal conflict is <b>s2, s15, d_students_y</b>.</p></div>
<div class="step"><div class="dot">3</div><p>The agent finds the <b>smallest hypothetical correction</b> (s15: 94% → 92%) and asks the user how to continue. Corrections are labelled hypothetical everywhere; the original evidence is never changed.</p></div>
<div class="step"><div class="dot">4</div><p>It also flags the second sentence: "92% of our students" generalises from 600 respondents to all 2,400.</p></div>
</div></div>${foot(5)}</div>`);

// 6 Case study II
pages.push(`<div class="pg">
<div class="k">Signature case study · continued</div><h1>What would have to be true for the decision to hold</h1>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:6mm;margin-top:5mm">
<img class="shot" src="${img("02-verdict.png")}" style="width:100%">
<img class="shot" src="${img("06-checks-certificates.png")}" style="width:100%">
</div>
<div class="grid3" style="margin-top:5mm;grid-template-columns:repeat(5,1fr);gap:4mm">
<div class="card" style="padding:3.6mm"><div class="num">23–98%</div><p style="font-size:8.8pt">true satisfaction rate with no assumption about the 1,800 non-respondents</p></div>
<div class="card" style="padding:3.6mm"><div class="num">1,488</div><p style="font-size:8.8pt">of 1,800 unknown outcomes must be positive to reach the 85% renewal target</p></div>
<div class="card" style="padding:3.6mm"><div class="num">148</div><p style="font-size:8.8pt">flipped outcomes reverse the decision against the labelled reference world</p></div>
<div class="card" style="padding:3.6mm"><div class="num">78,100</div><p style="font-size:8.8pt">lowest worst-case loss: collect evidence, then decide (vs 250,000 approve now)</p></div>
<div class="card" style="padding:3.6mm"><div class="num">8 / 8</div><p style="font-size:8.8pt">cross-engine checks passed; 4 certificates signed and verified</p></div>
</div>${foot(6)}</div>`);

// 7 Results
pages.push(`<div class="pg">
<div class="k">Experimental results</div><h1>Measured, with every denominator shown</h1>
<div style="display:grid;grid-template-columns:150mm 1fr;gap:7mm;margin-top:4mm">
<img class="shot" src="${img("07-results.png")}" style="width:150mm">
<div>
<table>
<tr><th>Result</th><th>Value</th><th>Kind</th></tr>
<tr><td>Pipeline correct verdicts (live)</td><td><b>${C.correct}/${C.attempted}</b></td><td><span class="tag t-live">live</span></td></tr>
<tr><td>Gemini alone correct (live)</td><td><b>${A.correct}/${A.attempted}</b>, ${A.failed} unanswered</td><td><span class="tag t-live">live</span></td></tr>
<tr><td>Contradictions found (live)</td><td><b>${C.contradiction_detection.hit}/${C.contradiction_detection.n}</b> vs ${A.contradiction_detection.hit}/${A.contradiction_detection.n} answered</td><td><span class="tag t-live">live</span></td></tr>
<tr><td>Unsupported conclusions (live)</td><td>pipeline ${C.unsupported_conclusions}, alone ${A.unsupported_conclusions}</td><td><span class="tag t-live">live</span></td></tr>
<tr><td>Extraction precision / recall (live)</td><td>${C.extraction.precision.toFixed(2)} / ${C.extraction.recall.toFixed(2)} (${C.extraction.true_positive} of ${C.extraction.reference})</td><td><span class="tag t-live">live</span></td></tr>
<tr><td>Pipeline tokens (live, 36 runs)</td><td>${f(tokC)} total, about ${f(Math.round(tokC / C.attempted))} each</td><td><span class="tag t-live">live</span></td></tr>
<tr><td>Deterministic verdicts</td><td><b>${D.correct}/${D.attempted}</b>, extraction P = R = 1.0</td><td><span class="tag t-det">deterministic</span></td></tr>
<tr><td>Compiler vs brute force</td><td><b>${comp.matches}/${comp.cases}</b> (${f(comp.comparisons)} comparisons)</td><td><span class="tag t-det">deterministic</span></td></tr>
<tr><td>Cross-engine checks, ${cons.investigations} runs</td><td>${f(cons.totals.pass)} pass, ${cons.totals.fail} fail, ${cons.totals.skipped} not applicable</td><td><span class="tag t-det">deterministic</span></td></tr>
<tr><td>Earlier version, Gemini alone → with tools</td><td>${Math.round(p2a.verdict_accuracy * p2a.runs)}/${p2a.runs} → ${Math.round(p2b.verdict_accuracy * p2b.runs)}/${p2b.runs}; unsupported ${p2a.unsupported_conclusions} → ${p2b.unsupported_conclusions}</td><td><span class="tag t-hist">historical</span></td></tr>
<tr><td>Production run time (Render free tier)</td><td>median ${seqMedian} s per full investigation</td><td><span class="tag t-det">measured</span></td></tr>
</table>
<p style="font-size:8.8pt;margin-top:3mm"><span class="tag t-dev">developer-authored</span> Every scenario set is synthetic and written by the developer, then frozen and hashed before the live runs. Live results come from gemini-3.5-flash-lite on 2026-12-21. Two later fixes were made after seeing live failures and are labelled as not blind; one of them hasn't been re-measured live, to save free quota for judges.</p>
</div></div>${foot(7)}</div>`);

// 8 Responsible AI
pages.push(`<div class="pg">
<div class="k">Responsible AI</div><h1>Built to be wrong safely</h1>
<div class="grid2" style="margin-top:6mm">
<div class="card"><h2>Controls that are implemented and tested</h2><ul>
<li><b>Consent before transmission.</b> The user sees exactly what text will be sent to Gemini and agrees first. Without a key or quota, every deterministic feature still works.</li>
<li><b>Untrusted documents.</b> Prompt isolation, schema-only output, quote grounding and an injection flag. In the benchmark, 3 of 3 injected documents were flagged and none were obeyed.</li>
<li><b>No AI-written code runs.</b> Only typed constraints reach the solver.</li>
<li><b>Honest uncertainty.</b> "Not established" is a first-class verdict, and abstention is scored (3/3 deterministic, 3/3 live).</li>
<li><b>Labels everywhere.</b> Hypothetical, conditional, saved-not-live, synthetic and solver-reported results are each marked in the UI and in certificates.</li>
<li><b>Security.</b> Content Security Policy, rate limits, an in-flight cap, sessions isolated per browser (tested on production: another session gets 404). Keys and the signing seed stay server-side.</li></ul></div>
<div class="card"><h2>What we do not claim</h2><ul>
<li>A proof is relative to the stated, confirmed constraint model. It cannot show that the report's inputs describe the real world.</li>
<li>The cross-engine checks share the compiled model, so they can't catch an extraction that is wrong in the same way for every engine. That's why a person confirms the model.</li>
<li>The schema covers one binary outcome per report. Means, medians and multi-category outcomes are kept as notes, not compiled. Rounded percentages on sub-populations caused 5 of the 7 live errors.</li>
<li>All evaluation sets are developer-authored. No independent or blind external evaluation has been done.</li>
<li>Only Gemini was executed; no other provider is claimed.</li>
<li>The free Gemini tier can run out during judging. AI features then report it, and everything else keeps working.</li></ul></div>
</div>${foot(8)}</div>`);

// 9 Engines
pages.push(`<div class="pg">
<div class="k">The engines behind the agent, also usable on their own</div><h1>Reality, adversaries, decisions and sensitivity</h1>
<div class="grid2" style="margin-top:4mm;gap:4mm 6mm">
${[["09-multiclaim.png", "Multi-Claim Reality Engine: the reported 85% is impossible; the subgroups imply 74%."], ["10-adversarial.png", "Adversarial Evidence: 178 flips reverse the decision, proven minimal."], ["11-decision.png", "Decision Strategy: worst-case loss of approve, reject or collect, under your costs."], ["12-sensitivity.png", "Sensitivity Laboratory: the verdict under MCAR, MAR and MNAR, computed exactly."]].map(([i, c]) => `<div><img class="shot" src="${img(i)}" style="width:100%;height:67mm;object-fit:cover;object-position:top left"><p style="font-size:8.8pt;margin-top:1.2mm">${c}</p></div>`).join("")}
</div>${foot(9)}</div>`);

// 10 Trust + mobile
pages.push(`<div class="pg">
<div class="k">Trust and reach</div><h1>Tamper-evident results, and a UI that works anywhere</h1>
<div class="grid2" style="margin-top:5mm">
<div><img class="shot" src="${img("13-certificates-tamper.png")}" style="width:100%"><p style="font-size:9pt;margin-top:1.6mm">Change one number in a certificate and recompute its hash as a forger could. The Ed25519 signature and the recomputed mathematics still reject the copy.</p></div>
<div><img class="shot" src="${img("15-mobile.png")}" style="width:100%"><p style="font-size:9pt;margin-top:1.6mm">The same production build on a 390 px phone. Automated accessibility checks (axe-core) run on all 24 pages, and a layout audit covers 7 screen sizes.</p></div>
</div>${foot(10)}</div>`);

// 11 Verify it yourself
pages.push(`<div class="pg">
<div class="k">Verification instructions</div><h1>Check it yourself in five minutes</h1>
<div class="grid2" style="margin-top:5mm">
<div>
<h2>In the browser</h2>
<div class="step"><div class="dot">1</div><p>Open <b>${PROD}</b>. The free host can take about a minute to wake up.</p></div>
<div class="step"><div class="dot">2</div><p>Open <b>Autonomous Investigation</b> and click <b>Start guided investigation</b> (the Halvern report). Click <b>Confirm and run the analysis</b>, then <b>Set aside s15 (94%) and explore the rest</b>. The run takes about 25 s on the free host.</p></div>
<div class="step"><div class="dot">3</div><p>Compare the verdict with page 6: 23–98%, 1,488 / 1,800, 148, 78,100. Then press <b>Verify</b> on each certificate.</p></div>
<div class="step"><div class="dot">4</div><p>Optional, live AI: tick the consent box on the right, then <b>Run with live AI extraction</b>. One Gemini call, about 3,400 tokens.</p></div>
<h2 style="margin-top:5mm">Version actually deployed</h2>
<pre># commit ${COMMIT} and every engine version
curl ${PROD}/api/version
# official signing key a583bf29c27deb21
curl ${PROD}/api/certificates/signing-key</pre>
</div>
<div>
<h2>Verify a certificate without trusting us</h2>
<pre># 1. download a certificate (JSON button), then the verifier
curl -O ${PROD}/api/certificates/verifier.py
# 2. run it: Python standard library only
python3 verifier.py certificate.json
# prints "Authenticity: official" (Ed25519, RFC 8032)
# exit 0 verified · 3 nothing failed, some parts
#   solver-reported · 1 failed</pre>
<h2 style="margin-top:4mm">Reproduce the tests and benchmarks</h2>
<pre>git clone ${REPO}
cd MissingWorld-AI/backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
cd ../frontend && npm ci && npm run build && npx playwright test
cd .. && backend/.venv/bin/python benchmarks/run_p3_benchmarks.py
# the last line is deterministic (no AI), about 7 minutes</pre>
<p style="font-size:9pt;margin-top:2mm">Raw outputs, frozen-set hashes and scorers: <code>benchmarks/results/</code>. Live re-runs add <code>--live C A</code> and need your own Gemini key.</p>
</div></div>${foot(11)}</div>`);

// 12 Close
pages.push(`<div class="pg">
<div class="k">Release</div><h1>Verified in production, frozen for judging</h1>
<div class="grid2" style="margin-top:6mm">
<div class="card"><h2>Release facts (2026-12-22)</h2>
<table><tr><td>Live app</td><td><b>${PROD}</b></td></tr>
<tr><td>Alternative frontend</td><td>${DX} (Deployxa static frontend calling the Render API)</td></tr>
<tr><td>Source (MIT)</td><td>${REPO}</td></tr>
<tr><td>Deployed commit</td><td><code>${COMMIT}</code>, tag <code>v1.0.0-competition</code></td></tr>
<tr><td>Production checks</td><td>Halvern workflow, exports, 4 signed certificates, session isolation, security headers, live Gemini call, 27 of 29 browser tests (the 2 others expect no AI key)</td></tr>
<tr><td>Docs</td><td>Technical report, benchmark report, limitations, security, demo script, all in <code>docs/</code></td></tr></table></div>
<div class="card"><h2>Disclosure</h2><p>MissingWorld AI was built for SLAY HACKS 2026 and GenHacks 2026 by Alvina, with heavy help from an AI coding assistant (Claude, via Claude Code) working from the author's specification. The product's runtime AI is Google Gemini. All example reports and evaluation scenarios are synthetic. The public datasets (UCI Student Performance, Adult, Bank Marketing; CC BY 4.0) are used only in the Data Workspace experiments.</p>
<p style="margin-top:3mm">The technical report (<code>docs/TECHNICAL_REPORT.pdf</code>) gives the methods, references and full limitations. It has not been peer-reviewed.</p></div>
</div>${foot(12)}</div>`);

const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>MissingWorld AI: judges' brief</title><style>${css}</style></head><body>${pages.join("\n")}</body></html>`;
fs.writeFileSync(path.join(root, "docs/devpost/.judges.html"), html);
const browser = await chromium.launch();
const page = await browser.newPage();
await page.setContent(html, { waitUntil: "load" });
await page.pdf({ path: OUT, width: "297mm", height: "210mm", printBackground: true, preferCSSPageSize: true });
await browser.close();
fs.unlinkSync(path.join(root, "docs/devpost/.judges.html"));
console.log(OUT, (fs.statSync(OUT).size / 1e6).toFixed(2), "MB");
