# Vercel deployment

Touchline uses Vercel's Python runtime with the Flask entry point in `app.py`. Static assets live in `public/` and are served by Vercel's CDN. API and authentication routes are rewritten to the Flask function by `vercel.json`.

## Database

Install the Neon PostgreSQL integration from the Vercel Marketplace and connect it to this project. The integration injects a pooled connection string. Touchline accepts `DATABASE_URL`, `POSTGRES_URL` or `NEON_DATABASE_URL`; `DATABASE_URL` is preferred. Select a Neon region close to the Vercel function region and use the pooled URL for serverless connection management.

## Google login

Create a Google Cloud **Web application** OAuth client. Add the production callback after Vercel assigns the project domain:

```text
https://YOUR-PROJECT.vercel.app/auth/callback
```

Add these encrypted Vercel environment variables for Production, Preview and Development as appropriate:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Neon pooled PostgreSQL connection string |
| `GOOGLE_CLIENT_ID` | Google OAuth web client ID |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret |
| `SECRET_KEY` | At least 32 cryptographically random bytes |
| `PUBLIC_BASE_URL` | `https://YOUR-PROJECT.vercel.app` |
| `TRUSTED_HOSTS` | `YOUR-PROJECT.vercel.app` |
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

Official references: [Flask on Vercel](https://vercel.com/docs/frameworks/backend/flask), [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python), [Vercel Marketplace storage](https://vercel.com/docs/marketplace-storage), [Vercel environment variables](https://vercel.com/docs/environment-variables), and [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect).
