import { test, expect, type BrowserContext, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SHOTS = path.join(process.cwd(), "e2e", "screenshots");
fs.mkdirSync(SHOTS, { recursive: true });

const COMMITMENT = {
  id: "11111111-1111-4111-8111-111111111111",
  author_id: "22222222-2222-4222-8222-222222222222",
  accountable_id: null,
  title: "Repair 12 streetlights on Market Road",
  description: "Demo Ward 12 civic promise for the UI smoke test.",
  measurable_condition:
    "All 12 streetlights work after dark, checked with geotagged night photos.",
  deadline: "2027-01-15T00:00:00",
  status: "in_verification",
  content_hash: "demo",
  created_at: "2026-11-01T00:00:00",
  resolved_at: null,
  onchain_tx_hash: null,
  is_public: true,
  jury_pool_size: 5,
  category: "civic",
  official_name: "Demo Corporator",
  official_role: "Ward Corporator",
  ward: "Demo Ward 12",
  source_type: "crowd",
  source_citation: null,
  juror_count: 5,
  evidence_count: 1,
  vote_count: 0,
  author: {
    id: "22222222-2222-4222-8222-222222222222",
    handle: "demo_resident",
    reputation_score: 42,
    current_streak: 2,
    created_at: "2026-01-01T00:00:00",
  },
};

const TRANSLATIONS = {
  en: {
    recent: "Recent Commitments",
    create: "What are you committing to?",
    cast: "Cast Your Vote",
    met: "Commitment Met",
  },
  hi: {
    recent: "हाल की प्रतिबद्धताएं",
    create: "आप किस बात का वादा कर रहे हैं?",
    cast: "अपना वोट डालें",
    met: "प्रतिबद्धता पूरी हुई",
  },
  mr: {
    recent: "अलीकडील प्रतिबद्धता",
    create: "तुम्ही कशाची प्रतिबद्धता घेत आहात?",
    cast: "तुमचे मत द्या",
    met: "प्रतिबद्धता पूर्ण",
  },
} as const;

type Locale = keyof typeof TRANSLATIONS;

const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 900 },
  { name: "360", width: 360, height: 740 },
  { name: "390", width: 390, height: 844 },
] as const;

const API_FIXTURES = JSON.parse(
  fs.readFileSync(path.join(process.cwd(), "e2e", "fixtures", "api-responses.json"), "utf8")
) as Record<string, unknown>;

async function mockApi(page: Page) {
  await page.route("http://localhost:8000/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    const body = API_FIXTURES[pathname];
    if (body !== undefined) return route.fulfill({ status: 200, json: body });
    return route.fulfill({ status: 200, json: {} });
  });
}

async function moderatorContext(
  browser: import("@playwright/test").Browser,
  locale: Locale,
  viewport: { width: number; height: number }
) {
  const context = await contextFor(browser, locale, viewport);
  await context.addInitScript(() => {
    localStorage.setItem(
      "vouch_e2e_user",
      JSON.stringify({
        id: "99999999-9999-4999-8999-999999999999",
        handle: "mod_reviewer",
        token: "e2e-moderator-token",
      })
    );
  });
  return context;
}

/** Report clipped or horizontally overflowing content, without tap-target rules. */
async function checkOverflow(page: Page, label: string) {
  const issues = await page.evaluate(() => {
    const found: string[] = [];
    const viewportWidth = window.innerWidth;
    if (document.documentElement.scrollWidth > viewportWidth + 1) {
      found.push(
        `page horizontal scroll: ${document.documentElement.scrollWidth}px > ${viewportWidth}px`
      );
    }
    for (const element of Array.from(document.querySelectorAll("body *"))) {
      const node = element as HTMLElement;
      const style = window.getComputedStyle(node);
      if (style.display === "none" || style.visibility === "hidden") continue;
      if (node.clientWidth === 0 || node.clientHeight === 0) continue;
      if (node.closest("[aria-hidden='true']")) continue;
      // A screen-reader-only element is a 1px box with clipped text (the
      // hidden h1 on /create is one). It holds no visible layout.
      const box = node.getBoundingClientRect();
      if (box.width <= 1 || box.height <= 1) continue;
      const text = (node.textContent || "").trim().replace(/\s+/g, " ");
      if (!text) continue;
      const clippedX =
        node.scrollWidth > node.clientWidth + 1 &&
        (style.overflowX === "hidden" || style.overflowX === "clip");
      if (clippedX) {
        found.push(`clipped ${node.tagName}: ${text.slice(0, 60)}`);
      }
      const rect = node.getBoundingClientRect();
      if (rect.width > 0 && rect.right > viewportWidth + 1) {
        found.push(
          `overflow ${node.tagName}.${node.className || "-"}: right=${Math.round(rect.right)}`
        );
      }
    }
    return Array.from(new Set(found)).slice(0, 30);
  });
  console.log(`OVERFLOW ${label}: ${JSON.stringify(issues)}`);
  return issues;
}

