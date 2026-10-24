# Security design

Touchline uses Google's server-side OpenID Connect authorization-code flow through Authlib and Google's discovery document. The callback accepts only a verified email identity with a stable Google subject identifier. Access and ID tokens are used during the callback and are not stored.

Application sessions are independent 384-bit random tokens. Only SHA-256 hashes are stored in `auth_sessions`; cookies are HTTP-only, secure in production, SameSite Lax and expire after 30 days. Mutations require a separate SameSite Strict CSRF token, compared in constant time. Logout revokes the server-side session.

Production requires `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `PUBLIC_BASE_URL` and a generated `SECRET_KEY`. Startup fails when any are missing. Proxy headers are trusted for one Vercel proxy hop only. `TRUSTED_HOSTS` restricts accepted public hostnames.

The response policy includes a same-origin content security policy, clickjacking protection, MIME sniffing protection, no-referrer policy, disabled camera/microphone/geolocation/payment permissions, cross-origin opener isolation and HSTS in production. JSON bodies are limited to 32 KiB. Login and callback requests are rate-limited. Audit records contain action names, user IDs and salted IP hashes; secrets and OAuth tokens are excluded.

The optional container runs as an unprivileged user. The public health check verifies the database without exposing credentials. Vercel Functions have ephemeral filesystems, so production records use managed PostgreSQL rather than local SQLite.

## Secret handling

Set secrets only in the hosting provider's encrypted environment settings. Do not put them in `.env`, source control, deployment YAML values, screenshots or chat. `.env` and database files are ignored by Git. Rotate any credential that was pasted into a conversation or committed previously.

## Review commands

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/bandit -q -r football
.venv/bin/pip-audit -r requirements.txt
```
