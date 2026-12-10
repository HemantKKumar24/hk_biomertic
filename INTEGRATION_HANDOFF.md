# Team Muscle Fitness — Membership Portal Integration Handoff

This document covers the standalone **TEAM MUSCLE FITNESS** membership portal (`gym_studio/`), planned for hosting at `portal.teammusclefitness.com` alongside the untouched public marketing site (`www.teammusclefitness.com`).

---

## 1. Architecture & Startup

- **Backend**: FastAPI + SQLite (`gym_studio/backend/main.py`, `gym_studio/backend/db.py`)
- **Frontend**: Next.js 15 App Router (`gym_studio/frontend/src/app/**`), proxying `/api/*` via `gym_studio/frontend/src/app/api/[...path]/route.ts` to `BACKEND_URL` (default `http://127.0.0.1:8000`) while forwarding cookies (`hk_member`, `hk_staff`, `hk_dev`).
- **Database**: `gym_studio/gym.sqlite3` (overridable via `GYM_DB_PATH`). Schema upgrades in `init_db` run idempotently on startup via `_migrate_tables` without overwriting existing records (including `members`, `staff_accounts`, `visits`, `payments`).

### Running Locally

```powershell
# Terminal 1 — Backend (inside gym_studio\backend)
.\myenv\Scripts\python.exe -m uvicorn main:app --reload --port 8000

# Terminal 2 — Frontend (inside gym_studio\frontend)
npm.cmd run dev
```

---

## 2. Implemented & Verified Features

Verified against a temporary copy of `gym.sqlite3` via `gym_studio/backend/tests/test_portal.py` (`unittest`), TypeScript (`tsc --noEmit`), and Next.js production build (`next build`):

1. **Plan Catalog as Single Source of Truth (`/api/plans`, `/api/staff/plans`)**:
   - SQLite `plans` table seeded idempotently with `basic` (₹1,999 / 30d), `silver` (₹2,999 / 30d), `gold` (₹4,999 / 30d), and `platinum` (₹7,999 / 30d).
   - No unconfirmed discounts or access-hour rules are hard-coded.
   - Public endpoints return published (`available = 1`) plans only; staff can create, edit price/period/benefits, or unpublish plans in `/desk` (`Plans` tab).
   - Historical purchase prices (`purchased_price` on `membership_settings`, `plan_price_snapshot` on `payments`) remain preserved when catalog plan prices change.
2. **Walk-In Enrollment, Profile Updates & Member Search (`/desk`, `/staff/membership`)**:
   - Staff can register walk-in members (`POST /api/staff/members/walk-in`) with plan assignment, optional start/expiry overrides, optional front-desk payment, and immediate one-time portal access key issuance.
   - Full profile editing (`PUT /api/staff/members/{code}/profile`) updates contact info, dates, plan, and status while keeping `purchased_price` locked unless `update_price_from_plan` is explicitly checked.
3. **Front-Desk Payments, Duplicate Prevention & Owner Revenue Reports**:
   - Supports `confirmed` and `pending` payments (`POST /api/staff/payments`, `POST /api/staff/payments/{payment_id}/confirm`) with `method`, `status`, `reference`, `kind` (`membership`, `renewal`, `other`), and `idempotency_key`.
   - Enforces server-side idempotency (`idempotency_key` unique partial index), unique receipt `reference`, 60-second identical-payment cooldown, and duplicate same-window renewal prevention.
   - **Scoped Roles**: Front-desk staff (`/admin` -> `/desk`) cannot access owner revenue totals, refunds, or role management. Owner/Superadmin (`/dev-console`, `hk_dev` cookie; returns `404` if not superadmin) accesses date-filtered revenue reports (`GET /api/dev/revenue`) with explicit metric definitions (`confirmed_gross`, `refunded_total`, `net_collected`, `pending_amount`), method/plan breakdowns, and partial/full refund processing (`POST /api/dev/payments/{payment_id}/refund`) with double-refund protection.
4. **Member Portal & Data Isolation (`/member`)**:
   - Authenticated via `hk_member` cookie. Members see only their own plan, status, `start_date`, `expires`, locked `purchased_price`, payment history (with `status`, `reference`, `refunded_amount`), workouts, class bookings, announcements, and in-app messages (`GET /api/member/me`).
   - Supports deep-link return flow via `?tab=<section>` and `?next=<relative-path>`.
