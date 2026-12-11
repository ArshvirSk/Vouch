import { test, expect, type Page } from "@playwright/test";

/**
 * Author controls on the commitment page: edit and delete are visible only
 * while the promise is open with no evidence, vote or on-chain anchor.
 */

const USER = {
  id: "22222222-2222-4222-8222-222222222222",
  handle: "demo_resident",
  token: "e2e-token",
};

const ID = "44444444-4444-4444-8444-444444444444";

const BASE = {
  id: ID,
  author_id: USER.id,
  accountable_id: null,
  title: "Fix the leaking tap in the community hall",
  description: "The tap has dripped for two weeks.",
  measurable_condition: "The tap does not drip for 24 hours.",
  deadline: "2027-02-01T00:00:00",
  status: "open",
  content_hash: "demo",
  created_at: "2026-12-01T00:00:00",
  resolved_at: null,
  onchain_tx_hash: null,
  is_public: false,
  jury_pool_size: null,
  category: "personal",
  juror_count: 1,
  evidence_count: 0,
  vote_count: 0,
};

async function openAsAuthor(
  page: Page,
  commitment: Record<string, unknown>,
  onDelete?: () => void
) {
  let current = { ...commitment };

  await page.route("http://localhost:8000/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;

    if (pathname === `/commitments/${ID}`) {
      if (request.method() === "PATCH") {
        current = { ...current, ...request.postDataJSON() };
        return route.fulfill({ status: 200, json: current });
      }
      if (request.method() === "DELETE") {
        onDelete?.();
        return route.fulfill({ status: 200, json: { deleted: true, id: ID } });
      }
      return route.fulfill({ status: 200, json: current });
    }
    if (pathname === `/commitments/${ID}/evidence`) {
      return route.fulfill({ status: 200, json: [] });
    }
    if (pathname === `/commitments/${ID}/jury/invite`) {
      return route.fulfill({ status: 404, json: { detail: "not a juror" } });
    }
    if (/\/saved\/.+/.test(pathname)) {
      return route.fulfill({ status: 200, json: { saved: false } });
    }
    if (pathname === "/users/demo_resident/commitments") {
      return route.fulfill({ status: 200, json: [] });
    }
    return route.fulfill({ status: 200, json: {} });
  });

  await page.addInitScript((user) => {
    localStorage.setItem("vouch_e2e_user", JSON.stringify(user));
  }, USER);

  await page.goto(`/commitment/${ID}`);
}

test("author can edit and delete an open promise with no evidence or votes", async ({ page }) => {
  test.setTimeout(90_000);
  let deleteCalled = false;

  await openAsAuthor(page, BASE, () => {
    deleteCalled = true;
  });

  await expect(page.getByRole("heading", { name: BASE.title })).toBeVisible();
  const edit = page.getByRole("button", { name: "Edit" });
  const del = page.getByRole("button", { name: "Delete" });
  await expect(edit).toBeVisible();
  await expect(del).toBeVisible();
  await expect(page.getByText("0% weighted complete")).toBeVisible();
  await expect(page.getByText("NaN% weighted complete")).toHaveCount(0);
  await page.screenshot({ path: "test-results/owner-controls-visible.png", fullPage: true });

  // Save updates the page.
  await edit.click();
  await page.getByLabel("Title").fill("Fix the leaking tap and the pipe");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(
    page.getByRole("heading", { name: "Fix the leaking tap and the pipe" })
  ).toBeVisible();
  await page.screenshot({ path: "test-results/owner-controls-saved.png", fullPage: true });

  // Delete asks for confirmation, then redirects to My commitments.
  page.once("dialog", async (dialog) => {
    expect(dialog.type()).toBe("confirm");
    await dialog.accept();
  });
  await del.click();
  await page.waitForURL("**/my-commitments");
  expect(deleteCalled).toBe(true);
});

test("controls hide after evidence arrives", async ({ page }) => {
  await openAsAuthor(page, { ...BASE, evidence_count: 1 });
  await expect(page.getByRole("heading", { name: BASE.title })).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Delete" })).toHaveCount(0);
});

test("controls hide after a vote arrives", async ({ page }) => {
  await openAsAuthor(page, { ...BASE, vote_count: 1 });
  await expect(page.getByRole("heading", { name: BASE.title })).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Delete" })).toHaveCount(0);
});

test("controls hide for a promise that is not open", async ({ page }) => {
  await openAsAuthor(page, { ...BASE, status: "met" });
  await expect(page.getByRole("heading", { name: BASE.title })).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Delete" })).toHaveCount(0);
});
