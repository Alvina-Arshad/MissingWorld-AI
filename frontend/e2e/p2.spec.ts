import { expect, test } from "@playwright/test";
import { fresh, loadConfirmedDemo, nav } from "./helpers";

test("multi-claim engine: employee report contradiction derived, repairs hypothetical", async ({ page }) => {
  await fresh(page);
  await nav(page, "Multi-Claim Reality Engine");
  await page.getByRole("button", { name: "Check consistency" }).click();
  const main = page.locator("main");
  // 600 x 90% + 400 x 50% = 740 of 1,000 = 74%, reported 85%: 11 percentage points
  await expect(main).toContainText("74%", { timeout: 20_000 });
  await expect(main).toContainText("85%");
  await expect(main).toContainText("11 percentage points");
  await expect(main.getByText("Hypothetical").first()).toBeVisible();
  await expect(main.getByText("Re-checked").first()).toBeVisible();
});

test("adversarial engine: Aldermoor minimum counterexample against an explicit reference", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Adversarial Evidence");
  const status = page.getByRole("status", { name: "Adversarial result" });
  await expect(status).toContainText("178", { timeout: 20_000 });
  await expect(status).toContainText("Minimum counterexample");
  await expect(page.getByText(/modelling choice, not a finding/)).toBeVisible();
  await page.getByRole("radio", { name: /Most extreme worlds/ }).check();
  await expect(page.getByText("Closest passing world").or(page.getByRole("heading", { name: /passing world/i })).first()).toBeVisible({ timeout: 20_000 });
});

test("decision strategy: collection judged by total loss, regions and honest search label", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Decision Strategy");
  const rec = page.getByRole("status", { name: "Recommended strategy" });
  // defaults: wrong approval 5000, wrong rejection 2000, delay 250, cost 1 per outcome (800 unknown)
  await expect(rec).toContainText("Collect evidence, then decide", { timeout: 20_000 });
  await expect(rec).toContainText("1,050");
  await expect(rec).toContainText("Candidate plan search");
  await expect(rec).toContainText("not general business advice");
  // raising the delay cost above the saving flips the recommendation to reject
  await page.getByLabel("Delay cost", { exact: true }).fill("1500");
  await expect(rec).toContainText("Reject now", { timeout: 20_000 });
  await expect(page.getByRole("table", { name: "Recommendation by scaled error costs" })).toBeVisible();
  // expected loss requires explicit probabilities
  await page.getByRole("radio", { name: /Expected loss/ }).check();
  await expect(page.getByText("Enter a probability for every group")).toBeVisible();
});

test("proof certificates: issue, verify, tamper with and without resealing, download package", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Proof Certificates");
  await page.getByRole("button", { name: "Issue and verify" }).click();
  await expect(page.getByText("Proof checked").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("status").filter({ hasText: "solver-reported" }).first()).toBeVisible();
  await page.getByRole("button", { name: "Alter, keep old digest" }).click();
  await expect(page.getByText("Verification failed")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Alter and recompute digest" }).click();
  await expect(page.getByText(/integrity alone would accept it/)).toBeVisible({ timeout: 20_000 });
  const dl = page.waitForEvent("download");
  await page.getByRole("button", { name: "Package (.zip)" }).click();
  expect((await dl).suggestedFilename()).toMatch(/\.zip$/);
  // adversarial certificate for the investigation: 178 proven minimal by the bound
  await page.getByRole("radio", { name: /Minimum counterexample/ }).check();
  await page.getByRole("button", { name: "Issue and verify" }).click();
  await expect(page.getByText("178 is the minimum number of changes")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Every claimed result verified")).toBeVisible();
});

test("sensitivity laboratory: assumptions, tipping points and computed charts", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Sensitivity Laboratory");
  const why = page.getByRole("status", { name: "What changes the verdict" });
  await expect(why).toContainText("19.6% and 99.6%", { timeout: 20_000 });
  await expect(why).toContainText("97.7%");
  await expect(why).toContainText("-22.1 percentage points");
  await expect(page.getByText("does not make it true")).toBeVisible();
  await expect(page.getByText(/not confidence intervals/)).toBeVisible();
  await expect(page.getByRole("table", { name: "Verdict by assumption and threshold" })).toBeVisible();
  // a user range that cannot hold is reported, not clamped
  await page.getByLabel("Engineering non-respondent rate lower bound, percent").fill("60");
  await page.getByLabel("Engineering non-respondent rate upper bound, percent").fill("70");
  await expect(page.locator("main")).toContainText("Your rate ranges", { timeout: 20_000 });
  await expect(page.getByRole("img", { name: /Your rate ranges: .*%/ })).toBeVisible({ timeout: 20_000 });
});

test("AI reliability lab: generated challenge, independent truth, engine agrees on variants", async ({ page }) => {
  await fresh(page);
  await nav(page, "AI Reliability Lab");
  const main = page.locator("main");
  await expect(main.getByText(/not independent external evaluation/).first()).toBeVisible({ timeout: 20_000 });
  await main.getByLabel("Category").selectOption("strict_boundary");
  // every member voted and the vote sits exactly on a strict threshold: settled as not met
  await expect(main.getByText("True answer").locator("xpath=following-sibling::dd[1]")).toHaveText("Established: not met", { timeout: 20_000 });
  await main.getByLabel("Metamorphic variant").selectOption("scale_counts_x2");
  await expect(main.getByText("Engine (no AI)").locator("xpath=following-sibling::dd[1]")).toHaveText("Established: not met");
  await expect(main.getByText(/Frozen split on disk: 48 of 48/)).toBeVisible();
});

test("evidence dependency graph: recorded results, lineage and impact of an assumption", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Adversarial Evidence");
  await expect(page.getByRole("status", { name: "Adversarial result" })).toContainText("178", { timeout: 20_000 });
  await nav(page, "Evidence Graph");
  const lin = page.getByRole("region", { name: "Investigation lineage" });
  await expect(lin.getByRole("button", { name: /Adversarial counterexample/ })).toBeVisible({ timeout: 20_000 });
  await lin.getByRole("button", { name: /Assumed rate among unknown outcomes/ }).first().click();
  const impact = lin.getByText(/Would need re-checking if this changed/).locator("xpath=..");
  await expect(impact).toContainText("Adversarial counterexample");
  await expect(impact).toContainText("Verdict");
});

test("scenario builder: employee report contradiction, implied rate and solver-confirmed edit", async ({ page }) => {
  await fresh(page);
  await nav(page, "Scenario Builder");
  const main = page.locator("main");
  await expect(main.getByText("74%", { exact: true })).toBeVisible({ timeout: 20_000 });   // 600 x 90% + 400 x 50% of 1,000
  await main.getByPlaceholder("none stated").fill("85%");
  const result = page.getByRole("status", { name: "Builder result" }).first();
  await expect(result).toContainText("Contradiction", { timeout: 20_000 });
  await expect(result).toContainText("hypothetical");
  await main.getByRole("button", { name: "Use implied" }).click();
  await expect(result).toContainText("Consistent", { timeout: 20_000 });
  await main.getByRole("button", { name: "Introduce contradiction" }).click();
  await expect(main.getByText("Hypothetical edit", { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("status", { name: "Builder result" }).nth(1)).toContainText("Contradiction");
});