5. **Attendance, In-App Messaging & Capacity-Enforced Class Bookings**:
   - Check-in recording (`POST /api/staff/check-in`) with same-day duplicate prevention.
   - Club announcements (`POST /api/staff/announcements`, `PATCH /api/staff/announcements/{id}`) and expiry reminders (`POST /api/staff/reminders/send`) delivered via `in_app` (`supported_message_channels: ["in_app"]`), with same-day duplicate reminder prevention per member.
   - Class bookings (`POST /api/member/bookings`) enforce server-side duplicate-booking checks and class capacity limits.

---

## 3. Exact Portal Routes & Public APIs

### Web Routes (Portal)

| Route | Purpose | Auth |
| --- | --- | --- |
| `/` | Portal landing overview & live catalog preview | Public |
| `/plans` | Live published membership plans & public tier matrix | Public |
| `/classes` | Live public class schedule & spot counts | Public |
| `/signup` | Join / enquiry request capture (for staff follow-up) | Public |
| `/member` | Member sign-in & self-service dashboard (supports `?tab=overview\|classes\|workouts\|history\|messages\|profile` and `?next=/member?tab=...`) | Member (`hk_member`) |
| `/member/reset` | One-time member portal key / password reset link (`?token=...`) | Public token |
| `/admin` (or `/staff/login`) | Front-desk staff sign-in | Public |
| `/desk` | Front-desk workspace (Check-in, Walk-in, Members, Payments, Plans, Classes, Announcements) | Staff (`hk_staff`) |
| `/staff/membership?code=CODE` | Detailed member profile & plan editor | Staff (`hk_staff`) |
| `/member-access?code=CODE` | Issue/rotate one-time portal key & reset links | Staff (`hk_staff`) |
| `/staff/requests` | Lead CRM & public signup/demo requests | Staff (`hk_staff`) |
| `/dev-console` | Hidden Owner/Superadmin console (Revenue reports, Refunds, Staff accounts) | Owner (`hk_dev`, returns `404` otherwise) |

### Read-Only Public APIs for `www.teammusclefitness.com`

#### 1. `GET /api/plans`

Returns only published plans (`available = 1`) and public fields:

```json
{
  "plans": [
    {
      "slug": "basic",
      "name": "Basic",
      "description": "Full strength and cardio floor access during staffed club hours.",
      "price": 1999.0,
      "billing_period": "monthly",
      "duration_days": 30,
      "benefits": ["Strength floor access", "Cardio zone access", "Locker room access"],
      "popular": false,
      "available": true
    }
  ]
}
```

#### 2. `GET /api/classes?session_date=YYYY-MM-DD`

Returns active public classes (`active = 1`) and spot availability (no member PII):

```json
{
  "session_date": "2026-12-10",
  "classes": [
    {
      "id": 1,
      "title": "Barbell Strength Fundamentals",
      "coach": "Coach Rahemathkhan",
      "day_of_week": "Mon / Wed / Fri",
      "start_time": "07:00",
      "duration_min": 60,
      "capacity": 16,
      "level": "All levels",
      "booked_count": 0
    }
  ]
}
```

#### 3. `GET /api/config` & `GET /api/public/overview`

Returns club metadata, live `plans`, live `classes`, `supported_message_channels: ["in_app"]`, and `external_checkout_configured: false`.

#### 4. `POST /api/enquiries/{kind}` (`kind`: `"signup"` or `"demo"`)

Public lead capture (`name`, `email`, `phone`, `goal`, `plan`, `notes`, `preferred_time`) stored in `enquiries` for staff review in `/staff/requests`.

---

## 4. Website Integration Flows (When Connecting `www.teammusclefitness.com`)

1. **Member Login & Return-To Flow**:
   - Direct members to `https://portal.teammusclefitness.com/member` (or deep-link with `?tab=classes` / `?tab=history` or `?next=%2Fmember%3Ftab%3Dclasses`).
   - Unauthenticated users sign in with `Member Code` + `Access Key` on `/member`. After `POST /api/member/login` succeeds, the frontend switches to the requested `tab` or navigates to safe same-origin `next` paths.
