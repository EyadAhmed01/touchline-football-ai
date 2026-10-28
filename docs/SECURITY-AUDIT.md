# Security audit — 2026-10-28

## Result

The application passed its automated regression, dependency and static-security checks after hardening. This is a point-in-time source review, not a guarantee against every future vulnerability.

## Controls verified

- Google OpenID Connect with state, nonce, PKCE, audience/issuer/expiry checks and verified email identity; no local passwords are collected or stored.
- HMAC-SHA-256 server-session digests, CSRF protection, revocation, session rotation and active-session limits.
- Per-user ownership filters on shortlists and tactical scenarios.
- Shared database-backed limits for login, callback, scouting, AI, shortlist and tactics routes.
- Strict JSON content type, field allowlists, string limits, control-character rejection, numeric bounds and known role values.
- Escaped provider content and DOM text insertion for account names and error messages.
- Same-origin CSP, no wildcard CORS, clickjacking/MIME/referrer/permissions protections, COOP/CORP and production HSTS.
- Debug mode disabled, generic API errors, unknown API and admin routes closed.
- Only `public/` is web-readable; secrets, Git metadata, databases, tests and docs are excluded from deployment.
- Supabase/PostgreSQL TLS plus connection, statement and idle-transaction timeouts; parameterized SQLAlchemy queries.
- Exact production dependency versions. Every direct package is used by the application or container runtime.

## Verification

- 43 unit/integration tests: passed.
- Bandit 1.8.6: no findings.
- pip-audit 2.9.0: no known vulnerabilities in `requirements.txt`.
- Python bytecode compilation: passed.
- JavaScript syntax checks for `public/app.js` and `public/labs.js`: passed.
- Secret patterns checked in the working tree and Git history: no credential matches.
- Sensitive tracked-file check: only the placeholder `.env.example` is tracked.
- Live production checks: health/database 200, unauthenticated private APIs 401, closed sensitive/admin paths 404, security headers present and no CORS allow-origin header.
