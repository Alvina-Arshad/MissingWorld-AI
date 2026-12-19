import { expect, test } from "@playwright/test";
import { fresh, loadConfirmedDemo, nav } from "./helpers";

test("complete investigation workflow reproduces the specified numbers", async ({ page }) => {
  await loadConfirmedDemo(page);
  await expect(page.getByText("196/200 verified")).toBeVisible();

  await nav(page, "Statistical Verification");
  await expect(page.getByText("Observed statistic verified")).toBeVisible();
  await expect(page.getByText("Engines agree exactly")).toBeVisible();
  await expect(page.getByRole("cell", { name: "STAFF-TEST-01" })).toBeVisible();

  await nav(page, "Population Explorer");
  await expect(page.getByText("Never observed (missing record)")).toBeVisible();
  await expect(page.getByRole("img", { name: /Population mosaic: 196 observed positive, 4 observed negative, 800 unknown/ })).toBeVisible();

  await nav(page, "Reality Split");
  const a = page.getByRole("region", { name: /World A: Maximum feasible world/ });
  const b = page.getByRole("region", { name: /World B: Minimum feasible world/ });
  await expect(a).toContainText("99.6%");
  await expect(b).toContainText("19.6%");
  await expect(a).toContainText("Threshold satisfied");
  await expect(b).toContainText("Threshold violated");
  await page.getByRole("radio", { name: "Decision boundary" }).click();
  await expect(page.getByRole("region", { name: /Minimally sufficient world/ })).toContainText("80.0%");
  await expect(page.getByRole("region", { name: /Closest failing world/ })).toContainText("79.9%");
  const dl = page.waitForEvent("download");
  await page.getByRole("region", { name: /Minimally sufficient world/ }).getByRole("button", { name: "Export world" }).click();
  expect((await dl).suggestedFilename()).toContain("HYPOTHETICAL");

  await nav(page, "Tipping Point Lab");
  await expect(page.getByText("Exact tipping point")).toBeVisible();
  await expect(page.locator("text=604").first()).toBeVisible();

  await nav(page, "Decision Robustness");
  await expect(page.getByText("Sensitive to missing outcomes", { exact: true })).toBeVisible();
  await page.getByLabel("Minimum positive rate among unknown (%)", { exact: true }).fill("80");
  await expect(page.getByText("Robustly supported across the specified feasible range", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Reset to no assumptions" }).click();
  await expect(page.getByText("Sensitive to missing outcomes", { exact: true })).toBeVisible();

  await nav(page, "Evidence Graph");
  await expect(page.locator(".react-flow__node").filter({ hasText: "Decision verdict" })).toBeVisible();
  await page.getByRole("radio", { name: "Table" }).click();
  await expect(page.getByRole("table")).toContainText("Identification bounds");

  await nav(page, "Integrity Reports");
  await expect(page.getByRole("article", { name: "Integrity report" })).toContainText("Qualified conclusion");
  const dl2 = page.waitForEvent("download");
  await page.getByRole("button", { name: "JSON" }).click();
  expect((await dl2).suggestedFilename()).toMatch(/^MW-.*\.json$/);
  const dl3 = page.waitForEvent("download");
  await page.getByRole("button", { name: "Markdown" }).click();
  expect((await dl3).suggestedFilename()).toBe("missingworld_report.md");
});

test("threshold change recomputes the tipping point", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Tipping Point Lab");
  const num = page.getByLabel("Threshold percent");
  await num.fill("90");
  await num.press("Enter");
  await expect(page.getByText("k ≥ 704")).toBeVisible(); // ceil(0.9*1000 - 196)
});

test("claim review gate and inconsistent reported value", async ({ page }) => {
  await fresh(page);
  await page.getByRole("button", { name: /Open the Aldermoor investigation/ }).click();
  await nav(page, "Statistical Verification");
  await expect(page.getByText("Confirm the claim specification first")).toBeVisible();
  await nav(page, "AI Claim Investigator");
  await page.getByLabel("Reported statistic (%)").fill("95");
  await page.getByRole("button", { name: /Accept & confirm specification/ }).click();
  await nav(page, "Statistical Verification");
  await expect(page.getByText("Observed statistic inconsistent")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "Decision verdict" }).first()).toContainText("Contradicted by supplied evidence");
});

test("prompt-injection document is flagged", async ({ page }) => {
  await fresh(page);
  await nav(page, "AI Claim Investigator");
  await page.locator("#doc-sel").selectOption({ label: "Service review (prompt-injection test)" });
  await expect(page.getByText("Embedded instructions detected.")).toBeVisible();
});

test("public dataset experiment shows hidden ground truth inside bounds", async ({ page }) => {
  await fresh(page);
  await page.getByRole("button", { name: "Load Public Dataset" }).click();
  await page.getByRole("button", { name: /Confirm specification/ }).click();
  await expect(page.getByRole("img", { name: /Identification interval 36.7% to 97.7%/ })).toBeVisible();
  await expect(page.getByText("Public data · controlled mask")).toBeVisible();
});
