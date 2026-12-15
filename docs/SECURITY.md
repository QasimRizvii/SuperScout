# SuperScout — Authentication, Authorization & Security Architecture (Phase 2)

## 1. Authentication & Session Design

SuperScout uses a hybrid **short-lived Bearer JWT + HttpOnly Rotating Refresh Session** architecture designed for the split **Vercel (Next.js)** frontend and **Render (FastAPI + PostgreSQL)** backend topology:

- **Password Hashing (`argon2-cffi`):** Passwords are hashed using **Argon2id** (`time_cost=3`, `memory_cost=65536` KiB, `parallelism=4`, random 16-byte salt). Password strength enforces `10–128` characters with uppercase, lowercase, numeric, and special characters. Constant-work dummy verification prevents timing-based email enumeration on login.
- **Short-Lived Access Token (`PyJWT`, HS256):** Issued for `15` minutes (`ACCESS_TOKEN_EXPIRE_MINUTES=15`) with `sub`, `role`, `tv` (`token_version`), `sid` (`session_uid`), `jti`, `iss`, `aud`, `iat`, and `exp`. Stored **only in React memory** (never in `localStorage` or `sessionStorage`).
- **Rotating Refresh Session (`user_sessions`):** A 256-bit cryptographically random opaque refresh token is stored hashed (`SHA-256`) in PostgreSQL and delivered in an `HttpOnly` cookie (`superscout_refresh`, `Path=/api/v1/auth`).
  - `COOKIE_SECURE` defaults to `True` in `ENVIRONMENT=production` (`False` on local HTTP dev).
  - `COOKIE_SAMESITE` defaults to `none` when `COOKIE_SECURE=True` (supporting Vercel ↔ Render cross-origin with `credentials: "include"`) or `lax` on local same-site dev.
- **CSRF Protection:** Cookie-authenticated endpoints (`POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`) enforce a **double-submit CSRF check** requiring header `X-CSRF-Token` to match both the readable `superscout_csrf` cookie and the session's stored `csrf_token_hash`. State-changing API routes use `Authorization: Bearer <jwt>`, which browsers never attach automatically.
- **Session Revocation & Reuse Detection:**
  - Every `get_current_user` validation checks active `user.is_active`, `user.token_version`, and active `UserSession.revoked_at IS NULL` so logout, role updates, deactivation, and password changes revoke tokens immediately.
  - Reusing a rotated/revoked refresh token invalidates the entire active session family for that user and logs `auth.refresh.reuse_detected`.
- **Account Lockout:** `5` consecutive failed login attempts lock authentication for `15` minutes without disclosing account existence.
- **Not Yet Configured (Honest Limitations):** Outbound SMTP / transactional email verification and self-service password reset links are not implemented because no mail provider is configured. New public registrations receive `is_verified=False` and the least-privileged `read_only` role.

---

## 2. Role-Based Access Control (RBAC) Matrix

Permissions are centrally defined in `backend/app/services/auth/permissions.py` and enforced server-side via FastAPI dependencies (`get_current_user`, `require_permission`, `require_roles`).

| Endpoint Group | Public | `read_only` | `analyst` | `scout` | `admin` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `GET /api/v1/health` | Allow | Allow | Allow | Allow | Allow |
| `POST /api/v1/auth/register`, `/login`, `/refresh`, `/logout` | Allow | Allow | Allow | Allow | Allow |
| `GET /api/v1/auth/me`, `POST /api/v1/auth/change-password` | 401 | Allow | Allow | Allow | Allow |
| `GET /api/v1/players*`, `/teams*`, `/venues*`, `/matches*`, `/competitions`, `/seasons`, `/franchises*`, `/squad-memberships` | 401 | Allow | Allow | Allow | Allow |
| `GET /api/v1/auctions*`, `/squads*`, `/match-intelligence/matchups` | 401 | Allow | Allow | Allow | Allow |
| `GET /api/v1/executive/*` | 401 | 403 | Allow | Allow | Allow |
| `POST` simulation/scenario endpoints (`auctions`, `squads`, `executive`, `match-intelligence`, `scouting/rank|recommendations`) | 401 | 403 | Allow | Allow | Allow |
| `GET /api/v1/scouting/*` (discover, profile, report, role-fit, watchlist, notes) | 401 | 403 | Allow | Allow | Allow |
| `POST/PATCH/DELETE /api/v1/scouting/watchlist*`, `POST /scouting/notes` | 401 | 403 | 403 | Allow (owned watchlists) | Allow |
| `GET /api/v1/data-centre/*`, `GET /api/v1/data-quality/*` | 401 | 403 | Allow | 403 | Allow |
| `POST /api/v1/data-centre/imports/cricsheet`, `POST /api/v1/data-quality/provenance` | 401 | 403 | 403 | 403 | **Allow** |
| `/api/v1/admin/users*`, `/api/v1/admin/audit-logs` | 401 | 403 | 403 | 403 | **Allow** |

