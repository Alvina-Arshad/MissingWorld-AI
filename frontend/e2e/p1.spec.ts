import { expect, test } from "@playwright/test";
import { fresh, loadConfirmedDemo, nav } from "./helpers";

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

test("evidence repair: verified statement, number provenance, AI reword needs a key", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "Evidence Repair Studio");
  const cmp = page.getByRole("region", { name: "Original claim and evidence-qualified statement" });
  // the statement is assembled only from engine values (604 of 800 = 75.5%, bounds 19.6%–99.6%)
  await expect(cmp).toContainText("between 19.6% and 99.6%", { timeout: 20_000 });
  await expect(cmp).toContainText("at least 604 of the 800 unknown outcomes (75.5%)");
  await expect(cmp.getByText(/^\d+ of \d+ numbers engine-verified$/)).toBeVisible();
  const prov = page.getByRole("region", { name: "Number provenance" });
  await expect(prov.getByText("not an engine value")).toHaveCount(0);
  expect(await prov.getByText("verified", { exact: true }).count()).toBeGreaterThan(5);
  // no AI key on this test server: rewording cannot run, the verified statement still works
  await expect(page.getByRole("button", { name: /Reword for a general audience \(AI\)/ })).toBeDisabled();
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download" }).click()]);
  expect(dl.suggestedFilename()).toBe("missingworld_evidence_repair.md");
  const fs = await import("node:fs");
  const md = fs.readFileSync(await dl.path(), "utf8");
  expect(md).toContain("it would hold only if at least 604 of the 800 unknown outcomes (75.5%) turned out");
});

test("investigation replay: hash chain, re-computation, export and tamper detection", async ({ page }, info) => {
  await loadConfirmedDemo(page);
  await nav(page, "Evidence Optimizer");
  await expect(page.getByText("Plan independently verified").first()).toBeVisible({ timeout: 20_000 });
  await nav(page, "Investigation Replay");
  const tl = page.getByRole("region", { name: "Timeline" });
  await expect(tl.getByRole("button", { name: /1\. Verified analysis/ })).toBeVisible();
  await expect(tl.getByRole("button", { name: /Evidence collection plan/ })).toBeVisible();
  await page.getByRole("button", { name: "Re-verify now" }).click();
  const ev = page.getByRole("region", { name: "Export and verify" });
  await expect(ev.getByText("hash chain intact")).toBeVisible({ timeout: 20_000 });
  await expect(ev.getByText(/× re-computed: identical/)).toBeVisible();
  await expect(ev.getByText(/re-computed: differs/)).toHaveCount(0);
  // export, verify the file as a stranger would, then tamper with one recorded number
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export bundle" }).click()]);
  const path = info.outputPath("bundle.json");
  await dl.saveAs(path);
  await page.locator("#rp-file").setInputFiles(path);
  await expect(ev.getByText("Verified: bundle.json")).toBeVisible();
  await expect(ev.getByText("hash chain intact")).toBeVisible();
  const fs = await import("node:fs");
  const bundle = JSON.parse(fs.readFileSync(path, "utf8"));
  const step = bundle.events.find((x: { kind: string }) => x.kind === "analysis_run");
  step.payload.summary.verdict = "established_met";
  const bad = info.outputPath("tampered.json");
  fs.writeFileSync(bad, JSON.stringify(bundle));
  await page.locator("#rp-file").setInputFiles(bad);
  await expect(ev.getByText("Verified: tampered.json")).toBeVisible();
  await expect(ev.getByText("hash chain broken: the bundle was edited")).toBeVisible();
});

test("ai challenge arena: saved results are labelled, side-by-side answers, live run needs a key", async ({ page }) => {
  await loadConfirmedDemo(page);
  await nav(page, "AI Challenge Arena");
  const score = page.getByRole("region", { name: "Scoreboard" });
  await expect(score.getByText("Saved results", { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(score).toContainText("this is not a new inference");
  await expect(score).toContainText("Correct verdict");
  await expect(score).toContainText("Unsupported conclusions");
  const matrix = page.getByRole("region", { name: "Scenarios" });
  await expect(matrix.getByRole("row")).toHaveCount(13);
  await matrix.getByText("Percentage of inspected homes reported as all homes").click();
  const detail = page.getByRole("region", { name: "Percentage of inspected homes reported as all homes" });
  await expect(detail.getByText("Stored response (replay)")).toHaveCount(2);
  await expect(detail.getByText("A · Model alone")).toBeVisible();
  await expect(detail.getByText("B · Model + MissingWorld tools")).toBeVisible();
  await expect(detail.getByText(/Ground truth \(brute force over every possible outcome\)/)).toBeVisible();
  // the tool-assisted answer shows the engine calls it made
  await expect(detail.getByText("Tool calls (computed by the MissingWorld engine)")).toBeVisible();
  await expect(page.getByRole("button", { name: "Run live" })).toBeDisabled();
});

test("public experiments: Adult income (at-most claim) and Bank marketing load with hidden ground truth", async ({ page }) => {
  await fresh(page);
  await page.getByRole("button", { name: "Adult income", exact: true }).click();
  await page.getByRole("button", { name: /Confirm specification/ }).click();
  const verdict = page.getByRole("status").filter({ hasText: "Decision verdict" }).first();
  await expect(verdict).toContainText("Not established by supplied evidence", { timeout: 30_000 });
  await expect(page.getByText("Hidden truth 23.9%")).toBeVisible();
  await expect(page.getByText(/the threshold holds only if at most/)).toBeVisible();
  await expect(page.getByText("Among the 14,661 individuals with a valid observed outcome", { exact: false })).toBeVisible();
  await nav(page, "Reality Split");
  await expect(page.getByText("Maximum positive unknowns")).toBeVisible({ timeout: 20_000 });
  await page.locator("#inv-select").selectOption("bank-mnar");
  const dlg = page.getByRole("dialog");
  if (await dlg.isVisible().catch(() => false)) await dlg.getByRole("button", { name: /Switch|Discard|Continue|Load/ }).first().click();
  await nav(page, "Overview");
  await page.getByRole("button", { name: /Confirm specification/ }).click();
  await expect(verdict).toContainText("Not established by supplied evidence", { timeout: 30_000 });
  await expect(page.getByText("Hidden truth 11.7%")).toBeVisible();
});
