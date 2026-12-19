import { defineConfig, devices } from "@playwright/test";

// Runs against the production build served by the FastAPI backend (same origin as deployment).
export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"], ["json", { outputFile: "test-results/e2e-results.json" }]],
  use: { baseURL: "http://127.0.0.1:8010", trace: "retain-on-failure" },
  webServer: {
    command: "cd ../backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010",
    url: "http://127.0.0.1:8010/api/health",
    reuseExistingServer: !process.env.CI,
    env: { GEMINI_API_KEY: "" },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
});
