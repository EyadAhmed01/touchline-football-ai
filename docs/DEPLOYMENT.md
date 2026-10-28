# Vercel deployment

Touchline uses Vercel's Python runtime with the native Flask entry point `football.webapp:app`, declared in `pyproject.toml`. Static assets live in `public/`; Vercel's Flask router handles the site, API and authentication routes without legacy function rewrites.

## Database

Create a Supabase project on the free plan, then copy its **transaction pooler** PostgreSQL URI into Vercel as the encrypted `DATABASE_URL`. The pooler is appropriate for short-lived serverless functions; direct database hosts can be IPv6-only. Touchline requires TLS, disables prepared statements for PgBouncer compatibility and applies short connection and statement timeouts. Apply the schema as a deployment step; production cold starts deliberately do not execute DDL. Keep the database password only in Supabase and Vercel secret storage.

## Google login

Create a Google Cloud **Web application** OAuth client. Add the production callback after Vercel assigns the project domain:

```text
https://touchline-football-ai-ten.vercel.app/auth/callback
```

Add these encrypted Vercel environment variables for Production, Preview and Development as appropriate:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Supabase transaction-pooler PostgreSQL URI |
| `GOOGLE_CLIENT_ID` | Google OAuth web client ID |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret |
| `SECRET_KEY` | At least 32 cryptographically random bytes |
| `PUBLIC_BASE_URL` | `https://touchline-football-ai-ten.vercel.app` |
| `TRUSTED_HOSTS` | `touchline-football-ai-ten.vercel.app` |
| `APP_ENV` | `production` |
| `AUTH_REQUIRED` | `1` |

Do not place secret values in source files or CLI arguments. Use the Vercel dashboard or pipe values to `vercel env add` over standard input.

## Deploy and verify

```bash
vercel link
vercel deploy --prod
vercel curl /api/health --deployment https://YOUR-PROJECT.vercel.app
vercel logs --environment production --level error --since 5m
```

The health response must report `database: ok` and `auth_configured: true`. Then verify the Google callback, sign out, CSRF rejection, Recruitment AI endpoints, shortlist persistence and tactical scenario persistence.

Official references: [Flask on Vercel](https://vercel.com/docs/frameworks/backend/flask), [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python), [Vercel environment variables](https://vercel.com/docs/environment-variables), [Supabase database connections](https://supabase.com/docs/guides/database/connecting-to-postgres), and [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect).
