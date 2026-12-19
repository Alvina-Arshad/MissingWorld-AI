import { expect, test } from "@playwright/test";
import { fresh, nav } from "./helpers";

test("dataset upload, validation errors, profiling and removal", async ({ page }) => {
  await fresh(page);
  await nav(page, "Data Workspace");
  await page.locator("#file").setInputFiles({ name: "bad.csv", mimeType: "text/csv", buffer: Buffer.from("id,ID\n1,2\n") });
  await expect(page.getByText(/Duplicate column headers/)).toBeVisible();
  const csv = "id;outcome;region\n1;yes;N\n2;no;S\n2;no;S\n3;;N\n4;maybe;S\n";
  await page.locator("#file").setInputFiles({ name: "survey.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
  await expect(page.getByText(/Imported survey.csv: 5 rows/)).toBeVisible();
  await expect(page.getByRole("cell", { name: /survey\.csv/ }).first()).toBeVisible();
  await expect(page.getByText("Detected delimiter ';'.", { exact: false })).toBeVisible();
  // manual specification with a manual population total
  await page.getByLabel("Observed identifier (matching key)").selectOption("id");
  await page.getByLabel("Manual population total (N)").fill("10");
  await page.getByLabel("Outcome column").selectOption("outcome");
  await page.getByLabel("Classification of yes").selectOption("pos");
  await page.getByLabel("Classification of no").selectOption("neg");
  await page.getByRole("button", { name: "Review claim specification" }).click();
  await page.getByRole("button", { name: /Accept & confirm specification/ }).click();
  await nav(page, "Statistical Verification");
  await expect(page.getByText("1 / 2").first()).toBeVisible(); // id 2 deduplicated, 3 blank, 4 invalid
  await nav(page, "Data Workspace");
  await page.getByRole("button", { name: "Remove survey.csv" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page.getByText("Removed survey.csv")).toBeVisible();
});