async function checkLayout(page: Page, label: string) {
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await page.waitForTimeout(100);
  const issues = await page.evaluate(() => {
    const found: string[] = [];
    const viewportWidth = window.innerWidth;
    const mobile = viewportWidth <= 960;
    const doc = document.documentElement;
    if (doc.scrollWidth > viewportWidth + 1) {
      found.push(`page horizontal scroll: ${doc.scrollWidth}px > ${viewportWidth}px`);
      if (mobile) {
        for (const element of Array.from(document.querySelectorAll("body *"))) {
          const node = element as HTMLElement;
          const rect = node.getBoundingClientRect();
          if (rect.right > viewportWidth + 1 && rect.width > 0) {
            found.push(
              `wide ${node.tagName}.${node.className || "-"}: right=${Math.round(rect.right)} left=${Math.round(rect.left)} width=${Math.round(rect.width)} html=${node.outerHTML.slice(0, 120)}`
            );
          }
        }
      }
    }

    const nav = document.querySelector(".mobile-nav") as HTMLElement | null;
    const navStyle = nav ? window.getComputedStyle(nav) : null;
    const navRect = nav && navStyle?.display !== "none" ? nav.getBoundingClientRect() : null;
    if (navRect && navRect.bottom > window.innerHeight + 1) {
      found.push(`bottom nav exceeds viewport: ${navRect.bottom}px`);
    }

    for (const element of Array.from(document.querySelectorAll("body *"))) {
      const node = element as HTMLElement;
      const style = window.getComputedStyle(node);
      if (style.display === "none" || style.visibility === "hidden") continue;
      if (node.clientWidth === 0 || node.clientHeight === 0) continue;
      if (node.closest("[aria-hidden='true']")) continue;
      // A screen-reader-only element is a 1px box with clipped text (the
      // hidden h1 on /create is one). It holds no visible layout.
      const box = node.getBoundingClientRect();
      if (box.width <= 1 || box.height <= 1) continue;
      const text = (node.textContent || "").trim().replace(/\s+/g, " ");
      if (!text) continue;

      const clippedX =
        node.scrollWidth > node.clientWidth + 1 &&
        (style.overflowX === "hidden" || style.overflowX === "clip");
      const clippedY =
        node.scrollHeight > node.clientHeight + 1 &&
        (style.overflowY === "hidden" || style.overflowY === "clip");
      if (mobile && (clippedX || clippedY)) {
        found.push(`clipped text ${node.tagName}.${node.className || "-"}: ${text.slice(0, 60)}`);
      }

      const clickable = node.matches("button, select, a.btn, [role='button'], .mobile-nav-item");
      if (mobile && clickable && style.pointerEvents !== "none") {
        const rect = node.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0 && rect.height < 44) {
          found.push(`small tap target ${node.tagName}.${node.className || "-"}: ${Math.round(rect.height)}px`);
        }
        if (navRect && !nav?.contains(node) && rect.top < navRect.bottom && rect.bottom > navRect.top) {
          found.push(`overlaps bottom nav ${node.tagName}.${node.className || "-"}: ${text.slice(0, 40)}`);
        }
      }
    }
    return Array.from(new Set(found)).slice(0, 20);
  });
  await page.evaluate(() => window.scrollTo(0, 0));
  if (issues.length) {
    console.log(`LAYOUT ${label}: ${JSON.stringify(issues)}`);
  }
  return issues;
}

async function contextFor(
  browser: import("@playwright/test").Browser,
  locale: Locale,
  viewport: { width: number; height: number }
) {
  const context: BrowserContext = await browser.newContext({
    viewport: { width: viewport.width, height: viewport.height },
  });
  await context.addInitScript((value) => {
    localStorage.setItem("vouch_locale", value);
  }, locale);
  return context;
}

