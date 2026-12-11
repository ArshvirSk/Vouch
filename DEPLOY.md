# Deploy Vouch

The live database is the existing hosted Postgres (Supabase). The API and web
app run as two Render services, and Render provides Redis. `render.yaml` holds
the service definitions.

## What you need

- A Render account and this GitHub repository connected to it.
- The Supabase connection strings. Use the pooler host and port 6543 for the
  API, with `?ssl=require` on the async URL.
- The Privy app id, Gemini key, and the final public web URL.
- A domain, or the default `onrender.com` names.

## Steps

1. Push `render.yaml` to `main`. In Render, choose **New > Blueprint** and pick
   this repository. Render creates `vouch-redis`, `vouch-api` and `vouch-web`.
2. Open `vouch-api` and set the values marked `sync:false`:
   - `VOUCH_DATABASE_URL` — `postgresql+asyncpg://...:6543/postgres?ssl=require`
   - `VOUCH_DATABASE_URL_SYNC` — `postgresql://...:6543/postgres?ssl=require`
   - `VOUCH_CORS_ORIGINS` — the final web URL, no trailing slash
   - `VOUCH_PRIVY_APP_ID`, `VOUCH_GEMINI_API_KEY`, `VOUCH_MODERATOR_HANDLES`
   - `VOUCH_PUBLIC_APP_URL` — the final web URL
3. Open `vouch-web` and set `NEXT_PUBLIC_API_URL` to the `vouch-api` URL and
   `NEXT_PUBLIC_PRIVY_APP_ID`. These are baked in at build time; redeploy after
   changing them.
4. Deploy `vouch-api` first. Its start command applies all Alembic migrations.
   Check `https://<api>/health` and `https://<api>/ready`.
5. Deploy `vouch-web`, then open it and sign in.
6. In Privy, add the web URL to the allowed origins and redirect URLs.
7. Add custom domains in Render. Keep `VOUCH_CORS_ORIGINS` and
   `VOUCH_PUBLIC_APP_URL` in step with the domain you actually use.

## After the first deploy

- Set `VOUCH_SENTRY_DSN` if you use Sentry, and install `sentry-sdk` in the API
  image.
- Run the live check from your machine with the API URL set:
  `VOUCH_API_URL=https://<api> python scripts/e2e_civic.py` (seed users only in
  a non-production database; this script seeds rows directly).
- Confirm that the API reports `VOUCH_TRUSTED_PROXY_COUNT=1`, so rate limits
  follow the real client and not the Render proxy.
- `VOUCH_PHONE_ENCRYPTION_KEY` is generated once. Do not rotate it without a
  migration that re-encrypts saved numbers.

## Why not one container

The Next.js image bakes `NEXT_PUBLIC_API_URL` at build time, while the API URL
is only known after its service exists. Separate services avoid a build-time
secret and let each side scale and deploy on its own.
