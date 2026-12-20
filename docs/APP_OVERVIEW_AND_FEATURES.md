# Application Overview & Features — TEAM MUSCLE FITNESS

**TEAM MUSCLE FITNESS** is a multi-tenant enterprise gym membership management platform built with **FastAPI**, **Next.js 15 (App Router)**, and **PostgreSQL**. It combines a public club marketing site, a self-service member portal with cryptographic QR entry passes, a gym operations admin desk, and a MFA-protected platform super-admin console.

---

## 1. Purpose & Who It Is For

The platform solves end-to-end operations for single or multi-branch gyms:
- **Prospective Members / Visitors**: Explore gym facilities, live membership plans, daily class schedules, coaches, and calculate 1RM/protein targets before requesting an account or demo trial.
- **Gym Members (`USER`)**: Access a persisted HMAC-signed QR entry pass, track attendance streaks, log workouts & PRs, book capacity-limited group classes, view payment history, and read club announcements/reminders.
- **Gym Managers / Front Desk (`ADMIN`)**: Operate a single gym workspace (strictly isolated to their `gym_id`)—onboard members, scan/verify QR passes at check-in, manage plans, record & confirm payments, schedule classes, send announcements/expiry reminders, and view revenue & attendance reports.
- **Platform Operator (`SUPER_ADMIN`)**: Manage multiple gyms on one deployment, review pending account requests, provision/suspend gym admins and members, issue refunds, audit security events, and inspect/revoke active sessions across all tenants.

---

## 2. System Architecture & Tech Stack

- **Frontend (`frontend/`)**: Next.js 15.3 (`App Router`, React 19, TypeScript) with strict security headers (`CSP`, `X-Frame-Options: DENY`, `Permissions-Policy: camera=(self)`).
- **BFF API Proxy (`frontend/src/app/api/[...path]/route.ts`)**: Proxies browser `/api/*` requests server-side to FastAPI (`BACKEND_URL`), forwarding `Cookie`, `X-CSRF-Token`, client IP headers, and `Set-Cookie` responses so tokens never touch `localStorage` or `sessionStorage`.
- **Backend (`backend/`)**: FastAPI + SQLAlchemy 2.0 + `psycopg` v3 + Alembic migrations.
- **Database**: PostgreSQL exclusively (local PostgreSQL or Supabase). SQLite is explicitly rejected by [`backend/config.py`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/backend/config.py).
- **Deployment (`vercel.json`)**: Unified Vercel deployment routing `/` to Next.js and `/api/*` to FastAPI.

> **Legacy Document Note**: [`INTEGRATION_HANDOFF.md`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/INTEGRATION_HANDOFF.md) describes an earlier SQLite single-gym prototype (`gym_studio/`). The current active codebase uses PostgreSQL, Alembic, RS256 JWTs, and `/user`, `/admin`, `/super-admin` portals (legacy routes like `/member`, `/desk`, `/dev-console` automatically redirect to the current portals).

---

## 3. Multi-Tenant Role Hierarchy & Security Design

```text
SUPER_ADMIN (platform-wide, gym_id = NULL, mandatory TOTP MFA + 15-min step-up re-auth)
   └── Gym (tenant boundary: slug, contact_email, website, status)
         ├── ADMIN (strictly scoped server-side to admin.gym_id)
         └── USER  (member scoped to user.gym_id & own user_id)
```

### Key Security Controls
1. **Password Hashing**: **Argon2id** (`argon2-cffi`) with timing-attack-resistant dummy verification when an email does not exist, plus strength enforcement (12–128 chars, uppercase + lowercase + digit).
2. **Asymmetric JWT + Rotating Refresh Sessions**:
   - Short-lived `RS256` (or `ES256`) access JWT in `HttpOnly` cookie (`tmf_access`).
   - Opaque refresh token stored as a SHA-256 hash in PostgreSQL `sessions` (`tmf_refresh` cookie).
   - Refresh token rotation revokes the old token on use and revokes the entire `token_family_id` if a reused token is detected (`REFRESH_TOKEN_REUSE` security event).
   - Role-based access/refresh/idle/absolute timeouts configured in `.env`.
