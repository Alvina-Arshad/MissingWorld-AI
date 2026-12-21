// One-off UI audit: horizontal overflow and clipped controls on every page at the P3 sizes. Not part of CI.
import { chromium } from "@playwright/test";
const BASE = process.argv[2] ?? "http://127.0.0.1:8011";
const OUT = process.argv[3];
const PAGES = ["/", "/data", "/investigator", "/graph", "/verification", "/population", "/reality", "/tipping", "/robustness", "/optimizer", "/repair", "/reports", "/replay", "/arena", "/settings", "/methodology", "/multiclaim", "/adversarial", "/decision", "/certificates", "/sensitivity", "/reliability", "/builder", "/investigate"];
const SIZES = [[1920, 1080], [1440, 960], [1280, 800], [1024, 768], [768, 1024], [390, 844], [320, 640]];
const b = await chromium.launch();
const problems = [];
for (const [w, h] of SIZES) {
  const ctx = await b.newContext({ viewport: { width: w, height: h } });
  const p = await ctx.newPage();
  for (const path of PAGES) {
    await p.goto(BASE + path);
    await p.waitForLoadState("networkidle");
    await p.waitForTimeout(250);
    const r = await p.evaluate(() => {
      const de = document.documentElement;
      const over = de.scrollWidth - de.clientWidth;
      const clipped = [...document.querySelectorAll("main button, main a.btn-primary, main a.btn-secondary")].filter((e) => {
        const b = e.getBoundingClientRect(); return b.width > 0 && (b.right > de.clientWidth + 1 || b.left < -1);
      }).map((e) => (e.textContent || "").trim().slice(0, 40));
      return { over, clipped };
    });
    if (r.over > 1 || r.clipped.length) problems.push(`${w}x${h} ${path}: overflow ${r.over}px; clipped ${JSON.stringify(r.clipped.slice(0, 4))}`);
  }
  if (OUT) { await p.goto(BASE + "/investigate"); await p.waitForLoadState("networkidle"); await p.screenshot({ path: `${OUT}/investigate_${w}.png`, fullPage: false }); }
  await ctx.close();
}
await b.close();
console.log(problems.length ? problems.join("\n") : "no overflow or clipped controls on any page at any size");