Safeguards on Administrator operations:
- Users cannot change their own role or deactivate themselves (`400`).
- Demoting or deactivating the last active Administrator is blocked (`409`).
- Public `/auth/register` strictly rejects any caller-supplied `role` field (`422`) and always assigns `read_only`.

---

## 3. Rate Limiting, Security Headers & Audit Logging

- **PostgreSQL-Backed Shared Rate Limiter (`rate_limit_buckets`):** Atomic per-bucket counters shared across multi-worker / multi-instance Render deployments (`login`: `5/min`, `register`: `5/min`, `change-password`: `5/min`, `refresh`: `20/min`, `cricsheet import`: `2/min`, simulation `POST`s: `30–60/min`). Returns `HTTP 429` with `Retry-After`. Client IP resolution uses `TRUSTED_PROXY_COUNT` from the right side of `X-Forwarded-For` to prevent spoofing.
- **HTTP Security Headers (`backend/app/main.py` & `frontend/next.config.ts`):** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Strict-Transport-Security` (when `ENVIRONMENT=production`), `Cache-Control: no-store` on `/api/v1/auth/*` & `/api/v1/admin/*`, strict CORS methods/headers (wildcards prohibited in production), and API docs (`/docs`, `/redoc`, `/openapi.json`) automatically disabled in production unless `ENABLE_API_DOCS=true`.
- **Sanitized Audit Logs (`audit_logs`):** Records auth, RBAC denials, admin user changes, watchlist/note writes, provenance logs, and Cricsheet imports while recursively redacting `password`, `secret`, `token`, `cookie`, `hash`, `csrf`, and `authorization` fields.

---

## 4. Environment Variables

| Variable | Purpose | Production Requirement |
| :--- | :--- | :--- |
| `DATABASE_URL` | PostgreSQL connection string | Required (Neon / managed Postgres) |
| `ENVIRONMENT` | `development` \| `test` \| `production` | Set to `production` on Render |
| `SECRET_KEY` | JWT signing key (CSPRNG `>= 32` chars) | **Required** (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins | Exact Vercel frontend URL (no `*`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime (default `15`) | Keep short (`5–15`) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh session lifetime (default `7`) | `7` |
| `TRUSTED_PROXY_COUNT` | Reverse proxy hops in front of FastAPI | `1` on Render |
| `RATE_LIMIT_ENABLED` | Enable DB rate-limiter (`true`) | `true` |
| `ENABLE_API_DOCS` | Expose Swagger/ReDoc (`false` in prod) | `false` |
| `ALLOW_PUBLIC_REGISTRATION` | Allow public `/auth/register` (`false` = Admin-only provisioning) | `false` |
| `ADMIN_BOOTSTRAP_SECRET` | Optional one-time secret for `/login` initial Admin creation when `0` admins exist | Unset once Admin exists |
| `NEXT_PUBLIC_API_URL` | FastAPI base URL for Next.js client | Render backend `https://...` URL |

---

## 5. Administrator Bootstrap & Verification Commands

### Initial Administrator Bootstrap (No Hardcoded Passwords)
1. **Option A — Server CLI (Recommended):** Run from `superscout/backend` after `alembic upgrade head`:
```bash
python -m app.services.auth.cli create-admin --email admin@yourfranchise.com --name "Platform Admin"
```
2. **Option B — One-Time Setup on `/login` (`Admins == 0` only):** Set `ADMIN_BOOTSTRAP_SECRET` (`>= 8` chars) in `.env`, open `/login` → **Create First Admin**, enter the setup key and Admin credentials, then remove `ADMIN_BOOTSTRAP_SECRET`. Automatically locks permanently once the first Admin exists.
3. **Ongoing Account Provisioning:** Signed-in Administrators create Scout, Analyst, Read-only, or co-Administrator accounts directly inside **Admin & Audit** (`/admin/users` → `POST /api/v1/admin/users`).

### Local Development & Production Checklist
1. Apply database migrations: `alembic upgrade head`
2. Bootstrap the first Administrator account using the CLI above.
3. Verify `SECRET_KEY`, `ENVIRONMENT=production`, `ALLOWED_ORIGINS`, `ENABLE_API_DOCS=false`, and HTTPS on both Vercel and Render.
4. Run full security & regression tests:
   - Backend: `pytest` (includes `tests/test_phase2_auth_rbac.py` with PostgreSQL integration when `DATABASE_URL` is reachable)
   - Frontend: `npx tsc --noEmit && npm run lint && npm run build`

