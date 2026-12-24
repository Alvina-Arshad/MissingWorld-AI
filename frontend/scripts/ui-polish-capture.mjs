// Final UI screenshots at 1920x1080. Usage: node scripts/ui-polish-capture.mjs <base> <outdir>
import { chromium } from "@playwright/test";
const [BASE = "http://127.0.0.1:8011", OUT = "../docs/screenshots/ui-polish"] = process.argv.slice(2);
const b = await chromium.launch();
const desk = { viewport: { width: 1920, height: 1080 } };
const settle = (p, ms = 500) => p.waitForTimeout(ms);
async function shot(p, name) { for (const x of await p.getByRole("button", { name: "Dismiss notification" }).all()) await x.click().catch(() => {}); await settle(p); await p.screenshot({ path: `${OUT}/${name}.png` }); console.log(name); }
async function scrollTo(p, sel, off = 90) { const el = p.locator(sel).first(); await el.waitFor({ timeout: 30000 }); await el.evaluate((e, o) => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - o), off); }
async function fresh(p) { await p.goto(BASE + "/"); await p.evaluate(() => localStorage.clear()); await p.goto(BASE + "/"); await p.waitForLoadState("networkidle"); }
async function demo(p) { await fresh(p); await p.getByRole("button", { name: /Open the Aldermoor investigation/ }).click(); await p.getByRole("button", { name: /Confirm specification/ }).click(); await p.getByRole("status").filter({ hasText: "Decision verdict" }).first().waitFor({ timeout: 30000 }); }
async function nav(p, label) {
  const primary = p.getByRole("navigation", { name: "Primary" }); const link = primary.getByRole("link", { name: label, exact: true });
  const closed = primary.getByRole("button", { expanded: false });
  for (let i = 0; i < 8 && !(await link.isVisible()) && (await closed.count()) > 0; i++) await closed.first().click();
  await link.click(); await p.waitForLoadState("networkidle");
}

let c = await b.newContext(desk); let p = await c.newPage();
await fresh(p);
await shot(p, "01-overview");
const primary = p.getByRole("navigation", { name: "Primary" });
for (let i = 0; i < 8 && (await primary.getByRole("button", { expanded: false }).count()) > 0; i++) await primary.getByRole("button", { expanded: false }).first().click();
await shot(p, "02a-navigation-expanded");
await p.getByRole("button", { name: "Collapse sidebar" }).click();
await shot(p, "02b-navigation-icon-only");
await p.getByRole("button", { name: "Expand sidebar" }).click();
await fresh(p); await nav(p, "Autonomous Investigation");
await shot(p, "03-autonomous-investigation-entry");
await p.getByTestId("start-halvern").click();
await p.getByTestId("confirm-constraints").waitFor({ timeout: 30000 });
await shot(p, "04-halvern-extracted-claims");
await p.getByTestId("confirm-constraints").click();
await p.getByText("The report contradicts itself").waitFor({ timeout: 30000 });
await scrollTo(p, "text=The report contradicts itself", 140);
await shot(p, "05-mathematical-contradiction");
await p.getByTestId("set-aside-s15").click();
await p.waitForFunction(() => document.querySelector('[data-testid="verdict"]')?.textContent?.includes("not established"), null, { timeout: 60000 });
await p.evaluate(() => window.scrollTo(0, 0));
await shot(p, "06-final-investigation-verdict");
await c.close();

c = await b.newContext(desk); p = await c.newPage();
await demo(p);
await nav(p, "Population Explorer"); await settle(p, 800);
await shot(p, "07-population-explorer");
await nav(p, "Reality Split"); await settle(p, 800);
await shot(p, "08-reality-split");
await nav(p, "Decision Strategy");
await p.getByRole("status", { name: "Recommended strategy" }).filter({ hasText: "Collect evidence" }).waitFor({ timeout: 30000 });
await shot(p, "09-decision-strategy");
await nav(p, "Multi-Claim Reality Engine");
await p.getByRole("button", { name: "Check consistency" }).click();
await p.locator("main").getByText("11 percentage points").first().waitFor({ timeout: 30000 });
await p.getByRole("button", { name: "Check consistency" }).waitFor({ timeout: 30000 });
await shot(p, "10-corporate-contradiction");
await nav(p, "Proof Certificates");
await p.getByRole("button", { name: "Issue and verify" }).click();
await p.getByText("Proof checked").first().waitFor({ timeout: 30000 });
await shot(p, "11-proof-certificate-verification");
await nav(p, "AI Challenge Arena"); await settle(p, 800);
await shot(p, "12-ai-challenge-arena");
await nav(p, "AI Reliability Lab");
await p.locator("main").getByText(/not independent external evaluation/).first().waitFor({ timeout: 30000 });
await shot(p, "13-ai-reliability-lab");
await nav(p, "Scenario Builder"); await settle(p, 800);
await shot(p, "14-scenario-builder");
await c.close();

c = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 }); p = await c.newPage();
await fresh(p);
await shot(p, "15a-mobile-overview");
await p.getByRole("button", { name: "Open navigation" }).click();
await shot(p, "15b-mobile-navigation");
await c.close();
await b.close();