3. **CSRF Protection**: Double-submit pattern using `tmf_csrf` cookie + `X-CSRF-Token` header verified via constant-time `hmac.compare_digest` on mutating requests.
4. **Super Admin Mandatory TOTP MFA & Step-Up Re-Auth**:
   - `SUPER_ADMIN` accounts cannot receive a session without TOTP setup (`/api/auth/mfa/setup`, `/api/auth/mfa/enable`) and verification (`/api/auth/mfa/verify`).
   - TOTP secrets are encrypted at rest with **Fernet** (`MFA_ENCRYPTION_KEY`).
   - Sensitive Super Admin actions (gym creation/edits, refunds, session termination, settings updates) enforce recent step-up re-authentication (`/api/auth/reauth`, valid for 15 minutes).
5. **Cross-Tenant Isolation**: Every `ADMIN` endpoint uses `assert_same_gym(...)` and queries filtered by `admin_user.gym_id`, logging `CROSS_TENANT_ACCESS_ATTEMPT` security events on violations.
6. **Rate Limiting & Audit Trail**: Sliding-window in-memory rate limiting on login, password reset, and account requests, backed by `audit_logs` and `security_events` tables.

---

## 4. Complete Feature Breakdown

### A. Public Website & Lead Capture
- **Home (`/`)**: Hero showcase, live club statistics (`/api/public/overview`), facility highlights, interactive QR pass preview, 1RM & daily protein **Strength Calculator**, live plans & classes preview, and club location/hours.
- **Public Catalog Pages**: `/plans` (live published plans via `GET /api/plans`), `/classes` (live class schedule & open spots via `GET /api/classes`), `/coaches`, `/features` (filterable capabilities list), `/about`, `/guide`, `/privacy`, `/terms`.
- **Account Requests (`/request-account`, `/signup`, `/demo`)**: Prospective members (`USER`) or gym owners (`ADMIN`) submit requests (`POST /api/account-requests` or `/api/enquiries/{kind}`), entering a `PENDING` queue for Super Admin review.

### B. Authentication & Password Lifecycle
- **Unified Sign-In (`/login`)**: Email + password login with automatic role routing (`/user`, `/admin`, `/super-admin`), plus inline QR-based TOTP enrollment/verification for Super Admins.
- **Password Setup & Reset (`/set-password`, `/reset-password`, `/forgot-password`)**: Single-use, SHA-256-hashed `one_time_tokens` emailed on account approval, admin invitation, or forgot-password request.

### C. Member Portal (`/user`)
- **Persisted HMAC-SHA256 QR Entry Pass**: Versioned v2 JSON pass (`qid`, `gid`, `code`, `plan`, `status`, `exp`, `sig`) persisted in `member_qr_passes`. Members can view/download or regenerate their pass (`POST /api/user/qr/regenerate`), which invalidates older versions.
- **Membership & Payments**: Live membership status (`ACTIVE`, `EXPIRED`, `OVERDUE`, `PAUSED`), locked `purchased_price`, expiry countdown, and personal payment/refund ledger.
- **Attendance & Streaks**: Total visits, 7-day/weekly attendance charts, current week streak, and recent check-in timestamps.
- **Workout & PR Logbook**: Log exercises, duration (5–300 min), and session feeling (`Strong`, `Steady`, `Tough`, `PR Day`), or delete entries.
- **Class Bookings**: Browse active gym classes with live remaining capacity for a chosen date, book slots (with duplicate & capacity enforcement), or cancel bookings.
- **Announcements & In-App Messages**: Read gym announcements targeted by audience (`all`, `active`, `expiring`) and mark personal reminder messages as read.
- **Profile & Security**: Update name, phone, weekly session target (1–7), training focus, fitness goal, emergency contact, change password, view active device sessions, and sign out from all devices.

