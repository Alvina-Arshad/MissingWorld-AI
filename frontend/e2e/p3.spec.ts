import { expect, test } from "@playwright/test";
import { fresh, nav } from "./helpers";

test("autonomous investigation: Halvern guided run, contradiction, hypothetical correction, verified certificates", async ({ page }) => {
  test.setTimeout(120_000);
  await fresh(page);
  await page.getByTestId("start-guided").click();
  await expect(page.getByRole("heading", { name: "Autonomous Investigation", exact: true })).toBeVisible();
  await expect(page.getByText("Saved reference extraction (not AI)")).toBeVisible({ timeout: 20_000 });
  const confirm = page.getByTestId("confirm-constraints");
  await expect(confirm).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("tested, not assumed").first()).toBeVisible();
  await confirm.click();
  await expect(page.getByText("The report contradicts itself")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main")).toContainText("Overall, 94% of respondents were satisfied");
  await page.getByTestId("set-aside-s15").click();
  const verdict = page.getByTestId("verdict");
  await expect(verdict).toContainText("contradict each other", { timeout: 60_000 });
  await expect(verdict).toContainText("not established");
  const main = page.locator("main");
  await expect(main).toContainText("1,488");
  await expect(main).toContainText("23% – 98%");
  await expect(main).toContainText("Hypothetical correction applied for exploration");
  await expect(main).toContainText("8 passed");
  await expect(main).toContainText("all traced");
  await main.getByRole("button", { name: "Verify", exact: true }).nth(1).click();
  await expect(main).toContainText("Every claimed result verified", { timeout: 20_000 });
  // every certificate must still verify after the browser has parsed it (JSON number round trip)
  const verify = main.getByRole("button", { name: "Verify", exact: true });
  for (let i = 0; i < await verify.count(); i++) await verify.nth(i).click();
  await expect(main.getByText(/Nothing failed|Every claimed result verified/)).toHaveCount(4, { timeout: 30_000 });
  await expect(main.getByText(/^Failed:/)).toHaveCount(0);
});

test("autonomous investigation: asks only the material question and reports the rest as conditional", async ({ page }) => {
  test.setTimeout(90_000);
  await fresh(page);
  await nav(page, "Autonomous Investigation");
  await page.locator("li", { hasText: "87% of whom?" }).getByRole("button", { name: /Investigate/ }).click();
  await expect(page.getByText("1 question(s) change the answer")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/Does '87% of customers' mean/)).toBeVisible();
  await expect(page.locator("main")).toContainText("does not change the answer");
  await page.getByTestId("confirm-constraints").click();
  await expect(page.getByTestId("verdict")).toContainText("not established", { timeout: 40_000 });
  await expect(page.locator("main")).toContainText("Conditional:");
});

test("autonomous investigation: AI buttons need a configured provider (none in this test server)", async ({ page }) => {
  await fresh(page);
  await nav(page, "Autonomous Investigation");
  await expect(page.getByText(/No AI key is configured on this server/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("button", { name: "Run with live AI extraction" })).toHaveCount(0);
});
