# Security notes

What protects the CRM's data today, and what doesn't yet. This is a portfolio project, so
the "not yet" list is honest rather than exhaustive.

## In place

**Identity and sessions**
- Passwords are hashed with Argon2 (pwdlib) and must be at least 12 characters long.
- Access tokens are short-lived (15 minutes) JWTs, sent as a bearer header and held in memory only.
- Refresh tokens are random, stored hashed, rotated on every use and revoked on logout. They
  travel only in an `httpOnly`, `Secure`, `SameSite=Strict` cookie scoped to `/api/v1/auth`.
  Because of that and the bearer header, there is no CSRF surface to defend.
- Every request re-reads the user, so deactivation and role changes apply at once.
- Password reset links are single use, expire after 30 minutes, are stored hashed, and are
  wiped from the email outbox once sent. Asking for one never reveals whether an account
  exists. A reset or password change ends every session at once and emails the account owner.

**Brute force**
- Login is limited per email address (10 per 15 minutes) and per client IP (50 per 15
  minutes). Sign-up and invitation acceptance are limited per IP. Password reset requests are limited
  per email (3 per hour) and per IP, and change password per user. Counters live in Redis,
  so they are shared by every API worker. A blocked request gets `429` with `Retry-After`.
- The limiter **fails open**: if Redis is down, sign-in keeps working and a warning is logged.
  That's a deliberate trade, availability over lockout.
- The client IP is trustworthy: Caddy overwrites `X-Forwarded-For`, nginx only accepts it from
  Docker's private networks, and the API port is not published.

**Authorization and tenancy**
- Every query filters by organization, and by owner scope for reps and managers. Scoping is
  enforced in the query layer rather than only in route decorators. Tests cover cross-tenant
  and cross-team access.
- Out-of-scope records return `404`, not `403`, so their existence isn't leaked.
- Reports use the same scoping. A rep's reports cover only their own records.

**Transport and browser**
- HTTPS everywhere via Caddy, with HSTS for one year.
- The SPA is served with a strict CSP: scripts only from its own origin, no inline script,
  `frame-ancestors 'none'`. It also sets `nosniff`, `X-Frame-Options`, `Referrer-Policy` and
  `Permissions-Policy`.
- API responses send `Cache-Control: no-store` and a deny-all CSP.
- Interactive API docs (`/docs`) are off in production.
- Upload size is capped at nginx (3 MB) and in the API (2 MB for CSV imports).

**AI**
- CRM fields reach the model only inside tagged blocks that the prompt marks as untrusted
  data, so a note saying "ignore your instructions" is treated as text.
- Drafts are never sent automatically. A person edits and sends them.
- Drafts are rate-limited per user. The audit log records the provider and model, but not the
  email content.

**Operations**
- No secrets in the repository. The settings check refuses to run production with example values.
- Containers run as non-root (the API as `app`, nginx as the unprivileged image's user).
- Audit log for sign-ins, record changes, imports, rescoring and AI drafts.
- Dependabot opens weekly update PRs for Python, npm, Docker base images and GitHub Actions.

## Not yet (known gaps)

- **No MFA and no email verification.** Sign-up trusts the address it's given.
- **No account lockout notifications.** The rate limit slows guessing, but nobody is told
  that it's happening.
- **No secret rotation tooling.** Rotating `JWT_SECRET` signs everyone out, which is acceptable
  but manual.
- **No encryption at rest** beyond what the server's disk provides. A managed database would add it.
- **No automated security scanning** (SAST, container image scanning) in CI. Dependabot only
  covers known-vulnerable versions.
- **Logs contain client IPs and user ids**, which is personal data under GDPR. Set a retention
  period before real customers use it.