### D. Gym Admin Portal (`/admin`)
Strictly scoped to the authenticated admin's gym (`gym_id`):
- **Dashboard & Analytics**: Total/active members, active rate, expiring-soon count, today's check-ins, net revenue, pending payments, 7-day attendance chart, and peak-hour distribution.
- **Member Management**: Paginated search/status filtering, walk-in/admin member creation (`POST /api/admin/members` with optional initial payment and invitation email), profile/membership editing, status toggles (`ACTIVE`/`SUSPENDED`/`DEACTIVATED`), and QR pass regeneration.
- **QR Scanner & Front-Desk Check-In**:
  - Camera scanning (`jsQR` via browser webcam), QR image file upload, or manual QR payload/member-code entry (`POST /api/admin/qr/scan` and `/api/admin/check-in`).
  - Verifies HMAC-SHA256 signature, checks cross-tenant `gym_id`, rejects superseded QR versions, checks active membership status, and prevents duplicate check-ins on the same day.
- **Membership Plans Catalog**: Create, update, reorder, and publish/unpublish gym plans (`GET/POST/PUT /api/admin/plans`) with benefits list, billing period, and duration days.
- **Payments Ledger**: Record `confirmed` or `pending` payments (`UPI`, `Cash`, `Card`, `Bank transfer`) with `idempotency_key` & receipt `reference` uniqueness, duplicate-payment cooldowns, automatic membership expiry extension on renewals, and pending payment confirmation.
- **Classes, Announcements & Reminders**: Create/toggle gym classes, publish targeted announcements, send in-app expiry reminders (`POST /api/admin/reminders/send`), export/view reports (`GET /api/admin/reports`), and update gym `contact_email` & `website`.

### E. Super Admin Console (`/super-admin`)
Platform-wide governance protected by mandatory TOTP MFA and 15-minute step-up re-authentication:
- **Multi-Gym Management**: Create new gyms (`POST /api/super-admin/gyms`, auto-seeding default plans & classes) and update gym details/status (`PATCH /api/super-admin/gyms/{gym_id}`). No code or env changes are needed to add new gyms.
- **Account Request Review Queue**: Approve (`POST /api/super-admin/account-requests/{id}/approve`)—automatically creating the user, generating a single-use password-setup token, and emailing the link—or reject requests.
- **Global Users & Admins**: Filter users across gyms, invite new `ADMIN` or `USER` accounts, update roles/status (suspending/deactivating revokes active sessions and emails notice), and trigger password resets.
- **Cross-Gym Payments & Refunds**: View platform-wide payments and issue partial or full refunds (`POST /api/super-admin/payments/{id}/refund`) with bounds checking.
- **Audit Logs, Security Events & Session Control**: Inspect `audit_logs`, `security_events`, and active `sessions`, and revoke any user session remotely (`DELETE /api/super-admin/sessions/{session_id}`).

### F. Email Architecture (`backend/email_service.py`)
- Supports **Resend**, **SMTP**, **Gmail SMTP**, **AWS SES**, **SendGrid**, **Postmark**, and **Disabled** mode.
- **Dynamic Per-Gym `Reply-To`**: Emails sent for a specific gym dynamically set `Reply-To` to that gym's `contact_email` in PostgreSQL, falling back to `EMAIL_REPLY_TO` only if unset.

---

## 5. Database Schema (18 PostgreSQL Tables)

Defined in [`backend/models.py`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/backend/models.py) and managed via Alembic (`backend/alembic/versions/`):

