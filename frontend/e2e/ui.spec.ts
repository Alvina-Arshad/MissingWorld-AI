import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { fresh, loadConfirmedDemo, nav } from "./helpers";

test("guided demo runs all eight steps on live state", async ({ page }) => {
  await fresh(page);
  await page.getByRole("button", { name: "Guided demo" }).click();
  const panel = page.getByRole("complementary", { name: "Guided demo" });
  await expect(panel).toContainText("step 1 of 8");
  const routes = ["/investigator", "/verification", "/reality", "/multiclaim", "/adversarial", "/decision", "/certificates"];
  for (let i = 2; i <= 8; i++) {
    await panel.getByRole("button", { name: "Next" }).click();
    await expect(panel).toContainText(`step ${i} of 8`);
    await expect(page).toHaveURL(new RegExp(routes[i - 2] + "$"));
  }
  await expect(panel).toContainText("Proof anyone can check");
  await expect(page.getByText(/employee/i).or(page.getByRole("heading", { name: "Proof Certificates" })).first()).toBeVisible();
  await panel.getByRole("button", { name: "Back" }).click();
  await panel.getByRole("button", { name: "Back" }).click();
  await panel.getByRole("button", { name: "Back" }).click();
  await panel.getByRole("button", { name: "Back" }).click();
  await expect(panel).toContainText("Two realities");
  await expect(panel).toContainText("Not established by supplied evidence");
  await panel.getByRole("button", { name: "Restart guided demo" }).click();
  await expect(panel).toContainText("step 1 of 8");
  await panel.getByRole("button", { name: "Exit guided demo" }).click();
  await expect(panel).toBeHidden();
});

test("settings toggles accessibility preferences", async ({ page }) => {
  await fresh(page);
  await nav(page, "Settings");
  await page.getByRole("switch", { name: "High-contrast mode" }).click();
  await expect(page.locator("html")).toHaveClass(/hc/);
  await page.getByRole("switch", { name: "Reduce motion" }).click();
  await expect(page.locator("html")).toHaveClass(/rm/);
  await page.getByLabel("Text size").selectOption("1.25");
  const fs = await page.evaluate(() => getComputedStyle(document.documentElement).fontSize);
  expect(fs).toBe("20px");
});

test("mobile navigation drawer works without horizontal overflow", async ({ page }) => {
  // Simulate a server with a configured AI key: its longer top-bar badge once overflowed at 768px in production.
  await page.route("**/api/config", async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    await route.fulfill({ response: res, json: { ...body, ai: { ...body.ai, configured: true, model: "gemini-3.5-flash-lite" } } });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await loadConfirmedDemo(page);
  await page.getByRole("button", { name: "Open navigation" }).click();
  const drawer = page.getByRole("dialog", { name: "Navigation" });
  await drawer.getByRole("button", { name: "Analyze" }).click();
  await drawer.getByRole("link", { name: "Reality Split" }).click();
  await expect(page.getByRole("heading", { name: "Two worlds. One dataset." })).toBeVisible();
  for (const w of [390, 320, 768]) {
    await page.setViewportSize({ width: w, height: 800 });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `overflow at ${w}px`).toBeLessThanOrEqual(0);
  }
});

const PAGES: [string, string][] = [["Overview", "/"], ["Data Workspace", "/data"], ["AI Claim Investigator", "/investigator"], ["Evidence Graph", "/graph"],
  ["Statistical Verification", "/verification"], ["Population Explorer", "/population"], ["Reality Split", "/reality"], ["Tipping Point Lab", "/tipping"],
  ["Decision Robustness", "/robustness"], ["Evidence Optimizer", "/optimizer"], ["Evidence Repair Studio", "/repair"], ["Integrity Reports", "/reports"],
  ["Investigation Replay", "/replay"], ["AI Challenge Arena", "/arena"], ["Settings", "/settings"], ["Help & Methodology", "/methodology"],
  ["Multi-Claim Reality Engine", "/multiclaim"], ["Adversarial Evidence", "/adversarial"], ["Decision Strategy", "/decision"], ["Proof Certificates", "/certificates"], ["Sensitivity Laboratory", "/sensitivity"], ["AI Reliability Lab", "/reliability"], ["Scenario Builder", "/builder"], ["Autonomous Investigation", "/investigate"]];

