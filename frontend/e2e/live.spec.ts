import { test, expect } from "@playwright/test";

/**
 * One real flow against Postgres, the API and the web app.
 *
 * There are no route mocks here. The API must have the demo ward seeded
 * (`python -m scripts.seed_demo_ward`), so the home feed has public civic
 * commitments and every card shows its category label.
 */

const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8000";

test("the API serves health, readiness and metrics for this run", async ({ request }) => {
  const health = await request.get(`${API}/health`);
  expect(health.status()).toBe(200);

  const ready = await request.get(`${API}/ready`);
  expect(ready.status()).toBe(200);

  const metrics = await request.get(`${API}/metrics`);
  expect(metrics.status()).toBe(200);
  const body = await metrics.text();
  expect(body).toContain("vouch_http_requests_total");
  expect(body).toContain('path="/health"');
  expect(body).toContain("vouch_job_runs_total");
  // A scrape must not feed the request counter it reads.
  expect(body).not.toContain('path="/metrics"');
});

test("the live feed shows card labels and opens a commitment", async ({ page }) => {
  await page.goto("/feed");
  await expect(page.getByText("Recent Commitments").first()).toBeVisible();

  const labels = page.getByTestId("card-type-label");
  await expect(labels.first()).toBeVisible();
  const count = await labels.count();
  expect(count).toBeGreaterThan(0);

  for (let i = 0; i < count; i++) {
    await expect(labels.nth(i)).toHaveText(/^(Civic|Vendor|Personal)$/);
    await expect(labels.nth(i).locator("..").locator("svg").first()).toBeVisible();
  }

  // Desktop.
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.screenshot({ path: "test-results/live-feed-desktop.png", fullPage: true });

  // Mobile: the same labels must stay visible and the page must not scroll sideways.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(labels.first()).toBeVisible();
  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1
  );
  expect(overflows).toBe(false);
  await page.screenshot({ path: "test-results/live-feed-mobile.png", fullPage: true });

  await page.setViewportSize({ width: 1440, height: 900 });
  const firstCard = page.locator("a[href^='/commitment/']").first();
  const title = (await firstCard.locator(".feed-card-title").textContent())?.trim() ?? "";
  expect(title.length).toBeGreaterThan(0);
  await firstCard.click();
  // The dev server compiles the commitment route on the first visit, which
  // can take several seconds on a CI runner.
  await expect(page).toHaveURL(/\/commitment\/[0-9a-f-]{36}$/, { timeout: 20_000 });
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(page.getByText(title).first()).toBeVisible();
});
