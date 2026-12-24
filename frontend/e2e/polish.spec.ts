import { expect, test, type Page } from "@playwright/test";
import { fresh, loadConfirmedDemo, nav } from "./helpers";

const ROUTES = ["/", "/investigate", "/data", "/investigator", "/multiclaim", "/graph", "/verification", "/population", "/reality", "/adversarial",
  "/tipping", "/sensitivity", "/robustness", "/decision", "/optimizer", "/repair", "/arena", "/reliability", "/builder", "/reports",
  "/certificates", "/replay", "/settings", "/methodology"];

const aiConfigured = (page: Page) => page.route("**/api/config", async (route) => {
  const res = await route.fetch();
  const body = await res.json();
  await route.fulfill({ response: res, json: { ...body, ai: { ...body.ai, configured: true, provider: "gemini", model: "gemini-test" } } });
});

test("sidebar: grouped, collapsible, remembers choices and opens the current page's group", async ({ page }) => {
  await fresh(page);
  const primary = page.getByRole("navigation", { name: "Primary" });
  const groups = ["Workspace", "Investigate", "Analyze", "Decide", "Research", "Verify & export", "Support"];
  for (const g of groups) await expect(primary.getByRole("button", { name: g, exact: true })).toBeVisible();
  await expect(primary.getByRole("button", { name: "Workspace", exact: true })).toHaveAttribute("aria-expanded", "true");
  await expect(primary.getByRole("link", { name: "Autonomous Investigation" })).toBeVisible();
  const analyze = primary.getByRole("button", { name: "Analyze", exact: true });
  await expect(analyze).toHaveAttribute("aria-expanded", "false");
  await expect(primary.getByRole("link", { name: "Reality Split" })).toBeHidden();
  await analyze.click();
  await expect(analyze).toHaveAttribute("aria-expanded", "true");
  await expect(primary.getByRole("link", { name: "Reality Split" })).toBeVisible();
  await page.reload();
  await expect(primary.getByRole("button", { name: "Analyze", exact: true })).toHaveAttribute("aria-expanded", "true");
  // a deep link opens the group that holds the page
  await page.goto("/certificates");
  await expect(primary.getByRole("button", { name: "Verify & export", exact: true })).toHaveAttribute("aria-expanded", "true");
  await expect(primary.getByRole("link", { name: "Proof Certificates" })).toHaveAttribute("aria-current", "page");
  // every route stays reachable from the sidebar
  for (const label of ["Settings", "Help & Methodology", "Scenario Builder", "Evidence Repair Studio", "Evidence Graph"]) {
    await nav(page, label);
    await expect(primary.getByRole("link", { name: label, exact: true })).toHaveAttribute("aria-current", "page");
  }
});

test("sidebar: icon-only mode keeps accessible names and tooltips", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await fresh(page);
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  const primary = page.getByRole("navigation", { name: "Primary" });
  const link = primary.getByRole("link", { name: "Reality Split" });
  await expect(link).toBeVisible();
  await expect(link).toHaveAttribute("title", "Reality Split");
  await page.getByRole("button", { name: "Expand sidebar" }).click();
  await expect(primary.getByRole("button", { name: "Workspace", exact: true })).toBeVisible();
});

test("autonomous investigation survives navigation and refresh", async ({ page }) => {
  test.setTimeout(120_000);
  await fresh(page);
  await page.getByTestId("start-guided").click();
  await expect(page.getByTestId("confirm-constraints")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("phase-strip").getByRole("listitem")).toHaveCount(7);
  await expect(page.getByTestId("phase-strip")).toContainText("Confirm(in progress)");
  // leave, check the analysis page explains itself without pretending the run feeds it
  await nav(page, "Population Explorer");
  const empty = page.getByTestId("needs-analysis");
  await expect(empty).toContainText("missing from the observed data");
  await expect(empty.getByRole("link", { name: /Halvern/ })).toBeVisible();
  // come back: the same run, still waiting for confirmation
  await nav(page, "Autonomous Investigation");
  await expect(page.getByTestId("confirm-constraints")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByTestId("start-halvern")).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId("confirm-constraints")).toBeVisible({ timeout: 20_000 });
  // Overview offers to resume it
  await nav(page, "Overview");
  await expect(page.getByTestId("resume")).toContainText("waiting for you");
  await page.getByRole("link", { name: "Resume investigation" }).click();
  await expect(page.getByTestId("confirm-constraints")).toBeVisible({ timeout: 20_000 });
  // New investigation forgets it
  await page.getByRole("button", { name: "New investigation" }).click();
  await expect(page.getByTestId("start-halvern")).toBeVisible();
  await page.reload();
  await expect(page.getByTestId("start-halvern")).toBeVisible();
});

test("an expired autonomous investigation is explained, not shown as a blank or a different case", async ({ page }) => {
  await fresh(page);
  await page.evaluate(() => localStorage.setItem("mw.autoInv", JSON.stringify({ id: "gone-0000", title: "Old Halvern run", state: "executing_tools", terminal: false })));
  await page.goto("/investigate");
  await expect(page.getByTestId("inv-expired")).toContainText("Old Halvern run");
  await expect(page.getByTestId("inv-expired")).toContainText("two hours");
  await expect(page.getByTestId("start-halvern")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("mw.autoInv"))).toBe("null");
});

