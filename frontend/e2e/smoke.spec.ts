import { test, expect, type BrowserContext, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SHOTS = path.join(process.cwd(), "e2e", "screenshots");
fs.mkdirSync(SHOTS, { recursive: true });

const COMMITMENT = {
  id: "demo-1",
  author_id: "user-1",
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
    id: "user-1",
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

async function mockApi(page: Page) {
  await page.route("http://localhost:8000/**", async (route) => {
    const url = new URL(route.request().url());
    const pathname = url.pathname;
    const json = (body: unknown) => route.fulfill({ status: 200, json: body });

    if (pathname === "/commitments") {
      return json({ commitments: [COMMITMENT], total: 1 });
    }
    if (pathname === "/commitments/demo-1") return json(COMMITMENT);
    if (pathname === "/commitments/demo-1/evidence") {
      return json([
        {
          id: "ev-1",
          commitment_id: "demo-1",
          submitter_id: "user-1",
          type: "text",
          content: "Ward engineer marked all 12 lights as working.",
          content_hash: "hash",
          submitted_at: "2026-12-01T00:00:00",
        },
      ]);
    }
    if (pathname === "/commitments/demo-1/jury-pool") {
      return json({
        pool_size: 5,
        target_size: 5,
        user_has_joined: false,
        user_staked_amount: 0,
        available_stake: 10,
        eligible: true,
        reason: null,
      });
    }
    if (pathname === "/commitments/demo-1/verdict-history") {
      return json({
        commitment_id: "demo-1",
        juror_count: 5,
        snapshots: [
          {
            id: "snap-1",
            met: 3,
            broken: 1,
            abstain: 1,
            jurors: 5,
            event_label: "Voting opened",
            event_type: "status",
            created_at: "2026-12-01T00:00:00",
          },
          {
            id: "snap-2",
            met: 4,
            broken: 1,
            abstain: 0,
            jurors: 5,
            event_label: "Jury verdict",
            event_type: "status",
            created_at: "2026-12-02T00:00:00",
          },
        ],
      });
    }
    if (pathname === "/commitments/demo-1/bridging") {
      return json({
        commitment_id: "demo-1",
        category: "civic",
        latest: {
          id: "br-1",
          commitment_id: "demo-1",
          verdict: "met",
          applied: false,
          cluster_count: 0,
          winning_clusters: 0,
          reason: "insufficient_history",
          clusters: [],
          created_at: "2026-12-01T00:00:00",
        },
        history: [],
      });
    }
    if (pathname.endsWith("/votes")) return json([]);
    if (pathname === "/notifications") return json([]);
    if (pathname === "/area/wards") return json([]);
    if (pathname === "/area/activity") {
      return json({
        area: {
          ward: "Demo Ward 12",
          pincodes: [],
          center: { lat: null, lng: null },
          radius_km: 5,
        },
        civic_count: 1,
        vendor_count: 0,
        in_verification_count: 1,
        in_verification_civic: 1,
        in_verification_vendor: 0,
        pins: [],
      });
    }
    if (pathname === "/saved") return json([]);
    return json({});
  });
}

async function checkLayout(page: Page, label: string) {
  const issues = await page.evaluate(() => {
    const found: string[] = [];
    for (const element of Array.from(document.querySelectorAll("body *"))) {
      const node = element as HTMLElement;
      const style = window.getComputedStyle(node);
      if (style.display === "none" || style.visibility === "hidden") continue;
      if (node.clientWidth === 0 || node.clientHeight === 0) continue;
      if (!(node.textContent || "").trim()) continue;
      const horizontal = node.scrollWidth > node.clientWidth + 1;
      const vertical = node.scrollHeight > node.clientHeight + 1;
      if (
        (horizontal || vertical) &&
        style.overflowX !== "hidden" &&
        style.overflowX !== "auto" &&
        style.overflowX !== "scroll" &&
        style.overflowY !== "hidden" &&
        style.overflowY !== "auto" &&
        style.overflowY !== "scroll"
      ) {
        const text = (node.textContent || "").trim().replace(/\s+/g, " ").slice(0, 80);
        found.push(`${node.tagName}.${node.className || "-"}: ${text}`);
      }
    }
    return found.slice(0, 10);
  });
  if (issues.length) {
    console.log(`LAYOUT ${label}: ${JSON.stringify(issues)}`);
  }
  return issues;
}

async function contextFor(browser: import("@playwright/test").Browser, locale: Locale) {
  const context: BrowserContext = await browser.newContext({
    viewport: { width: 1280, height: 900 },
  });
  await context.addInitScript((value) => {
    localStorage.setItem("vouch_locale", value);
  }, locale);
  return context;
}

test("smoke en/hi/mr: home, create, commitment, voting", async ({ browser }) => {
  const report: Record<string, unknown> = {};

  for (const locale of ["en", "hi", "mr"] as Locale[]) {
    const context = await contextFor(browser, locale);
    const page = await context.newPage();
    await mockApi(page);
    const copy = TRANSLATIONS[locale];
    const localeReport: Record<string, unknown> = {};

    await page.goto("/");
    await expect(page.getByText(copy.recent).first()).toBeVisible();
    await page.screenshot({ path: path.join(SHOTS, `${locale}-home.png`), fullPage: true });
    localeReport.home = await checkLayout(page, `${locale}-home`);

    await page.goto("/create");
    await expect(page.getByText(copy.create).first()).toBeVisible();
    await page.screenshot({ path: path.join(SHOTS, `${locale}-create.png`), fullPage: true });
    localeReport.create = await checkLayout(page, `${locale}-create`);

    await page.goto("/commitment/demo-1");
    await expect(page.getByText(COMMITMENT.title).first()).toBeVisible();
    await page.screenshot({
      path: path.join(SHOTS, `${locale}-commitment.png`),
      fullPage: true,
    });
    localeReport.commitment = await checkLayout(page, `${locale}-commitment`);

    await page.goto("/ui-smoke");
    await expect(page.getByText(copy.cast).first()).toBeVisible();
    await expect(page.getByText(copy.met).first()).toBeVisible();
    await page.screenshot({ path: path.join(SHOTS, `${locale}-voting.png`), fullPage: true });
    localeReport.voting = await checkLayout(page, `${locale}-voting`);

    report[locale] = localeReport;
    await context.close();
  }

  fs.writeFileSync(
    path.join(SHOTS, "layout-report.json"),
    JSON.stringify(report, null, 2)
  );
  console.log("SMOKE_REPORT " + JSON.stringify(report));
});
