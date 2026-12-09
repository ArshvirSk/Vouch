# UI Smoke Report

Date: 2026-12-09  
Command: `cd frontend && npm run test:ui`  
Result: **1 Playwright test passed** (36 page/locale/viewport checks).

## What ran

The Playwright test opened each page at **1280 x 900**, **390 x 844**, and
**360 x 740**, in English, Hindi, and Marathi:

| Page | Route | Check |
|---|---|---|
| Home feed | `/` | Feed heading, hero, right rail, mobile nav |
| Create flow | `/create` | First step heading and locale copy |
| Commitment detail | `/commitment/<demo-id>` | Title, civic tabs, charts, bridging label |
| Voting controls | `/ui-smoke` | Vote labels (`met`, `broken`, `abstain`) |

On every mobile page the test fails on:

- horizontal page scroll (document wider than the viewport);
- clipped or overflowing text inside hidden/clip containers;
- tappable buttons, links, selects, or mobile-nav items under 44 px tall;
- interactive elements that overlap the fixed bottom nav or safe-area inset
  when the page is scrolled to the end.

The bottom-nav check runs at maximum scroll, where content must clear the nav
and `env(safe-area-inset-bottom)` padding.

## Fixes made

- Home layout stacks the feed above the right rail under 960 px; the rail no
  longer keeps its fixed 380 px width.
- Hero copy and filter pills wrap at 360 px. The decorative glow is clipped
  inside the hero image layer, so it no longer widens the document.
- Feed cards stack their thumbnail and body on mobile. Long titles and quoted
  conditions wrap instead of truncating.
- Quick-create subtitles wrap instead of using one-line ellipsis.
- Civic detail stacks the verdict charts and constrains the tab row to the
  viewport. Tabs keep horizontal scrolling.
- The non-interactive map preview in the right rail is hidden on mobile; the
  Nearby page keeps the full map.
- Mobile hit targets are at least 44 px tall.

## Recorded API shapes

`frontend/e2e/fixtures/api-responses.json` holds the response used for every
mocked endpoint. The smoke test serves those fixtures instead of inline bodies.
`backend/tests/test_ui_fixture_contract.py` validates the typed fixtures against
the real Pydantic response models (`CommitmentListResponse`,
`CommitmentResponse`, `EvidenceResponse`, `JuryPoolResponse`, `VoteResponse`,
`NotificationResponse`) and checks the required keys of the untyped
bridging/history/area payloads. A schema change fails that test until the
fixtures are re-recorded.

## Screenshots

Screenshots are in `frontend/e2e/screenshots/`, named
`{desktop,390,360}-{en,hi,mr}-{home,create,commitment,voting}.png`.
`layout-report.json` records an empty issue list for every combination.

## Limits

- The browser used the recorded API fixtures because Postgres and Docker were
  not available on this machine. The pages, layout, fonts, and locale switching
  are real; the data is synthetic.
- `/ui-smoke` is a development-only harness. Production builds return 404.
- The check covers signed-out pages only.