| Table | Purpose |
| --- | --- |
| `gyms` | Multi-tenant gym workspaces (`slug`, `name`, `city`, `contact_email`, `website`, `status`). |
| `users` | `USER`, `ADMIN`, and `SUPER_ADMIN` accounts (`member_code`, Argon2id `password_hash`, encrypted MFA secret, goals). |
| `membership_plans` | Per-gym membership tiers (`slug`, `price`, `duration_days`, `benefits_json`, `available`). |
| `memberships` | Active/expired/paused member subscriptions with locked `purchased_price`, `start_date`, `expires_at`, `payment_due_at`. |
| `member_qr_passes` | Persisted versioned HMAC-signed QR payloads per user. |
| `payments` | Payment transactions, idempotency/reference partial unique indexes, and refund tracking. |
| `visits` | Daily member check-ins (unique constraint on `user_id` + `visit_day`). |
| `workout_logs` | Member exercise logs (`title`, `exercises`, `duration_min`, `feeling`). |
| `gym_classes` | Per-gym class schedule (`title`, `coach`, `day_of_week`, `start_time`, `capacity`). |
| `class_bookings` | Member bookings per class & `session_date` (unique per user/class/date). |
| `announcements` | Gym-wide or audience-targeted announcements. |
| `member_messages` | In-app messages and expiry reminders with `read_at` tracking. |
| `account_requests` | Public signups, demo trials, and admin gym requests pending review. |
| `sessions` | Server-side refresh token hashes, `jti`, `token_family_id`, device/IP metadata, and revocation state. |
| `one_time_tokens` | SHA-256-hashed single-use tokens for `PASSWORD_SETUP`, `PASSWORD_RESET`, `EMAIL_VERIFY`, `INVITATION`. |
| `audit_logs` | Immutable trail of business & admin actions. |
| `security_events` | High-signal security alerts (failed logins, MFA failures, refresh reuse, cross-tenant attempts). |
| `portal_settings` | Key-value JSON settings (including fallback `qr_signing_secret` if `GYM_QR_SECRET` is omitted). |

*(18 SQLAlchemy model tables total, including `sessions`, `one_time_tokens`, `audit_logs`, `security_events`, and `portal_settings`.)*

---

## 6. Key Routes & API Endpoints Summary

### Frontend Pages (`frontend/src/app/`)
- **Public**: `/`, `/plans`, `/classes`, `/coaches`, `/features`, `/about`, `/guide`, `/request-account`, `/signup`, `/demo`, `/privacy`, `/terms`
- **Auth**: `/login`, `/forgot-password`, `/reset-password`, `/set-password`
- **Portals**: `/user`, `/admin`, `/super-admin`
- **Legacy Redirects**: `/member` → `/user`, `/desk` & `/staff/login` → `/admin`, `/dev-console` → `/super-admin`, `/member/reset` → `/reset-password`, `/member-access` & `/staff/membership` & `/staff/requests` → `/admin`

### Backend API Routers (`backend/routers/`)
- **Public (`/api/*`)**: `GET /api/health`, `/api/config`, `/api/public/gyms`, `/api/plans`, `/api/classes`, `/api/public/overview`; `POST /api/enquiries/{kind}`, `/api/account-requests`
- **Auth (`/api/auth/*`)**: `GET /api/auth/csrf`, `/api/auth/me`, `/api/auth/sessions`; `POST /api/auth/login`, `/api/auth/mfa/setup`, `/api/auth/mfa/enable`, `/api/auth/mfa/verify`, `/api/auth/reauth`, `/api/auth/refresh`, `/api/auth/logout`, `/api/auth/logout-all`, `/api/auth/forgot-password`, `/api/auth/set-password`, `/api/auth/reset-password`, `/api/auth/change-password`, `/api/auth/verify-email`; `DELETE /api/auth/sessions/{session_id}`
- **User (`/api/user/*`)**: `GET /api/user/me`; `PUT /api/user/profile`, `/api/user/goal`; `POST /api/user/qr/regenerate`, `/api/user/workouts`, `/api/user/bookings`, `/api/user/messages/{msg_id}/read`; `DELETE /api/user/workouts/{id}`, `/api/user/bookings/{id}`
- **Admin (`/api/admin/*`)**: `/dashboard`, `/members`, `/members/{id}`, `/members/{id}/profile`, `/members/{id}/status`, `/members/{id}/qr/regenerate`, `/check-in`, `/qr/scan`, `/plans`, `/plans/{id}`, `/payments`, `/payments/{id}/confirm`, `/classes`, `/classes/{id}`, `/announcements`, `/announcements/{id}`, `/reminders/send`, `/reports`, `/gym-settings`
- **Super Admin (`/api/super-admin/*`)**: `/dashboard`, `/gyms`, `/gyms/{id}`, `/account-requests`, `/account-requests/{id}/approve`, `/account-requests/{id}/reject`, `/users`, `/users/{id}/status`, `/users/{id}/role`, `/users/{id}/reset-password`, `/memberships`, `/payments`, `/payments/{id}/refund`, `/audit-logs`, `/security-events`, `/sessions`, `/sessions/{id}`, `/settings`
