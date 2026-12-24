// Devpost gallery: app captures at 1800x1200 (3:2). Usage: node scripts/gallery-capture.mjs <base> <outdir>
import { chromium } from "@playwright/test";
const [BASE = "http://127.0.0.1:8011", OUT = "../docs/devpost/gallery/raw"] = process.argv.slice(2);
const b = await chromium.launch();
const ctxOpts = { viewport: { width: 1500, height: 1000 }, deviceScaleFactor: 1.2 };
const settle = (p, ms = 500) => p.waitForTimeout(ms);
async function shot(p, name) { for (const x of await p.getByRole("button", { name: "Dismiss notification" }).all()) await x.click().catch(() => {}); await settle(p); await p.screenshot({ path: `${OUT}/${name}.png` }); console.log(name); }
async function scrollTo(p, locator, offset = 90) { const el = p.locator(locator).first(); await el.waitFor({ timeout: 30000 }); await el.evaluate((e, o) => { const m = document.querySelector("main"); const y = e.getBoundingClientRect().top + window.scrollY - o; window.scrollTo(0, y); const sc = e.closest("main")?.parentElement; if (sc && sc.scrollHeight > sc.clientHeight) sc.scrollTop += e.getBoundingClientRect().top - o; }, offset); }
async function fresh(p) { await p.goto(BASE + "/"); await p.evaluate(() => localStorage.clear()); await p.goto(BASE + "/"); await p.waitForLoadState("networkidle"); }
async function demo(p) { await fresh(p); await p.getByRole("button", { name: /Open the Aldermoor investigation/ }).click(); await p.getByRole("button", { name: /Confirm specification/ }).click(); await p.getByRole("status").filter({ hasText: "Decision verdict" }).first().waitFor({ timeout: 30000 }); }
async function nav(p, label) {   // opens closed sidebar groups first, as a user would
  const primary = p.getByRole("navigation", { name: "Primary" }); const link = primary.getByRole("link", { name: label, exact: true });
  const closed = primary.getByRole("button", { expanded: false });
  for (let i = 0; i < 8 && !(await link.isVisible()) && (await closed.count()) > 0; i++) await closed.first().click();
  await link.click();
}

// Halvern flow
let c = await b.newContext(ctxOpts); let p = await c.newPage();
await fresh(p);
await p.getByTestId("start-guided").click();
await p.getByTestId("confirm-constraints").waitFor({ timeout: 30000 });
await shot(p, "04-constraints");
await p.getByTestId("confirm-constraints").click();
await p.getByText("The report contradicts itself").waitFor({ timeout: 30000 });
await scrollTo(p, "text=The report contradicts itself", 140);
await shot(p, "03-contradiction");
await p.getByTestId("set-aside-s15").click();
await p.waitForFunction(() => document.querySelector('[data-testid="verdict"]')?.textContent?.includes("not established"), null, { timeout: 60000 });
await p.evaluate(() => window.scrollTo(0, 0));
await shot(p, "02-verdict");
const v = p.locator("main").getByRole("button", { name: "Verify", exact: true });
for (let i = 0; i < await v.count(); i++) { await v.nth(i).click(); await settle(p, 900); }
await scrollTo(p, "text=Cross-engine checks", 80);
await shot(p, "06-checks-certificates");
await c.close();

c = await b.newContext(ctxOpts); p = await c.newPage();
await fresh(p); await nav(p, "Autonomous Investigation");
await p.locator("li", { hasText: "87% of whom?" }).getByRole("button", { name: /Investigate/ }).click();
await p.getByText(/question\(s\) change the answer/).waitFor({ timeout: 30000 });
await scrollTo(p, "text=/question\\(s\\) change the answer/", 120);
await shot(p, "05-material-question");
await c.close();

// P2 engines
c = await b.newContext(ctxOpts); p = await c.newPage();
await fresh(p); await nav(p, "Multi-Claim Reality Engine");
await p.getByRole("button", { name: "Check consistency" }).click();
await p.locator("main").getByText("11 percentage points").first().waitFor({ timeout: 30000 });
await p.getByRole("button", { name: "Check consistency" }).waitFor({ timeout: 30000 });
await shot(p, "09-multiclaim");
await demo(p); await nav(p, "Adversarial Evidence");
await p.getByRole("status", { name: "Adversarial result" }).filter({ hasText: "178" }).waitFor({ timeout: 30000 });
await shot(p, "10-adversarial");
await nav(p, "Decision Strategy");
await p.getByRole("status", { name: "Recommended strategy" }).filter({ hasText: "Collect evidence" }).waitFor({ timeout: 30000 });
await shot(p, "11-decision");
await nav(p, "Sensitivity Laboratory");
await p.getByRole("status", { name: "What changes the verdict" }).filter({ hasText: "19.6%" }).waitFor({ timeout: 30000 });
await shot(p, "12-sensitivity");
await nav(p, "Proof Certificates");
await p.getByRole("button", { name: "Issue and verify" }).click();
await p.getByText("Proof checked").first().waitFor({ timeout: 30000 });
await p.getByRole("button", { name: "Alter and recompute digest" }).click();
await p.getByText(/integrity alone would accept it/).waitFor({ timeout: 30000 });
await scrollTo(p, "text=/integrity alone would accept it/", 260);
await shot(p, "13-certificates-tamper");
await nav(p, "AI Reliability Lab");
await p.locator("main").getByText(/not independent external evaluation/).first().waitFor({ timeout: 30000 });
await shot(p, "14-reliability");
await c.close();

// mobile captures (used inside the designed mobile slide)
c = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 }); p = await c.newPage();
await p.goto(BASE + "/investigate?preset=halvern"); await p.waitForLoadState("networkidle");
await p.getByTestId("confirm-constraints").waitFor({ timeout: 30000 }).catch(async () => { await p.getByTestId("start-halvern").click(); });
await p.getByTestId("confirm-constraints").click();
await p.getByTestId("set-aside-s15").click();
await p.waitForFunction(() => document.querySelector('[data-testid="verdict"]')?.textContent?.includes("not established"), null, { timeout: 60000 });
await scrollTo(p, '[data-testid="verdict"]', 70);
await shot(p, "m1-verdict");
await scrollTo(p, "text=Cross-engine checks", 70);
await shot(p, "m2-checks");
await p.goto(BASE + "/"); await p.waitForLoadState("networkidle");
await shot(p, "m0-overview");
await c.close();
await b.close();
