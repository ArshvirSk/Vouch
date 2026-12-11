import { defineConfig, devices } from "@playwright/test";

/**
 * Live-stack run: no API mocks and no web server started here.
 *
 * Use it only when Postgres, the API and the web app are already running.
 * The CI `e2e-live` job starts them, and `e2e/live.spec.ts` explains what it
 * checks. `playwright.config.ts` is the default, mocked run.
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:3100";

export default defineConfig({
  testDir: "./e2e",
  testMatch: /live\.spec\.ts/,
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium-live",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
