import { expect, test } from "@playwright/test";
import { loadConfirmedDemo, nav } from "./helpers";

test("evidence optimizer: exact plan, honest corridor, example constraints beat greedy", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Evidence Optimizer");
  await expect(page.getByText("Plan independently verified").first()).toBeVisible({ timeout: 20_000 });
  // Aldermoor, budget 200 at cost 1: width 80.0 pp -> 60.0 pp; "met" cannot become established.
  const hero = page.getByRole("region", { name: "Plan and uncertainty" });
  await expect(hero).toContainText("60.0 pp");
  await expect(hero).toContainText("now 80.0 pp");
  await expect(page.getByText("only if at most 3 of the 200 collected outcomes are positive")).toBeVisible();
  // the cheapest plan that could establish "met" needs 604 follow-ups (independently derived in the benchmark)
  await page.getByRole("button", { name: /cheapest plan that could establish “met”/ }).click();
  await expect(hero).toContainText("604");
  // example constraints: unequal costs + an assumed range make cheapest-first suboptimal
  await page.getByRole("radio", { name: /Maximise guaranteed reduction/ }).check();
  await page.getByRole("button", { name: "Try example constraints" }).click();
  await expect(page.getByText(/Example constraints \(illustrative, not part of the data\)/)).toBeVisible();
  const strat = page.locator("#opt-strat-t").locator("xpath=ancestor::section[1]");
  await expect(strat).toContainText("Optimized (exact)");
  await expect(strat).toContainText("82 · cost 200");
  await expect(strat).toContainText("38 · cost 200");
  // collecting never promises an outcome
  await expect(page.getByText("Collecting observations never guarantees a favourable result.")).toBeVisible();
  // the illustrative probability model is opt-in and labelled as an assumption
  await page.getByRole("button", { name: "Reset" }).click();
  await page.getByLabel("Show").check();
  await expect(page.getByText("Assumption, not evidence.")).toBeVisible({ timeout: 20_000 });
});
