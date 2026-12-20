# Setup, Environment & Run Guide — TEAM MUSCLE FITNESS

This guide gives you the exact step-by-step commands to set up **TEAM MUSCLE FITNESS** from scratch on Windows (PowerShell), configure PostgreSQL / Supabase (DB), generate cryptographic secrets, create `.env`, run both backend and frontend locally, run tests, and deploy to Vercel + Supabase.

> **Note on "DB" vs "FB"**: This project uses **PostgreSQL** (local PostgreSQL or **Supabase** in production) as its database—SQLite is explicitly disabled. There is no Firebase or Facebook OAuth integration; the only Facebook reference in the codebase is the club's social link (`facebookUrl`) in [`frontend/src/lib/club.ts`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/frontend/src/lib/club.ts).

---

## 1. Prerequisites

Install the following before starting:
1. **Python 3.12+** (with `pip` and `venv`)
2. **Node.js 20+** (includes `npm`)
3. **PostgreSQL 16/18** (for local DB) **or** a **Supabase** project (for cloud PostgreSQL)
4. *(Optional)* **Resend** account (or Gmail/SMTP/SendGrid/Postmark) for sending password-setup, invite, and reset emails.

All commands below assume you start in the project root:
```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic
```

---

## 2. Database Setup (PostgreSQL / Supabase)

### Option A — Local PostgreSQL Setup (Windows)

1. Ensure the PostgreSQL service is running (usually `postgresql-x64-18` or similar in `services.msc`, listening on `localhost:5432`).
2. Create the `gym_management` database using `psql`:
```powershell
psql -U postgres -h localhost -p 5432 -c "CREATE DATABASE gym_management;"
```
3. Verify the database exists:
```powershell
psql -U postgres -h localhost -p 5432 -l
```
Your local connection URI will be:
```text
postgresql://postgres:<YOUR_POSTGRES_PASSWORD>@localhost:5432/gym_management
```

### Option B — Supabase Setup (Cloud / Production DB)

1. Create a new project in [Supabase](https://supabase.com/).
2. Open **Project Settings → Database → Connection string**.
3. Copy the **Transaction pooler** URI (port `6543`) for serverless/Vercel runtime, or the direct URI (port `5432`) for running Alembic migrations:
```text
postgresql://postgres.<PROJECT_REF>:<YOUR_DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:6543/postgres?sslmode=require
```
> Note: [`backend/config.py`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/backend/config.py) automatically converts `postgres://` or `postgresql://` into `postgresql+psycopg://` for SQLAlchemy + `psycopg` v3. SQLite URLs are explicitly rejected.

---

## 3. Generate Required Cryptographic Keys

The backend requires three sets of cryptographic secrets:
1. **Asymmetric JWT Keypair (`jwt_private.pem`, `jwt_public.pem` → `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`)**: Signs (`RS256` or `ES256`) and verifies short-lived access JWTs.
2. **Fernet Encryption Key (`MFA_ENCRYPTION_KEY`)**: A 32-byte URL-safe base64 key used by [`backend/security.py`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/backend/security.py) (`cryptography.fernet.Fernet`) to encrypt/decrypt Super Admin TOTP MFA secrets stored in PostgreSQL.
3. **QR Pass HMAC Secret (`GYM_QR_SECRET`)**: Signs persisted member QR passes (`HMAC-SHA256`). *(Optional: if omitted, [`backend/qr_service.py`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/backend/qr_service.py) auto-generates and saves a secret in the `portal_settings` PostgreSQL table.)*

> **Security Rule**: Never commit `*.pem` or `.env` files to Git. Both are already excluded in [`.gitignore`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/.gitignore).

---

### Step 3.1 Create Backend Virtual Environment & Install Packages
```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

### Step 3.2 Create `.pem` Files (`jwt_private.pem` & `jwt_public.pem`)

Choose **Method A (OpenSSL)** if OpenSSL is installed, or **Method B (Python)** which works out of the box using your `.venv` without needing OpenSSL in `PATH`.

#### Method A — Using OpenSSL (RS256, 2048-bit PKCS#8)
Run from `C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic`:
```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic

# 1. Generate 2048-bit RSA private key (PKCS#8 PEM)
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out jwt_private.pem

# 2. Extract matching public key (SubjectPublicKeyInfo PEM)
openssl pkey -in jwt_private.pem -pubout -out jwt_public.pem
```

*(Optional — If you prefer **ES256** instead of `RS256`, set `JWT_ALGORITHM=ES256` in `.env` and run:)*
```powershell
openssl ecparam -name prime256v1 -genkey -noout -out jwt_private.pem
openssl ec -in jwt_private.pem -pubout -out jwt_public.pem
```

#### Method B — Using Python (`cryptography`, no OpenSSL binary required)
Run from `C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic`:
```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic

.\backend\.venv\Scripts\python.exe -c "
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
priv_bytes = priv.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
)
pub_bytes = priv.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo,
)
Path('jwt_private.pem').write_bytes(priv_bytes)
Path('jwt_public.pem').write_bytes(pub_bytes)
print('Created jwt_private.pem and jwt_public.pem')
"
```

#### Step 3.2b Convert `.pem` Files into Single-Line `.env` Strings
[`backend/config.py`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/backend/config.py) reads `JWT_PRIVATE_KEY` and `JWT_PUBLIC_KEY` from `.env` and converts literal `\n` escapes back into newlines (`_parse_pem`). Run this in PowerShell to print the exact lines to paste into `.env` (and Vercel env vars):

```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic

$priv = ((Get-Content .\jwt_private.pem -Raw).Trim() -replace "`r?`n", "\n")
$pub  = ((Get-Content .\jwt_public.pem -Raw).Trim() -replace "`r?`n", "\n")
Write-Output "JWT_PRIVATE_KEY=`"$priv`""
Write-Output "JWT_PUBLIC_KEY=`"$pub`""
```

---

### Step 3.3 Generate `MFA_ENCRYPTION_KEY` (Fernet Key)

`MFA_ENCRYPTION_KEY` must be a valid **32-byte URL-safe base64-encoded Fernet key** (44 characters ending in `=`). It encrypts Super Admin TOTP secrets before storing them in `users.mfa_secret_encrypted`.

Run from `C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic`:
```powershell
.\backend\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print('MFA_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

> **Note**: If you change `MFA_ENCRYPTION_KEY` later after a Super Admin has already enabled MFA, previously encrypted TOTP secrets in PostgreSQL will become unreadable (`InvalidToken` in `decrypt_mfa_secret`).

---

### Step 3.4 Generate `GYM_QR_SECRET` (HMAC Signing Secret)

`GYM_QR_SECRET` signs every member's persisted QR pass payload (`HMAC-SHA256`) so forged or tampered QR codes are rejected at the front-desk scanner.

Run from `C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic`:
```powershell
.\backend\.venv\Scripts\python.exe -c "import secrets; print('GYM_QR_SECRET=' + secrets.token_urlsafe(32))"
```

---

### Step 3.5 One-Shot Command (Create `.pem` Files + Print All Keys for `.env`)

If you want to generate `jwt_private.pem`, `jwt_public.pem`, `MFA_ENCRYPTION_KEY`, and `GYM_QR_SECRET` in a single step and print all four `.env` lines:

```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic

.\backend\.venv\Scripts\python.exe -c "
import secrets
from pathlib import Path
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
priv_bytes = priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
pub_bytes = priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)

Path('jwt_private.pem').write_bytes(priv_bytes)
Path('jwt_public.pem').write_bytes(pub_bytes)

print('JWT_PRIVATE_KEY=\"' + priv_bytes.decode().strip().replace('\n', '\\n') + '\"')
print('JWT_PUBLIC_KEY=\"' + pub_bytes.decode().strip().replace('\n', '\\n') + '\"')
print('MFA_ENCRYPTION_KEY=' + Fernet.generate_key().decode())
print('GYM_QR_SECRET=' + secrets.token_urlsafe(32))
"
```

---

## 4. Creating `.env` & All Environment Variables

Create `.env` at the repository root (`hk_biomertic\.env`) by copying [`.env.example`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/.env.example):

```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic
Copy-Item .env.example .env
```

### Ready-to-Use Local Development `.env` Template

```dotenv
# --- Application ---
APP_ENV=development
APP_BASE_URL=http://localhost:3000

# --- PostgreSQL (Required; SQLite is rejected) ---
DATABASE_URL=postgresql://postgres:<YOUR_POSTGRES_PASSWORD>@localhost:5432/gym_management

# --- Platform Super Admin Bootstrap ---
INITIAL_SUPER_ADMIN_EMAIL=hkoffice2402@gmail.com

# --- Asymmetric JWT & Encryption Secrets ---
JWT_ALGORITHM=RS256
JWT_ISSUER=gym-management-api
JWT_AUDIENCE=gym-management-portal
JWT_PRIVATE_KEY="<PASTE_GENERATED_PRIVATE_PEM_WITH_\n_ESCAPES>"
JWT_PUBLIC_KEY="<PASTE_GENERATED_PUBLIC_PEM_WITH_\n_ESCAPES>"
MFA_ENCRYPTION_KEY=<PASTE_GENERATED_FERNET_KEY>
GYM_QR_SECRET=<PASTE_GENERATED_QR_SECRET>

# --- Token & Session Lifetimes ---
ACCESS_TOKEN_EXPIRE_MINUTES_USER=15
ACCESS_TOKEN_EXPIRE_MINUTES_ADMIN=10
ACCESS_TOKEN_EXPIRE_MINUTES_SUPER_ADMIN=5

REFRESH_TOKEN_EXPIRE_DAYS_USER=7
REFRESH_TOKEN_EXPIRE_DAYS_ADMIN=7
REFRESH_TOKEN_EXPIRE_HOURS_SUPER_ADMIN=8

SESSION_IDLE_TIMEOUT_USER_MINUTES=30
SESSION_IDLE_TIMEOUT_ADMIN_MINUTES=30
SESSION_IDLE_TIMEOUT_SUPER_ADMIN_MINUTES=15

SESSION_ABSOLUTE_TIMEOUT_USER_HOURS=12
SESSION_ABSOLUTE_TIMEOUT_ADMIN_HOURS=12
SESSION_ABSOLUTE_TIMEOUT_SUPER_ADMIN_HOURS=8

# --- CORS & Cookies ---
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
COOKIE_SECURE=false
COOKIE_SAMESITE=lax
COOKIE_DOMAIN=

# --- Email Delivery ---
# Use 'disabled' for offline local testing, or 'resend' / 'gmail_smtp' / 'smtp'
EMAIL_PROVIDER=disabled
EMAIL_FROM=notifications@teammusclefitness.com
EMAIL_FROM_NAME=TMF Gym Management
EMAIL_REPLY_TO=interviewacc2400@gmail.com

# Optional HTTP Email Provider Keys
RESEND_API_KEY=<YOUR_RESEND_API_KEY>
SENDGRID_API_KEY=<YOUR_SENDGRID_API_KEY>
POSTMARK_SERVER_TOKEN=<YOUR_POSTMARK_SERVER_TOKEN>

# Optional SMTP Settings (when EMAIL_PROVIDER=smtp | gmail_smtp | ses)
SMTP_HOST=<YOUR_SMTP_HOST>
SMTP_PORT=587
SMTP_USERNAME=<YOUR_SMTP_USERNAME>
SMTP_PASSWORD=<YOUR_SMTP_PASSWORD>

# --- Club Branding (Backend defaults) ---
GYM_NAME=TEAM MUSCLE FITNESS
GYM_WHATSAPP=917702553859

# --- Frontend Variables (see note below about frontend/.env.local) ---
BACKEND_URL=http://127.0.0.1:8000
NEXT_PUBLIC_APP_URL=http://localhost:3000
NEXT_PUBLIC_GYM_NAME=TEAM MUSCLE FITNESS
NEXT_PUBLIC_GYM_CONTACT_EMAIL=interviewacc2400@gmail.com
NEXT_PUBLIC_GYM_WHATSAPP=917702553859
```

> **Important Local Dev Notes:**
> 1. **`COOKIE_SECURE`**: Set `COOKIE_SECURE=false` in local HTTP dev (`http://localhost:3000`), and `COOKIE_SECURE=true` in HTTPS production (`APP_ENV=production`).
> 2. **Next.js Frontend Env Loading**: `backend/config.py` reads `hk_biomertic/.env`, whereas Next.js reads `.env.local` from inside `hk_biomertic/frontend/`. In local dev, `BACKEND_URL` defaults to `http://127.0.0.1:8000` in [`frontend/src/app/api/[...path]/route.ts`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/frontend/src/app/api/%5B...path%5D/route.ts), and `NEXT_PUBLIC_*` variables have defaults in [`frontend/src/lib/club.ts`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/frontend/src/lib/club.ts). If you want custom frontend values locally, create `hk_biomertic/frontend/.env.local` with `BACKEND_URL` and `NEXT_PUBLIC_*`.

### Complete Variable Reference

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `APP_ENV` | Yes | `development` | `development` or `production`. Controls HSTS and default cookie `Secure` flag. |
| `APP_BASE_URL` | Yes | `http://localhost:3000` | Public base URL used in QR pass URLs and email action links (`/set-password`, `/reset-password`). |
| `DATABASE_URL` | Yes (Secret) | — | PostgreSQL URI (`postgresql://...`). SQLite is blocked. |
| `INITIAL_SUPER_ADMIN_EMAIL` | Yes | — | Email of the platform Super Admin created/updated by `app.py --bootstrap`. |
| `JWT_ALGORITHM` | Yes | `RS256` | Asymmetric signing algorithm (`RS256` or `ES256`). |
| `JWT_ISSUER` | Yes | `gym-management-api` | JWT `iss` claim validation value. |
| `JWT_AUDIENCE` | Yes | `gym-management-portal` | JWT `aud` claim validation value. |
| `JWT_PRIVATE_KEY` | Yes (Secret) | — | PEM private key with `\n` escapes. |
| `JWT_PUBLIC_KEY` | Yes | — | Matching PEM public key with `\n` escapes. |
| `MFA_ENCRYPTION_KEY` | Yes (Secret) | — | 32-byte URL-safe base64 Fernet key encrypting Super Admin TOTP secrets at rest. |
| `GYM_QR_SECRET` | Recommended (Secret) | Auto-generated in DB | HMAC-SHA256 signing secret for persisted member QR passes. |
| `ACCESS_TOKEN_EXPIRE_MINUTES_*` | Optional | `15` / `10` / `5` | Access JWT lifetime per role (`USER`, `ADMIN`, `SUPER_ADMIN`). |
| `REFRESH_TOKEN_EXPIRE_*` | Optional | `7d` / `7d` / `8h` | Refresh cookie lifetime per role. |
| `SESSION_IDLE_TIMEOUT_*_MINUTES` | Optional | `30` / `30` / `15` | Inactivity timeout per role before session revocation. |
| `SESSION_ABSOLUTE_TIMEOUT_*_HOURS` | Optional | `12` / `12` / `8` | Hard maximum session age per role. |
| `CORS_ALLOWED_ORIGINS` | Yes | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated origins (wildcard `*` is blocked because credentials are enabled). |
| `COOKIE_SECURE` | Yes | `true` in prod, `false` in dev | Set `false` for local HTTP, `true` for HTTPS production. |
| `COOKIE_SAMESITE` | Yes | `lax` | `lax`, `strict`, or `none`. |
| `COOKIE_DOMAIN` | Optional | Empty (host-only) | Cookie domain scope if needed across subdomains. |
| `EMAIL_PROVIDER` | Yes | `disabled` | `resend`, `gmail_smtp`, `smtp`, `ses`, `sendgrid`, `postmark`, or `disabled`. |
| `EMAIL_FROM` | If email enabled | — | Sender address (e.g., `notifications@teammusclefitness.com`). |
| `EMAIL_FROM_NAME` | Optional | `Gym Management` | Sender display name. |
| `EMAIL_REPLY_TO` | Optional | — | Fallback `Reply-To` if a `Gym` row has no `contact_email`. Also seeds initial gym `contact_email`. |
| `RESEND_API_KEY` | If `resend` | — | Resend HTTP API key. |
| `SENDGRID_API_KEY` | If `sendgrid` | — | SendGrid HTTP API key. |
| `POSTMARK_SERVER_TOKEN` | If `postmark` | — | Postmark server token. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | If `smtp`/`gmail_smtp`/`ses` | Port `587` | SMTP server credentials (`gmail_smtp` defaults host to `smtp.gmail.com`). |
| `GYM_NAME`, `GYM_WHATSAPP` | Optional | `TEAM MUSCLE FITNESS` / `""` | Default gym branding & WhatsApp digits returned by `/api/config` and seeded on bootstrap. |
| `BACKEND_URL` | Local dev only | `http://127.0.0.1:8000` | Next.js `/api/[...path]` proxy target. Auto-injected in Vercel by `vercel.json`. |
| `NEXT_PUBLIC_APP_URL` | Recommended | — | Public frontend URL exposed to the browser. |
| `NEXT_PUBLIC_GYM_NAME` | Optional | `TEAM MUSCLE FITNESS` | Club name rendered in UI header/footer. |
| `NEXT_PUBLIC_GYM_CONTACT_EMAIL` | Optional | `interviewacc2400@gmail.com` | Public contact email displayed in UI. |
| `NEXT_PUBLIC_GYM_WHATSAPP` | Optional | `917702553859` | Club WhatsApp number (digits only) for chat links. |
| `NEXT_PUBLIC_PORTAL_URL`, `NEXT_PUBLIC_MAIN_SITE_URL` | Optional | `https://portal.teammusclefitness.com` / `https://www.teammusclefitness.com` | Cross-links used in [`club.ts`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/frontend/src/lib/club.ts). |

---

## 5. Run Migrations, Bootstrap & Start Backend

From `hk_biomertic\backend`:

```powershell
# 1. Apply Alembic PostgreSQL migrations
.\.venv\Scripts\alembic.exe upgrade head

# 2. Seed default gym ("Team Muscle Fitness"), default plans & classes, and Super Admin password
#    Password requirement: 12-128 chars with uppercase, lowercase, and digit.
.\.venv\Scripts\python.exe app.py --bootstrap --set-super-admin-password

# 3. Start FastAPI backend on port 8000
.\.venv\Scripts\uvicorn.exe main:app --reload --host 127.0.0.1 --port 8000
```

Verify backend health in another terminal:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
# Expected: @{ status = "ok"; database = "postgresql" }
```

---

## 6. Install & Start Frontend

Open a second PowerShell window in `hk_biomertic\frontend`:

```powershell
cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic\frontend

# 1. Install npm dependencies
npm.cmd install

# 2. Start Next.js 15 dev server on port 3000
npm.cmd run dev
```

Open **`http://localhost:3000`** in your browser.
- Public home & marketing pages: `http://localhost:3000/`
- Login portal (Members, Gym Admins, Super Admin): `http://localhost:3000/login`
- First Super Admin login will prompt you to scan a TOTP QR code (Google Authenticator / Microsoft Authenticator / Authy) and verify a 6-digit code to enable MFA.

---

## 7. Running Tests & Verification Checks

### Backend Unit & Security Tests (no live DB needed for security suite)
From `hk_biomertic\backend`:
```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_enterprise_security -v
```

### Backend PostgreSQL Integration Tests (requires running PostgreSQL + migrated & bootstrapped DB)
From `hk_biomertic\backend`:
```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_postgres_integration -v
```

### Frontend TypeScript Check & Production Build
From `hk_biomertic\frontend`:
```powershell
.\node_modules\.bin\tsc.cmd --noEmit -p tsconfig.json
npm.cmd run build
```

---

## 8. Production Deployment (Vercel + Supabase)

[`vercel.json`](file:///c:/Users/heman/OneDrive/Desktop/hkd_project/hk_biomertic/vercel.json) deploys both services in one Vercel project:
- `/` → `frontend/` (Next.js)
- `/api/*` → `backend/` (FastAPI `main:app`)
- `BACKEND_URL` is injected automatically via Vercel service bindings (**do not** set `BACKEND_URL` manually in Vercel).

### Production Checklist
1. **Configure Vercel Environment Variables**:
   - **Secrets**: `DATABASE_URL` (Supabase Transaction Pooler `:6543` URI with `?sslmode=require`), `JWT_PRIVATE_KEY`, `MFA_ENCRYPTION_KEY`, `GYM_QR_SECRET`, `RESEND_API_KEY`
   - **Non-secrets**: `APP_ENV=production`, `APP_BASE_URL=https://<your-domain>`, `CORS_ALLOWED_ORIGINS=https://<your-domain>`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax`, `INITIAL_SUPER_ADMIN_EMAIL`, `JWT_ALGORITHM=RS256`, `JWT_ISSUER=gym-management-api`, `JWT_AUDIENCE=gym-management-portal`, `JWT_PUBLIC_KEY`, `EMAIL_PROVIDER=resend`, `EMAIL_FROM`, `EMAIL_FROM_NAME`, `EMAIL_REPLY_TO`, `NEXT_PUBLIC_APP_URL`, `NEXT_PUBLIC_GYM_NAME`, `NEXT_PUBLIC_GYM_CONTACT_EMAIL`, `NEXT_PUBLIC_GYM_WHATSAPP`
2. **Initialize Production Database** (run once locally pointing `DATABASE_URL` to your production Supabase URI):
   ```powershell
   cd C:\Users\heman\OneDrive\Desktop\hkd_project\hk_biomertic\backend
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\python.exe app.py --bootstrap --set-super-admin-password
   ```
3. **Deploy** via Vercel Git integration or `vercel --prod`.
