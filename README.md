# TEAM MUSCLE FITNESS — Enterprise Gym Membership Management Platform

Multi-tenant gym membership management platform powered by **FastAPI** (`backend/`), **Next.js 15 App Router** (`frontend/`), and **PostgreSQL** (`SQLAlchemy` + `psycopg` + `Alembic`).

## Documentation

- **[Setup, Database, Keys & Run Guide](docs/SETUP_AND_RUN_GUIDE.md)** — From-scratch setup: PostgreSQL & Supabase DB setup, generating `.pem` RSA/EC keys, `MFA_ENCRYPTION_KEY`, and `GYM_QR_SECRET`, full `.env` variable reference, PowerShell run/test commands, and Vercel deployment.
- **[Application Overview & Features](docs/APP_OVERVIEW_AND_FEATURES.md)** — Complete explanation of the app, multi-tenant RBAC & security architecture, features across Public / Member / Gym Admin / Super Admin portals, 18-table PostgreSQL schema, and route/API summary.

> **Note**: `INTEGRATION_HANDOFF.md` documents an earlier SQLite single-gym prototype (`gym_studio/`) and is kept for historical reference only.

## Architecture Overview

- **Multi-tenant model (`SUPER_ADMIN` → `Gym` → `ADMIN` → `USER`)**:
  - `USER` (`/user`): Member portal with persisted HMAC-SHA256 QR entry passes, membership status/payments, class bookings, workout logs, password updates, and session management.
  - `ADMIN` (`/admin`): Gym manager portal scoped strictly server-side to the authenticated admin's `gym_id` (members, QR check-in scanner, plans, payments, reports, and own gym settings including `contact_email` and `website`).
  - `SUPER_ADMIN` (`/super-admin`): Private platform operator portal protected server-side by role checks, mandatory TOTP MFA, and step-up MFA re-authentication. Manages gyms, admins, users, account approvals, sessions, security events, and audit logs.
- **Authentication & Sessions**:
  - Asymmetric `RS256` short-lived access JWT + SHA-256 hashed rotating refresh tokens stored in `HttpOnly`, `SameSite`, `Secure` (production) cookies with `X-CSRF-Token` verification and server-side `sessions` revocation.
  - Passwords hashed with **Argon2id**. No tokens stored in `localStorage` or `sessionStorage`.
- **Database**: PostgreSQL is the sole primary database (SQLite is explicitly rejected).

---

## Email & Multi-Gym Identity Architecture

- **Sending domain & identity**: Uses Resend with verified domain `teammusclefitness.com` (`EMAIL_FROM=notifications@teammusclefitness.com`, `EMAIL_FROM_NAME=TMF Gym Management`). No real inbox is required at `notifications@teammusclefitness.com`.
- **Dynamic per-gym `Reply-To`**: Each `Gym` row in PostgreSQL stores `contact_email` and `website`. Tenant emails (invitations, account approvals, password setup, password resets for gym users/admins, account status changes) dynamically set `Reply-To` from `gym.contact_email` (`EMAIL_REPLY_TO` serves only as fallback).
- **Platform vs Gym separation**:
  - **Team Muscle Fitness** (`slug: team-muscle-fitness`): `contact_email = interviewacc2400@gmail.com`, `website = https://www.teammusclefitness.com/`.
  - **Platform Super Admin** (`INITIAL_SUPER_ADMIN_EMAIL`): `hkoffice2402@gmail.com` (used for Super Admin account bootstrap and platform governance notifications).

---

## Local Setup (Windows PowerShell)

### 1. Prerequisites
- **PostgreSQL 18** running locally on `localhost:5432` with database `gym_management`
- **Python 3.12+** and **Node.js 20+**