test("smoke en/hi/mr at desktop and mobile widths", async ({ browser }) => {
  test.setTimeout(180_000);
  const report: Record<string, unknown> = {};

  for (const viewport of VIEWPORTS) {
    const viewportReport: Record<string, unknown> = {};
    for (const locale of ["en", "hi", "mr"] as Locale[]) {
      const context = await contextFor(browser, locale, viewport);
      const page = await context.newPage();
      await mockApi(page);
      const copy = TRANSLATIONS[locale];
      const localeReport: Record<string, unknown> = {};
      const prefix = `${viewport.name}-${locale}`;

      await page.goto("/feed");
      await expect(page.getByText(copy.recent).first()).toBeVisible();
      await page.waitForLoadState("networkidle", { timeout: 5000 }).catch(() => {});
      await page
        .locator(".leaflet-tile-loaded")
        .first()
        .waitFor({ state: "attached", timeout: 4000 })
        .catch(() => {});
      await page.waitForTimeout(400);
      await page.screenshot({
        path: path.join(SHOTS, `${prefix}-home.png`),
        fullPage: viewport.name === "desktop",
      });
      localeReport.home = await checkLayout(page, `${prefix}-home`);

      await page.goto("/create");
      await expect(page.getByText(copy.create).first()).toBeVisible();
      await page.screenshot({ path: path.join(SHOTS, `${prefix}-create.png`), fullPage: true });
      localeReport.create = await checkLayout(page, `${prefix}-create`);

      await page.goto("/commitment/11111111-1111-4111-8111-111111111111");
      await expect(page.getByText(COMMITMENT.title).first()).toBeVisible();
      await page.screenshot({
        path: path.join(SHOTS, `${prefix}-commitment.png`),
        fullPage: true,
      });
      localeReport.commitment = await checkLayout(page, `${prefix}-commitment`);

      await page.goto("/ui-smoke");
      await expect(page.getByText(copy.cast).first()).toBeVisible();
      await expect(page.getByText(copy.met).first()).toBeVisible();
      await page.screenshot({ path: path.join(SHOTS, `${prefix}-voting.png`), fullPage: true });
      localeReport.voting = await checkLayout(page, `${prefix}-voting`);

      const pageIssues = Object.values(localeReport).flat() as string[];
      expect(pageIssues, `${prefix} layout`).toEqual([]);
      viewportReport[locale] = localeReport;
      await context.close();
    }
    report[viewport.name] = viewportReport;
  }

  fs.writeFileSync(
    path.join(SHOTS, "layout-report.json"),
    JSON.stringify(report, null, 2)
  );
  console.log("SMOKE_REPORT " + JSON.stringify(report));
});

const REVIEW_VIEWPORTS = [
  { name: "1280", width: 1280, height: 900 },
  { name: "390", width: 390, height: 844 },
] as const;

test("voided vote and moderation page at 1280 and 390 in en/hi/mr", async ({ browser }) => {
  test.setTimeout(240_000);
  for (const viewport of REVIEW_VIEWPORTS) {
    for (const locale of ["en", "hi", "mr"] as Locale[]) {
      const context = await contextFor(browser, locale, viewport);
      const page = await context.newPage();
      await mockApi(page);
      const prefix = `review-${viewport.name}-${locale}`;

      await page.goto("/commitment/11111111-1111-4111-8111-111111111111");
      await expect(page.getByText(COMMITMENT.title).first()).toBeVisible();
      await expect(page.getByTestId("voided-votes")).toBeVisible();
      await page.screenshot({
        path: path.join(SHOTS, `${prefix}-commitment-voided.png`),
        fullPage: true,
      });

      await page.goto("/moderation");
      await expect(
        page.getByRole("heading", { name: "Moderation" })
      ).toBeVisible();
      await page.screenshot({
        path: path.join(SHOTS, `${prefix}-moderation.png`),
        fullPage: true,
      });
      await context.close();
    }
  }
});

const MODERATOR_VIEWPORTS = [
  { name: "mod-1280", width: 1280, height: 900 },
  { name: "mod-390", width: 390, height: 844 },
] as const;

