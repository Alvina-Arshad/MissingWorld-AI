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

export async function nav(page: Page, label: string) {
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: label }).click();
}