### 2. Environment Configuration
1. Copy `.env.example` to `.env` at repository root (`hk_biomertic/.env`, never commit `.env` or `*.pem`):
   - Set `DATABASE_URL=postgresql://postgres:<YOUR_POSTGRES_PASSWORD>@localhost:5432/gym_management`
   - Generate RS256 PEM keys (keep `*.pem` untracked) and paste `\n`-escaped PEM strings into `JWT_PRIVATE_KEY` and `JWT_PUBLIC_KEY`
   - Set a 32-byte URL-safe Fernet key for `MFA_ENCRYPTION_KEY`, random secret for `GYM_QR_SECRET`, and `RESEND_API_KEY`
   - Set `EMAIL_PROVIDER=resend`, `EMAIL_FROM=notifications@teammusclefitness.com`, `EMAIL_FROM_NAME=TMF Gym Management`, and fallback `EMAIL_REPLY_TO=interviewacc2400@gmail.com`

### 3. Backend Dependencies, Migrations & Bootstrap

From `hk_biomertic\backend`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Apply PostgreSQL migrations
.\.venv\Scripts\alembic.exe upgrade head

# Seed Team Muscle Fitness & initialize Super Admin interactively (prompts for password)
.\.venv\Scripts\python.exe app.py --bootstrap --set-super-admin-password

# Start FastAPI
.\.venv\Scripts\uvicorn.exe main:app --reload
```

### 4. Frontend Startup

From `hk_biomertic\frontend`:

```powershell
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:3000`.

---

## Multi-Gym Support & Adding Another Gym

Adding a second gym requires **no code changes or environment variable updates**:
1. Sign in as **Super Admin** (`/login` → TOTP MFA) and open `/super-admin` → **Gyms**.
2. Create the new gym with its own **Name**, **City**, **Contact / Reply-To Email**, and **Website**.
3. Under **Admins & Users**, create an `ADMIN` assigned to the new gym (sends an invitation email whose `Reply-To` automatically uses the new gym's `contact_email`).
4. All subsequent member emails, approvals, and resets for that gym automatically route replies to its own `contact_email`, while all admin APIs remain strictly isolated to that gym.

---

## Testing

From `hk_biomertic\backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_enterprise_security -v
.\.venv\Scripts\python.exe -m unittest tests.test_postgres_integration -v
```

From `hk_biomertic\frontend`:

```powershell
.\node_modules\.bin\tsc.cmd --noEmit -p tsconfig.json
npm.cmd run build
```

---

## Vercel & Supabase Production Deployment

[vercel.json](vercel.json) deploys both apps under a single Vercel project:
- `/` → Next.js (`frontend/`)
- `/api/*` → FastAPI (`backend/`, entrypoint `main:app`)
- Service binding injects `BACKEND_URL` automatically (do not define `BACKEND_URL` manually in Vercel).

### Required Production Environment Variables in Vercel
- **Secrets:** `DATABASE_URL` (Supabase Transaction Pooler `:6543` URI with `sslmode=require`), `JWT_PRIVATE_KEY`, `MFA_ENCRYPTION_KEY`, `GYM_QR_SECRET`, `RESEND_API_KEY`
- **Non-secrets:** `APP_ENV=production`, `APP_BASE_URL`, `CORS_ALLOWED_ORIGINS`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax`, `INITIAL_SUPER_ADMIN_EMAIL=hkoffice2402@gmail.com`, `JWT_ALGORITHM=RS256`, `JWT_ISSUER=gym-management-api`, `JWT_AUDIENCE=gym-management-portal`, `JWT_PUBLIC_KEY`, `EMAIL_PROVIDER=resend`, `EMAIL_FROM=notifications@teammusclefitness.com`, `EMAIL_FROM_NAME=TMF Gym Management`, `EMAIL_REPLY_TO=interviewacc2400@gmail.com`, `NEXT_PUBLIC_APP_URL`, `NEXT_PUBLIC_GYM_NAME`, `NEXT_PUBLIC_GYM_CONTACT_EMAIL`

Before first production login, run `alembic upgrade head` and `python app.py --bootstrap --set-super-admin-password` against the production PostgreSQL database.