test("axe: no serious or critical violations on any page", async ({ page }) => {
  test.setTimeout(150_000);   // twenty pages, each audited after it has loaded
  await loadConfirmedDemo(page);
  const report: string[] = [];
  for (const [label, path] of PAGES) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");   // audit the loaded page, not its spinner
    await expect(page.locator("main .animate-spin")).toHaveCount(0, { timeout: 20_000 });
    await page.waitForTimeout(300);
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    const bad = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    for (const v of bad) report.push(`${label}: ${v.id} (${v.impact}) ×${v.nodes.length} — ${v.nodes[0]?.target.join(" ")} — ${v.nodes[0]?.any[0]?.message ?? ""}`);
  }
  expect(report, report.join("\n")).toEqual([]);
});

test("axe: hovered and selected list items keep readable text", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Evidence Repair Studio");   // records a second timeline step
  await expect(page.getByText(/numbers engine-verified/)).toBeVisible({ timeout: 20_000 });
  const report: string[] = [];
  for (const [path, sel] of [["/replay", "main ol li button"], ["/arena", "main tbody tr"], ["/investigator", "main button[aria-pressed]"]] as const) {
    await page.goto(path);
    const items = page.locator(sel);
    await expect(items.nth(1)).toBeVisible({ timeout: 20_000 });
    for (let i = 0; i < 2; i++) {
      await items.nth(i).hover();
      const r = await new AxeBuilder({ page }).include("main").withTags(["wcag2aa"]).analyze();
      for (const v of r.violations.filter((x) => x.impact === "serious" || x.impact === "critical"))
        report.push(`${path} item ${i}: ${v.id} ×${v.nodes.length} — ${v.nodes[0]?.target.join(" ")} — ${v.nodes[0]?.any[0]?.message ?? ""}`);
    }
  }
  expect(report, report.join("\n")).toEqual([]);
});

test("keyboard: skip link and modal focus trap", async ({ page }) => {
  await fresh(page);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.getByRole("button", { name: /Open the Aldermoor investigation/ }).click();
  await nav(page, "Settings");
  await page.getByRole("button", { name: "Reset demonstration" }).click();
  const dlg = page.getByRole("dialog");
  await expect(dlg).toBeVisible();
  for (let i = 0; i < 6; i++) await page.keyboard.press("Tab");
  expect(await dlg.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  await page.keyboard.press("Escape");
  await expect(dlg).toBeHidden();
});

test("CSP: no Content-Security-Policy violations on any page, charts render", async ({ page }) => {
  test.setTimeout(150_000);
  const violations: string[] = [];
  page.on("console", (m) => { if (m.type() === "error" && /Content Security Policy/i.test(m.text())) violations.push(m.text()); });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => console.error(`Content Security Policy violation: ${e.violatedDirective} ${e.blockedURI}`));
  });
  await loadConfirmedDemo(page);
  const resp = await page.goto("/");
  expect(resp?.headers()["content-security-policy"] ?? "").toContain("default-src 'self'");
  for (const [, path] of PAGES) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await expect(page.locator("main .animate-spin")).toHaveCount(0, { timeout: 20_000 });
  }
  await page.goto("/tipping");
  await page.waitForLoadState("networkidle");
  await expect(page.locator("main svg.recharts-surface").first()).toBeVisible({ timeout: 20_000 });
  expect(violations, violations.join("\n")).toEqual([]);
});

test("a page whose code fails to load shows a recovery message, never a blank screen", async ({ page }) => {
  // Simulates a tab opened before a redeploy: the old page file no longer exists on the server.
  await fresh(page);
  let loads = 0;
  page.on("load", () => { loads++; });
  await page.route(/\/assets\/Investigate-[^/]*\.js$/, (r) => r.fulfill({ status: 404, contentType: "application/json", body: "{}" }));
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Autonomous Investigation" }).click();
  await expect(page.getByText("This page could not be loaded")).toBeVisible({ timeout: 20_000 });
  expect(loads).toBeGreaterThanOrEqual(1); // reloaded once to fetch the current version, then stopped
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
  await page.unroute(/\/assets\/Investigate-[^/]*\.js$/);
  await page.getByRole("button", { name: "Reload" }).click();
  await expect(page.getByRole("heading", { name: "Autonomous Investigation", level: 1 })).toBeVisible({ timeout: 20_000 });
});