test("moderator session shows metrics and flag controls at 1280 and 390", async ({ browser }) => {
  test.setTimeout(240_000);
  const report: Record<string, string[]> = {};

  for (const viewport of MODERATOR_VIEWPORTS) {
    for (const locale of ["en", "hi", "mr"] as Locale[]) {
      const context = await moderatorContext(browser, locale, viewport);
      const page = await context.newPage();
      await mockApi(page);
      const prefix = `${viewport.name}-${locale}`;

      await page.goto("/moderation");
      await expect(page.getByText("Bridging metrics")).toBeVisible();
      await expect(page.getByText("Civic verdicts:")).toBeVisible();
      await page.getByRole("button", { name: /^Reports \(/ }).click();
      await expect(page.getByRole("button", { name: "Clear flag" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Confirm sybil" })).toBeVisible();
      await expect(
        page.getByRole("button", { name: "Suspend accounts" })
      ).toBeVisible();
      // The fixed bottom nav is hidden for the capture only, so the whole
      // action row is visible; the real page keeps it.
      await page.addStyleTag({ content: ".mobile-nav { display: none !important; }" });
      await page.waitForTimeout(100);
      await page.screenshot({
        path: path.join(SHOTS, `${prefix}-moderation-moderator.png`),
        fullPage: true,
      });
      report[prefix] = await checkOverflow(page, `${prefix}-moderation`);
      await context.close();
    }
  }

  fs.writeFileSync(
    path.join(SHOTS, "moderation-overflow-report.json"),
    JSON.stringify(report, null, 2)
  );
  const all = Object.values(report).flat();
  expect(all, "moderation overflow").toEqual([]);
});

test("flagged bridging verdict shows Verified, under review", async ({ page }) => {
  const id = "11111111-1111-4111-8111-111111111111";
  await mockApi(page);
  await page.route(`http://localhost:8000/commitments/${id}/bridging`, (route) => {
    const data = structuredClone(
      API_FIXTURES[`/commitments/${id}/bridging`]
    ) as { latest: Record<string, unknown> };
    data.latest.bridging_flagged = true;
    data.latest.reason = "flagged_cluster_overlap";
    return route.fulfill({ status: 200, json: data });
  });
  await page.goto(`/commitment/${id}`);
  await expect(page.getByText("Verified, under review").first()).toBeVisible();
});

test("a civic commitment with no verdict history renders", async ({ page }) => {
  const id = "11111111-1111-4111-8111-111111111111";
  await mockApi(page);
  // An empty list once made the chart build its date axis from Infinity, and
  // the page fell into the error boundary. Keep that from coming back.
  await page.route(`http://localhost:8000/commitments/${id}/verdict-history`, (route) =>
    route.fulfill({
      status: 200,
      json: { commitment_id: id, juror_count: 0, snapshots: [] },
    })
  );
  await page.goto(`/commitment/${id}`);

  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Repair 12 streetlights on Market Road"
  );
  await expect(page.getByText("Not enough history yet")).toBeVisible();
  await expect(page.getByText(/This page could/)).toHaveCount(0);
});

test("a crashing page reports itself and shows the error boundary", async ({ page }) => {
  const id = "11111111-1111-4111-8111-111111111111";
  const reports: Record<string, unknown>[] = [];
  await mockApi(page);

  // A broken API sends no list at all, which throws while the page renders.
  await page.route(`http://localhost:8000/commitments/${id}/verdict-history`, (route) =>
    route.fulfill({
      status: 200,
      json: { commitment_id: id, juror_count: 0, snapshots: null },
    })
  );
  await page.route("http://localhost:8000/client-errors", (route) => {
    reports.push(route.request().postDataJSON());
    return route.fulfill({ status: 202, json: { received: true, request_id: "report-123" } });
  });

  await page.goto(`/commitment/${id}`);

  await expect(
    page.getByRole("heading", { name: "Something went wrong on this page" })
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to the feed" })).toBeVisible();
  // The shell is still there: the header keeps its links.
  await expect(page.getByRole("link", { name: "Civic" }).first()).toBeVisible();

  await expect(page.getByTestId("error-reference")).toContainText("report-123");
  await page.screenshot({ path: "test-results/error-boundary.png", fullPage: true });
  // Dev mode runs effects twice, so allow more than one report.
  expect(reports.length).toBeGreaterThan(0);
  expect(reports[0].page).toBe(`/commitment/${id}`);
  expect(String(reports[0].message)).toContain("null");
});

test("snapshots with an unreadable date are skipped, not fatal", async ({ page }) => {
  const id = "11111111-1111-4111-8111-111111111111";
  await mockApi(page);
  await page.route(`http://localhost:8000/commitments/${id}/verdict-history`, (route) =>
    route.fulfill({
      status: 200,
      json: {
        commitment_id: id,
        juror_count: 2,
        snapshots: [
          { id: "a", met: 1, broken: 0, abstain: 0, jurors: 1, event_label: null, event_type: "status", created_at: "not-a-date" },
          { id: "b", met: 1, broken: 1, abstain: 0, jurors: 2, event_label: "First vote", event_type: "status", created_at: "also-not-a-date" },
        ],
      },
    })
  );

  await page.goto(`/commitment/${id}`);

  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Repair 12 streetlights on Market Road"
  );
  await expect(page.getByText("Not enough history yet")).toBeVisible();
  await expect(page.getByText("Something went wrong on this page")).toHaveCount(0);
});

test("landing page renders cleanly at 1440px (normal and full page)", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText("Promises, Proven.").first()).toBeVisible();
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.waitForTimeout(200);

  await page.screenshot({
    path: path.join(SHOTS, "landing-1440-normal.png"),
    fullPage: false,
  });
  await page.screenshot({
    path: path.join(SHOTS, "landing-1440-full.png"),
    fullPage: true,
  });

  const issues = await checkLayout(page, "landing-1440");
  expect(issues, "landing-1440 layout").toEqual([]);
  await context.close();
});
