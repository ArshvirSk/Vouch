import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

/**
 * Accessibility checks without an extra dependency.
 *
 * These are the failures a keyboard or screen-reader user hits first: a page
 * with no h1, controls with no name, inputs with no label, images with no alt,
 * duplicate ids, and a skip link that points nowhere.
 */

const FIXTURES = JSON.parse(
  fs.readFileSync(path.join(process.cwd(), "e2e", "fixtures", "api-responses.json"), "utf8")
) as Record<string, unknown>;

const ID = "11111111-1111-4111-8111-111111111111";

async function mockApi(page: Page) {
  await page.route("http://localhost:8000/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    const body = FIXTURES[pathname];
    if (body !== undefined) return route.fulfill({ status: 200, json: body });
    return route.fulfill({ status: 200, json: {} });
  });
}

async function audit(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const issues: string[] = [];
    const text = (el: Element) => (el.textContent || "").trim().replace(/\s+/g, " ");

    if (document.querySelectorAll("h1").length !== 1) {
      issues.push(`expected one h1, found ${document.querySelectorAll("h1").length}`);
    }
    if (!document.title.trim()) issues.push("empty document title");

    for (const img of Array.from(document.querySelectorAll("img"))) {
      if (!img.hasAttribute("alt")) {
        issues.push(`img without alt: ${img.getAttribute("src") ?? "(no src)"}`);
      }
    }

    for (const el of Array.from(document.querySelectorAll("button, a[href]"))) {
      const name =
        el.getAttribute("aria-label") ||
        el.getAttribute("title") ||
        text(el) ||
        el.querySelector("img")?.getAttribute("alt") ||
        "";
      if (!name.trim()) issues.push(`unnamed ${el.tagName.toLowerCase()}`);
    }

    for (const field of Array.from(
      document.querySelectorAll("input:not([type='hidden']), textarea, select")
    )) {
      const id = field.getAttribute("id");
      const labelled =
        (id && document.querySelector(`label[for="${id}"]`)) ||
        field.getAttribute("aria-label") ||
        field.getAttribute("aria-labelledby") ||
        field.closest("label");
      if (!labelled) {
        issues.push(`unlabelled ${field.tagName.toLowerCase()}: ${field.getAttribute("placeholder") ?? ""}`);
      }
    }

    const ids = Array.from(document.querySelectorAll("[id]")).map((el) => el.id);
    const duplicates = ids.filter((id, index) => ids.indexOf(id) !== index);
    for (const id of new Set(duplicates)) issues.push(`duplicate id: ${id}`);

    const skip = document.querySelector("a[href^='#']");
    if (!skip) {
      issues.push("no skip link");
    } else {
      const target = skip.getAttribute("href")!.slice(1);
      if (!document.getElementById(target)) issues.push(`skip link target missing: #${target}`);
    }

    return Array.from(new Set(issues));
  });
}

const PAGES = [
  { name: "landing", url: "/" },
  { name: "home", url: "/feed" },
  { name: "explore", url: "/explore" },
  { name: "create", url: "/create" },
  { name: "commitment", url: `/commitment/${ID}` },
] as const;

test("public pages pass the accessibility baseline", async ({ page }) => {
  test.setTimeout(120_000);
  await mockApi(page);

  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 });
    for (const entry of PAGES) {
      await page.goto(entry.url);
      await page.waitForLoadState("networkidle");
      const issues = await audit(page);
      expect(issues, `${entry.name} at ${width}px`).toEqual([]);
    }
  }
});

test("the announcement image and card markers are not empty", async ({ page }) => {
  await mockApi(page);
  await page.goto("/feed");
  await expect(page.getByText("Recent Commitments").first()).toBeVisible();

  await page.screenshot({ path: "test-results/feed-card.png", fullPage: true });
  const emptyImages = await page.evaluate(() =>
    Array.from(document.querySelectorAll("img"))
      .filter((img) => img.complete && img.naturalWidth === 0)
      .map((img) => img.getAttribute("src"))
  );
  expect(emptyImages).toEqual([]);
});
