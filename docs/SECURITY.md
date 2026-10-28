# Security design

Touchline uses Google's server-side OpenID Connect authorization-code flow with state, nonce and PKCE protection. The callback validates the token with Google's TLS endpoint and accepts only the configured audience, a Google issuer, a live expiry, the original nonce, a verified email identity and a stable Google subject identifier. Access and ID tokens are used only during the callback and are not stored.

Application sessions are independent 384-bit random tokens. Only secret-keyed HMAC-SHA-256 digests are stored in `auth_sessions`; the production cookie uses the `__Host-` prefix, is HTTP-only, Secure, SameSite Lax and expires after 30 days. Mutations require a separate SameSite Strict CSRF token, compared in constant time. Login rotates the session, limits each account to ten active sessions, and logout revokes the server-side session.

Touchline never receives or stores a password. Google authenticates the user, and Touchline accepts only a verified email plus Google's stable subject identifier. Therefore there is no password column or local password-reset surface to attack.

Production requires `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `PUBLIC_BASE_URL` and a generated `SECRET_KEY`. Startup fails when any are missing. Proxy headers are trusted for one Vercel proxy hop only. `TRUSTED_HOSTS` restricts accepted public hostnames.

The response policy includes a same-origin content security policy, object and frame blocking, clickjacking protection, MIME sniffing protection, no-referrer policy, disabled camera/microphone/geolocation/payment permissions, cross-origin opener/resource isolation and HSTS in production. The app sends no cross-origin sharing header, so browsers cannot read APIs from another origin. JSON bodies are limited to 32 KiB and validated against endpoint allowlists, length limits, numeric bounds and known role values. Login, callback, scouting, AI, shortlist and tactics requests use shared database-backed rate limits. Audit records contain action names, user IDs and secret-keyed IP hashes; secrets and OAuth tokens are excluded.

The optional container runs as an unprivileged user and debug mode is disabled. The public health check verifies the database without exposing credentials. Only `public/` is served; `.env`, Git metadata, databases, docs and tests are excluded from Vercel. Production uses Supabase PostgreSQL over required TLS with connection, statement and transaction-idle timeouts. SQLAlchemy binds query parameters rather than interpolating SQL.

## Secret handling

Set secrets only in the hosting provider's encrypted environment settings. Do not put them in `.env`, source control, deployment YAML values, screenshots or chat. `.env` and database files are ignored by Git. Rotate any credential that was pasted into a conversation or committed previously.

## Review commands

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/bandit -q -r football
.venv/bin/pip-audit -r requirements.txt
git ls-files | rg '(^|/)(\.env($|\.)|\.vercel/|.*\.(sqlite3?|pem|p12|pfx|key)$|credentials|secrets?)'
```
