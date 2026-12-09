# Translation Review

**Status:** machine-translated first drafts. Native-speaker review is required before release.

## Locales

| Locale | Code | Status |
|---|---|---|
| English | `en` | Source copy; reviewed by the product owner as the source language. |
| Hindi | `hi` | Machine draft. Needs native review. |
| Marathi | `mr` | Machine draft. Needs native review. |

The UI lets a signed-in user choose EN / हिंदी / मराठी in the shell. The choice is stored in `localStorage` and sent to `PATCH /users/me` as `locale`.

## Scope translated

- App shell: navigation, search, actions, sign-in, profile menu, promo text.
- Home feed: filters, loading and error states, section titles.
- Civic and vendor tabs: page titles and subtitles.
- Create flow: step headings, help text, review, validation warning, navigation buttons.
- Commitment page: jury pool, vote results, evidence, voting window, invite banner.
- Jury voting buttons: met, broken, abstain.
- Bridging banner: agreed across groups, disputed groups, cold-start fallback.

User-generated content is not translated. This includes commitment titles, descriptions, evidence, vote reasons, handles, and moderation notes.

## Review checklist

- [ ] Hindi: check formal/informal address, gender-neutral phrasing, and civic terms.
- [ ] Marathi: check formal/informal address, gender-neutral phrasing, and civic terms.
- [ ] Confirm that "ward" is rendered in a way local users understand (प्रभाग / वार्ड).
- [ ] Confirm that "jury" and "juror" are clear in both languages.
- [ ] Confirm that "bridging" is explained, not transliterated without context.
- [ ] Check button text does not overflow on narrow screens.
- [ ] Check that dates, numbers, and currency still use the expected locale format.
- [ ] Review error messages returned by the API, which are still English.

## Known limits

- API error messages are English only.
- Email and WhatsApp templates are English only.
- The legacy `/login` page was removed; sign-in uses the Privy flow.
- Machine translation is a first draft. Do not treat it as approved copy.
