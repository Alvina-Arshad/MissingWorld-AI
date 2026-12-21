// Final competition screenshots (P3). Usage: node scripts/final-screens.mjs http://127.0.0.1:8011 ../docs/screenshots/final
import { chromium } from "@playwright/test";
const [BASE = "http://127.0.0.1:8011", OUT = "../docs/screenshots/final"] = process.argv.slice(2);
const b = await chromium.launch();
async function page(w, h) { const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 }); return c.newPage(); }
const shot = async (p, name, full = false) => { await p.waitForTimeout(400); await p.screenshot({ path: `${OUT}/${name}.png`, fullPage: full }); console.log(name); };

let p = await page(1440, 960);
await p.goto(BASE + "/"); await p.waitForLoadState("networkidle");
await shot(p, "01-overview-start-buttons-1440");
await p.getByTestId("start-guided").click();
await p.getByTestId("confirm-constraints").waitFor({ timeout: 30000 });
await shot(p, "03-halvern-confirm-constraints-1440");
await p.getByTestId("confirm-constraints").click();
await p.getByText("The report contradicts itself").waitFor({ timeout: 30000 });
await p.getByText("The report contradicts itself").scrollIntoViewIfNeeded();
await shot(p, "04-halvern-contradiction-repair-1440");
await p.getByTestId("set-aside-s15").click();
await p.getByTestId("verdict").waitFor({ timeout: 60000 });
await p.waitForFunction(() => document.querySelector('[data-testid="verdict"]')?.textContent?.includes("not established"), null, { timeout: 60000 });
await p.getByTestId("verdict").scrollIntoViewIfNeeded();
await shot(p, "02-halvern-report-1440");
const verify = p.getByRole("button", { name: "Verify" });
for (let i = 0; i < await verify.count(); i++) { await verify.nth(i).click(); await p.waitForTimeout(700); }
await p.getByText("Certificates").last().scrollIntoViewIfNeeded().catch(() => {});
await p.locator("text=Every claimed result verified").first().scrollIntoViewIfNeeded();
await shot(p, "05-halvern-signed-certificates-1440");
await p.locator("text=passed").first().scrollIntoViewIfNeeded().catch(() => {});
await shot(p, "06-halvern-full-report-1440", true);

p = await page(1440, 960);
await p.goto(BASE + "/investigate"); await p.waitForLoadState("networkidle");
await shot(p, "07-investigate-start-1440");
await p.locator("li", { hasText: "87% of whom?" }).getByRole("button", { name: /Investigate/ }).click();
await p.getByText(/question\(s\) change the answer/).waitFor({ timeout: 30000 });
await p.getByText(/question\(s\) change the answer/).scrollIntoViewIfNeeded();
await shot(p, "08-material-question-only-1440");

p = await page(390, 844);
await p.goto(BASE + "/investigate?preset=halvern"); await p.waitForLoadState("networkidle");
await p.getByTestId("confirm-constraints").waitFor({ timeout: 30000 }).catch(async () => { await p.getByTestId("start-halvern").click(); await p.getByTestId("confirm-constraints").waitFor({ timeout: 30000 }); });
await p.getByTestId("confirm-constraints").click();
await p.getByTestId("set-aside-s15").waitFor({ timeout: 30000 });
await p.getByTestId("set-aside-s15").click();
await p.waitForFunction(() => document.querySelector('[data-testid="verdict"]')?.textContent?.includes("not established"), null, { timeout: 60000 });
await p.getByTestId("verdict").scrollIntoViewIfNeeded();
await shot(p, "09-halvern-report-mobile-390");

p = await page(1440, 960);
await p.goto(BASE + "/certificates"); await p.waitForLoadState("networkidle");
await shot(p, "10-proof-certificates-1440");
await b.close();