test("empty states are page-specific and offer only valid actions", async ({ page }) => {
  await fresh(page);
  const cases: [string, RegExp][] = [
    ["/population", /missing from the observed data/], ["/reality", /consistent with exactly the same observed evidence/],
    ["/decision", /costs and losses you specify/], ["/tipping", /conclusion flips/],
  ];
  for (const [path, text] of cases) {
    await page.goto(path);
    const empty = page.getByTestId("needs-analysis");
    await expect(empty).toContainText(text);
    await expect(empty.getByRole("button", { name: "Load demo investigation" })).toBeVisible();
    await expect(empty.getByRole("link", { name: "Import my own evidence" })).toBeVisible();
    await expect(empty.getByRole("link", { name: "Review claim" })).toHaveCount(0);
  }
  await page.getByTestId("needs-analysis").getByRole("button", { name: "Load demo investigation" }).click();
  await expect(page.getByTestId("needs-analysis")).toContainText("Confirm the claim specification first");
  await expect(page.getByTestId("needs-analysis").getByRole("button", { name: "Load demo investigation" })).toHaveCount(0);
});

test("header: investigation status and an AI chip that never claims live extraction happened", async ({ page }) => {
  await aiConfigured(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await fresh(page);
  await expect(page.getByTestId("inv-status")).toHaveText("No investigation");
  const chip = page.getByTestId("ai-chip");
  await expect(chip).toContainText("AI configured");
  await expect(chip).not.toContainText("AI on");
  await expect(chip).toHaveAttribute("title", /only when you start a live-AI action and give consent/);
  await page.getByRole("button", { name: /Open the Aldermoor investigation/ }).click();
  await expect(page.getByTestId("inv-status")).toContainText("Claim to review");
  await page.getByRole("button", { name: /Confirm specification/ }).click();
  await expect(page.getByTestId("inv-status")).toContainText("Ready");
  // top-bar controls share one height and stay inside the bar
  const heights = await page.locator("header.sticky").evaluate((h) =>
    [...h.querySelectorAll("#inv-select, [data-testid=inv-status], [data-testid=ai-chip], button.btn-secondary")].map((e) => Math.round(e.getBoundingClientRect().height)));
  expect(new Set(heights).size, `heights ${heights}`).toBe(1);
});

test("live AI button explains why it is disabled and needs its own consent", async ({ page }) => {
  await aiConfigured(page);
  await fresh(page);
  await nav(page, "Autonomous Investigation");
  const live = page.getByRole("button", { name: "Run with live AI extraction" });
  await expect(live).toBeDisabled();
  await expect(page.locator("#live-ai-why")).toContainText("nothing is sent until you tick the box");
  await page.getByTestId("consent-halvern").check();
  await expect(live).toBeEnabled();
  await expect(page.locator("#live-ai-why")).toContainText("not the saved reference result");
  await expect(page.getByTestId("own-why")).toContainText("Upload or choose a report first");
  await expect(page.getByRole("button", { name: "Start autonomous investigation" })).toBeDisabled();
});

test("without an AI key the live button is absent and the reason is stated", async ({ page }) => {
  await fresh(page);
  await nav(page, "Autonomous Investigation");
  await expect(page.getByRole("button", { name: "Run with live AI extraction" })).toHaveCount(0);
  await expect(page.locator("#live-ai-why")).toContainText("no AI key is configured");
});

test("dropdowns: one chevron, room for it, consistent height and keyboard-operable", async ({ page }) => {
  await loadConfirmedDemo(page);
  for (const path of ["/", "/data", "/investigate", "/multiclaim", "/reliability", "/builder", "/certificates", "/settings"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const bad = await page.evaluate(() => [...document.querySelectorAll("select")].filter((s) => s.getBoundingClientRect().width > 0).map((s) => {
      const cs = getComputedStyle(s);
      const ok = s.classList.contains("select") && cs.appearance === "none" && cs.backgroundImage.includes("svg") && parseFloat(cs.paddingRight) >= 28
        && s.getBoundingClientRect().height >= 30 && s.scrollWidth <= s.clientWidth + 1;
      return ok ? null : `${s.id || s.getAttribute("aria-label") || s.name}: ${cs.appearance} pr=${cs.paddingRight} h=${s.getBoundingClientRect().height}`;
    }).filter(Boolean));
    expect(bad, `${path}`).toEqual([]);
  }
  const sel = page.locator("#inv-select");
  await sel.focus();
  await expect(sel).toBeFocused();
  await sel.selectOption("aldermoor");
  await expect(sel).toHaveValue("aldermoor");
});

test("no page-level horizontal overflow on any page at 1024, 768 and 390 px, and at 125% / 200% zoom of 1440 px", async ({ page }) => {
  test.setTimeout(300_000);
  await loadConfirmedDemo(page);
  const failures: string[] = [];
  for (const w of [1152, 1024, 768, 720, 390]) {   // 1152 and 720 CSS px = a 1440 px window at 125% and 200% zoom
    await page.setViewportSize({ width: w, height: 900 });
    for (const r of ROUTES) {
      await page.goto(r);
      await page.locator("h1").first().waitFor();
      await page.waitForTimeout(150);
      const o = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (o > 0) failures.push(`${r} @${w}: ${o}px`);
    }
  }
  expect(failures).toEqual([]);
});
