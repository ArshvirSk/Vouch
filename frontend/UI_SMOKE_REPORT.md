# UI Smoke Report

Date: 2026-12-09  
Command: `cd frontend && npm run test:ui`  
Result: **1 test passed** in all three locales.

## What ran

The Playwright test opened each page at 1280 x 900 in English, Hindi, and Marathi:

| Page | Route | Check |
|---|---|---|
| Home feed | `/` | Section heading and locale copy |
| Create flow | `/create` | First step heading and locale copy |
| Commitment detail | `/commitment/demo-1` | Title, civic tabs, honest cold-start bridging label |
| Voting controls | `/ui-smoke` | Vote labels (`met`, `broken`, `abstain`) |

The test checked each visible element for horizontal or vertical overflow where
the element did not allow scrolling. It recorded no overflow in any locale.

## Screenshots

Screenshots are in `frontend/e2e/screenshots/`:

- `en-home.png`, `hi-home.png`, `mr-home.png`
- `en-create.png`, `hi-create.png`, `mr-create.png`
- `en-commitment.png`, `hi-commitment.png`, `mr-commitment.png`
- `en-voting.png`, `hi-voting.png`, `mr-voting.png`
- `layout-report.json` — empty overflow list for every locale and page

Manual review of the screenshots found no clipped Devanagari text. The long
Hindi cold-start label fits on one line at 1280 px.

## Limits

- The browser used mocked API responses because Postgres and Docker were not
  available on this machine. The pages, layout, fonts, and locale switching are
  real; the data is synthetic.
- `/ui-smoke` is a development-only harness. Production builds return 404.
- The check does not cover languages below 1280 px or real signed-in sessions.
