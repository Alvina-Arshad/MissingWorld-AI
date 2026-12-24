import { expect, type Page } from "@playwright/test";

export async function fresh(page: Page) {
  await page.goto("/");
  await page.evaluate(() => localStorage.clear());
  await page.goto("/");
}

export async function loadConfirmedDemo(page: Page) {
  await fresh(page);
  await page.getByRole("button", { name: /Open the Aldermoor investigation/ }).click();
  await page.getByRole("button", { name: /Confirm specification/ }).click();
  await expect(page.getByRole("status").filter({ hasText: "Decision verdict" }).first()).toContainText("Not established by supplied evidence");
}

/** Click a sidebar link, first opening the collapsed groups if it is hidden — as a user would. */
export async function nav(page: Page, label: string) {
  const primary = page.getByRole("navigation", { name: "Primary" });
  const link = primary.getByRole("link", { name: label, exact: true });
  const closed = primary.getByRole("button", { expanded: false });
  for (let i = 0; i < 8 && !(await link.isVisible()) && (await closed.count()) > 0; i++) await closed.first().click();
  await link.click();
}
