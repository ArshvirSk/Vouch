import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * Signed-in pages: My commitments and Saved.
 *
 * The session comes from the Playwright-only E2E auth hook, which the dev
 * server enables with NEXT_PUBLIC_E2E_AUTH=true (see playwright.config.ts).
 * API responses are the recorded fixtures.
 */

const SHOTS = path.join(process.cwd(), "e2e", "screenshots");
const FIXTURES = JSON.parse(
  fs.readFileSync(path.join(process.cwd(), "e2e", "fixtures", "api-responses.json"), "utf8")
) as Record<string, unknown>;

const USER = {
  id: "22222222-2222-4222-8222-222222222222",
  handle: "demo_resident",
  token: "e2e-token",
};

async function mockApi(page: Page) {
  await page.route("http://localhost:8000/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    const body = FIXTURES[pathname];
    if (body !== undefined) return route.fulfill({ status: 200, json: body });
    return route.fulfill({ status: 200, json: {} });
  });
}

async function signedInPage(browser: import("@playwright/test").Browser, width: number, height: number) {
  const context = await browser.newContext({ viewport: { width, height } });
  await context.addInitScript((user) => {
    localStorage.setItem("vouch_e2e_user", JSON.stringify(user));
  }, USER);
  const page = await context.newPage();
  await mockApi(page);
  return { context, page };
}

test("my commitments and saved render for a signed-in user at desktop and 390", async ({ browser }) => {
  test.setTimeout(120_000);

  for (const viewport of [
    { name: "desktop", width: 1280, height: 900 },
    { name: "390", width: 390, height: 844 },
  ]) {
    const { context, page } = await signedInPage(browser, viewport.width, viewport.height);

    await page.goto("/my-commitments");
    await expect(page.getByRole("heading", { name: "My commitments" })).toBeVisible();
    await expect(
      page.getByText("Repair 12 streetlights on Market Road").first()
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SHOTS, `signed-in-${viewport.name}-my-commitments.png`),
      fullPage: true,
    });

    await page.goto("/saved");
    await expect(page.getByRole("heading", { name: "Saved" })).toBeVisible();
    await expect(
      page.getByText("Repair 12 streetlights on Market Road").first()
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SHOTS, `signed-in-${viewport.name}-saved.png`),
      fullPage: true,
    });

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1
    );
    expect(overflow, `${viewport.name} horizontal scroll`).toBe(false);

    await context.close();
  }
});