2. **Future "Join Now" / Online Renewal & Payment Webhook Requirements**:
   - Currently, **no online payment gateway is configured** (`external_checkout_configured: false`). New enrollments and renewals are activated at the front desk (`POST /api/staff/members/walk-in` or `POST /api/staff/payments`).
   - On `www.teammusclefitness.com`, the "Join Now" CTA can initially link to `https://portal.teammusclefitness.com/signup?plan=<slug>` (capturing the lead for desk follow-up) or directly to front-desk walk-in registration.
   - When integrating an online gateway later (e.g., Razorpay/Stripe):
     1. Create an order on the server tagged with `member_code` (or pre-registration lead), `plan_slug`, `kind`, and an `idempotency_key`.
     2. Verify webhook/payment signature server-side (never activate membership solely from client redirect).
     3. Insert/confirm into `payments` inside a transaction keyed on gateway `payment_id` -> `reference` / `idempotency_key` before extending `membership_settings.expires` and `purchased_price`.
3. **Class Booking Integration**:
   - Public site displays live `GET /api/classes` and links `"Book Slot"` buttons to `https://portal.teammusclefitness.com/member?tab=classes`.
   - Signed-in members book on `/member` via `POST /api/member/bookings` (server enforces duplicate-booking and capacity limits).

---

## 5. Configuration Environment Variables

### Backend (`gym_studio/backend`)
- `GYM_DB_PATH`: Absolute path to SQLite DB (defaults to `gym_studio/gym.sqlite3`).
- `GYM_NAME`: Display name (default `TEAM MUSCLE FITNESS`).
- `GYM_WHATSAPP`: Club WhatsApp digits without `+` (default `917702553859`).
- `GYM_OWNER_PASSWORD`: Initial owner/superadmin password if seeding a fresh DB.
- `CORS_ORIGINS`: Comma-separated allowed origins (include `https://portal.teammusclefitness.com` and `https://www.teammusclefitness.com` for public API fetches).
- `COOKIE_DOMAIN`: Cookie domain (e.g. `portal.teammusclefitness.com` or unset for host-only).
- `GYM_SECURE_COOKIES`: Set to `true` in HTTPS production so session cookies set `Secure`.

### Frontend (`gym_studio/frontend`)
- `BACKEND_URL`: Internal URL to FastAPI server for `/api/[...path]` proxy (default `http://127.0.0.1:8000`).
- `NEXT_PUBLIC_PORTAL_URL`: Public portal URL (default `https://portal.teammusclefitness.com`).
- `NEXT_PUBLIC_MAIN_SITE_URL`: Public website URL (default `https://www.teammusclefitness.com`).
- `NEXT_PUBLIC_GYM_NAME`: Club branding header/footer text.
- `NEXT_PUBLIC_GYM_WHATSAPP`: WhatsApp contact digits.

---

## 6. Known Limitations & Pending External Dependencies

- **Messaging Delivery Channels**: Only `in_app` messaging (`announcements` and `member_messages`) is active. No external SMS, Email (SMTP), or automated WhatsApp Business API provider is configured; WhatsApp buttons open manual `wa.me` drafts for front-desk staff.
- **Online Checkout / Gateway**: No live payment gateway SDK/webhooks are integrated yet; online self-serve card/UPI checkout still depends on connecting a payment provider server-side.
- **SQLite Concurrency**: SQLite (`WAL` / `BEGIN IMMEDIATE`) suits single-node deployments well; if scaling across multiple backend instances later, migrate to PostgreSQL.

---

## 7. Checklist for Connecting `www.teammusclefitness.com` Later

- [ ] Provision DNS `portal.teammusclefitness.com` with TLS (HTTPS) pointing to the Next.js portal, keeping `BACKEND_URL` private between Next.js and FastAPI.
- [ ] Set production backend env vars: `GYM_SECURE_COOKIES=true`, explicit `CORS_ORIGINS=https://portal.teammusclefitness.com,https://www.teammusclefitness.com`, and a strong `GYM_OWNER_PASSWORD` (rotate default credentials after first login in `/dev-console`).
- [ ] Replace static pricing tables on `www.teammusclefitness.com` with server/build-time or client-side fetches to `GET https://portal.teammusclefitness.com/api/plans`.
- [ ] Replace static timetable data on `www.teammusclefitness.com` with `GET https://portal.teammusclefitness.com/api/classes`.
- [ ] Link `"Member Login"` on `www.teammusclefitness.com` to `https://portal.teammusclefitness.com/member`, `"Book Class"` to `.../member?tab=classes`, and `"Join Now"` to `.../signup` (until payment gateway webhooks are integrated).
- [ ] Add gateway webhook verification handler if enabling self-serve online payments and set `external_checkout_configured: true`.
- [ ] Configure backup schedule for `gym.sqlite3` and opt-in SMTP/WhatsApp Cloud API credentials if external notifications are needed.
