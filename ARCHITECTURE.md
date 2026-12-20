# TEAM MUSCLE FITNESS — System & Device-Independent Entry Architecture

> Production architecture for **hk_biomertic**, built with **Next.js 15 App Router**, **FastAPI**, **PostgreSQL 18** (`SQLAlchemy 2.0` + `psycopg` + `Alembic`), and **Resend**.

---

## Core Architectural Principle

> **"IDENTITY INPUT IS PLUGGABLE; ACCESS VALIDATION AND ATTENDANCE RECORDING ARE CENTRALIZED."**

```text
  Phone Camera / QR Upload (/scanner) ─┐
  Member ID Fallback (/scanner)       ─┼─► Scanner Device Auth ─► Identity Resolution ─► Central Check-In Engine ─► visits (PostgreSQL)
  Admin Portal (/api/admin/*)         ─┤        (gym_id)          (QR / MEMBER_ID /     (26-Check Pipeline +          │
  Future QR / Biometric / NFC HW      ─┘                         BIOMETRIC / NFC)       uq_visits_user_day)    USER / ADMIN / SUPER_ADMIN Views
```

---

## 1. Current Verified Configuration (Non-Secret Names & Roles)

| Domain | Configuration | Status |
|---|---|---|
| **Initial Gym Tenant** | `TEAM MUSCLE FITNESS` (`slug: team-muscle-fitness`), `https://www.teammusclefitness.com/`, `contact_email: interviewacc2400@gmail.com` | **IMPLEMENTED AND VERIFIED** |
| **Sending Identity (Resend)** | Verified domain `teammusclefitness.com`, sender `TMF Gym Management <notifications@teammusclefitness.com>` | **IMPLEMENTED AND VERIFIED** |
| **Dynamic Tenant Reply-To** | Resolved per gym from `gyms.contact_email` (`EMAIL_REPLY_TO` acts only as fallback) | **IMPLEMENTED AND VERIFIED** |
| **Platform Super Admin** | `INITIAL_SUPER_ADMIN_EMAIL=hkoffice2402@gmail.com` (TOTP MFA + 15-min step-up re-auth) | **IMPLEMENTED AND VERIFIED** |
| **Scanner Devices** | Stored and managed per gym in PostgreSQL (`scanner_devices` table), not `.env` | **IMPLEMENTED AND VERIFIED** |
| **Dedicated Platform Domain** | Separate `notifications@<platform-domain>` sender when scaling multiple brands | **PROPOSED / FUTURE** |

### Environment Variable Reference (Names & Purpose Only)

- **Database & App:** `APP_ENV`, `APP_BASE_URL`, `DATABASE_URL` (PostgreSQL only; SQLite rejected), `INITIAL_SUPER_ADMIN_EMAIL`
- **JWT & Crypto:** `JWT_ALGORITHM` (`RS256` / `ES256`), `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`, `MFA_ENCRYPTION_KEY`, `GYM_QR_SECRET`
- **Session & Cookies:** `ACCESS_TOKEN_EXPIRE_MINUTES_*`, `REFRESH_TOKEN_EXPIRE_*`, `SESSION_IDLE_TIMEOUT_*`, `SESSION_ABSOLUTE_TIMEOUT_*`, `CORS_ALLOWED_ORIGINS`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `COOKIE_DOMAIN`
- **Email:** `EMAIL_PROVIDER`, `EMAIL_FROM`, `EMAIL_FROM_NAME`, `EMAIL_REPLY_TO`, `RESEND_API_KEY`, optional `SMTP_*` / `SENDGRID_API_KEY` / `POSTMARK_SERVER_TOKEN`
- **Frontend (`NEXT_PUBLIC_*` + BFF):** `BACKEND_URL`, `NEXT_PUBLIC_APP_URL`, `NEXT_PUBLIC_GYM_NAME`, `NEXT_PUBLIC_GYM_CONTACT_EMAIL`, `NEXT_PUBLIC_PORTAL_URL`, `NEXT_PUBLIC_MAIN_SITE_URL`, `NEXT_PUBLIC_GYM_WHATSAPP`

---

## 2. Verified Implementation Status Matrix

| Capability | Current Status | Code & Verification Evidence |
|---|---|---|
| **Member QR** | **IMPLEMENTED AND VERIFIED** | [qr_service.py](backend/qr_service.py) issues 1 persistent `MemberQrPass` per user, 24-hex HMAC-SHA256 signed, rotated only on regenerate/member sync. Verified in [test_entry_and_scanners.py](backend/tests/test_entry_and_scanners.py). |
| **QR camera scan** | **IMPLEMENTED BUT NOT VERIFIED** | [scanner/page.tsx](frontend/src/app/scanner/page.tsx) implements `navigator.mediaDevices.getUserMedia` (rear camera preferred) + `jsQR` frame loop + 3.5s cooldown + unmount cleanup. Built in Next.js (`tsc` + `next build`), awaiting physical phone camera test. |
| **QR image upload** | **IMPLEMENTED AND VERIFIED** | Both `/scanner` and `/admin` decode uploaded PNG/JPG client-side via `<canvas>` + `jsQR` (images never stored server-side). |
| **Member ID fallback** | **IMPLEMENTED AND VERIFIED** | `/scanner` & `POST /api/entry/check-in` (`method="MEMBER_ID"`) + `POST /api/admin/check-in` invoke [checkin_service.py](backend/checkin_service.py). Verified in integration tests. |
| **Membership validation** | **IMPLEMENTED AND VERIFIED** | `process_check_in` validates Gym `ACTIVE`, User `ACTIVE`, membership assigned, `paused`, `start_date <= today` (`NOT_STARTED`), `expires_at`, and `payment_due_at`. |
| **Duplicate check-in** | **IMPLEMENTED AND VERIFIED** | `uq_visits_user_day` + `begin_nested()` `IntegrityError` recovery returns `409 ALREADY_CHECKED_IN` safely without duplicate rows. |
| **Visits/attendance** | **IMPLEMENTED AND VERIFIED** | Single authoritative `visits` table (`id`, `gym_id`, `user_id`, `visit_day`, `checked_at`, `method`, `source_type`, `scanner_device_id`); no duplicate `attendance` table. |
| **User attendance** | **IMPLEMENTED AND VERIFIED** | `GET /api/user/me` + `/user` UI displays personal `total_visits`, `last_visit`, 7-day chart, streak, and Attendance History table (`Date`, `Time`, `Gym`, `Method`). |
| **Admin attendance** | **IMPLEMENTED AND VERIFIED** | `GET /api/admin/attendance` + `/admin` **Attendance** tab provides paginated, gym-scoped filtering by search, dates, method, and scanner. |
| **Super Admin attendance** | **IMPLEMENTED AND VERIFIED** | `GET /api/super-admin/attendance` + `/super-admin` **Attendance** tab provides cross-gym filtering by gym, member, date, method, and scanner. |
| **Phone scanner** | **IMPLEMENTED AND VERIFIED (API) / UI BUILT** | Dedicated `/scanner` kiosk route works independently of `/admin` using HttpOnly `tmf_scanner` device cookie (`POST /api/entry/pair` -> `POST /api/entry/check-in`). |
| **Scanner device model** | **IMPLEMENTED AND VERIFIED** | `ScannerDevice` (`scanner_devices` table via migration `0003_scanner_devices`) binds each `SCN-*` device to one `gym_id`. |
| **Scanner authentication** | **IMPLEMENTED AND VERIFIED** | `require_scanner_device` ([deps.py](backend/deps.py)) authenticates revocable SHA-256 `credential_hash` via `tmf_scanner` HttpOnly cookie (+ CSRF) or `X-Scanner-Token` header; rejects Admin/Super Admin APIs. |
| **Device registration** | **IMPLEMENTED AND VERIFIED** | Super Admin (`/api/super-admin/scanners`) and Admin (`/api/admin/scanners`, own gym only) register devices and issue single-use 15-min hashed pairing tokens. |
| **Device revocation** | **IMPLEMENTED AND VERIFIED** | `PATCH .../scanners/{id}` transitions `ACTIVE`/`SUSPENDED`/`REVOKED`; revoked scanners immediately clear `credential_hash` and return `403 SCANNER_REVOKED`. |
| **QR hardware** | **PROPOSED / FUTURE** | `device_type="QR_HARDWARE"` and `X-Scanner-Token` bearer path are built; physical reader bridge/hardware not attached yet. |
| **Biometric hardware** | **PROPOSED / FUTURE** | `device_type="BIOMETRIC_HARDWARE"` and `IdentityInput(method="BIOMETRIC")` hook exist; fingerprint matcher integration is future work. |
| **Offline mode** | **NOT IMPLEMENTED (Intentional)** | Offline check-in is disabled; unreachable backend fails closed (`SERVICE_UNAVAILABLE`) so entry cannot be spoofed offline. |
| **Audit logging** | **IMPLEMENTED AND VERIFIED** | `CHECK_IN_GRANTED`, `CHECK_IN_DENIED`, `CHECK_IN_DUPLICATE`, `QR_VALIDATION_FAILED`, `SCANNER_AUTH_FAILED`, `SCANNER_CROSS_TENANT_ATTEMPT`, and `SCANNER_REGISTERED/ACTIVATED/SUSPENDED/REVOKED/REPAIRED` persist cleanly in `audit_logs` / `security_events`. |

---

## 3. Centralized Validation Pipeline ([backend/checkin_service.py](backend/checkin_service.py))

All entry requests (`POST /api/entry/check-in`, `POST /api/admin/check-in`, `POST /api/admin/qr/scan`) converge on `process_check_in(...)` in deterministic order:

1. **Scanner Auth & Device Check:** Valid `tmf_scanner` / `X-Scanner-Token` → device exists → not `REVOKED` (`SCANNER_REVOKED`) → `status == "ACTIVE"` (`SCANNER_INACTIVE`) → `scanner.gym_id == gym.id` (`SCANNER_WRONG_GYM`) → optional client `scanner_device_id` matches authenticated `device.device_identifier` (`SCANNER_IDENTITY_MISMATCH`).
2. **Gym Check:** Gym exists (`GYM_NOT_FOUND`) and `gym.status == "ACTIVE"` (`GYM_INACTIVE`).
3. **Pluggable Identity Resolution (`resolve_identity`):**
   - `method == "QR"`: `verify_qr_credential` checks JSON format (`QR_MALFORMED`), 24-hex HMAC-SHA256 signature (`INVALID_QR`), gym ID match (`QR_WRONG_GYM`), member lookup (`MEMBER_NOT_FOUND`), and active `member_qr_passes.qr_id` (`QR_REVOKED`, `QR_WRONG_MEMBER`). **Does not** check membership entitlement.
   - `method == "MEMBER_ID"`: resolves `User` by normalized `member_code` (`MEMBER_NOT_FOUND`, `MEMBER_WRONG_GYM`).
   - `method in {"BIOMETRIC", "NFC"}`: reserved hardware adapter hook.
4. **Member Account Check:** `ACTIVE` (`ACCOUNT_SUSPENDED`, `ACCOUNT_DEACTIVATED`, `ACCOUNT_INACTIVE`).
5. **Membership Check:** Exists (`MEMBERSHIP_NOT_FOUND`), unpaused (`MEMBERSHIP_PAUSED`), `start_date <= today` (`MEMBERSHIP_NOT_STARTED`), `expires_at >= today` (`MEMBERSHIP_EXPIRED`), `payment_due_at >= today` (`PAYMENT_RESTRICTED`).
6. **Duplicate & Concurrency Guard:** Checks existing `(user_id, today)` row and inserts `Visit` inside a `db.begin_nested()` savepoint protected by PostgreSQL unique constraint `uq_visits_user_day`, converting races cleanly into `ALREADY_CHECKED_IN` (`409`).

---

## 4. Architecture Diagrams

### 4.1 Overall System & Deployment Architecture

```mermaid
flowchart LR
    U["Member / Admin / Super Admin / Phone Kiosk"] -->|"HTTPS / & /scanner"| FE["Next.js 15 Frontend (frontend/)"]
    U -->|"HTTPS /api/* (Vercel Rewrite)"| BE["FastAPI Backend (backend/main.py)"]
    FE -->|"Local Dev BFF Proxy (BACKEND_URL)"| BE
    BE -->|"SQLAlchemy 2.0 + psycopg"| PG["PostgreSQL 18 / Supabase"]
    BE -->|"HTTPS POST /emails"| RS["Resend API (teammusclefitness.com)"]
```

### 4.2 Multi-Tenant & Scanner Fleet Architecture

```mermaid
flowchart TD
    SA["SUPER_ADMIN (gym_id = NULL, Mandatory MFA)"] -->|"Manages Gyms, Admins & Scanner Fleet"| G1["Gym 1: Team Muscle Fitness (interviewacc2400@gmail.com)"]
    SA -->|"Scales to Gym 2..N"| G2["Gym N: Any Added Gym (own contact_email)"]
    G1 --> A1["ADMIN (Gym 1 Only)"]
    G1 --> U1["USER (Gym 1 Members)"]
    G1 --> D1["SCANNER_DEVICE: SCN-TMF-001 (PHONE) / Future HW"]
    G2 --> A2["ADMIN (Gym N Only)"]
    G2 --> U2["USER (Gym N Members)"]
    G2 --> D2["SCANNER_DEVICE: SCN-GYM2-001"]
```

### 4.3 Device Authentication, Pairing & Identity Resolution

```mermaid
flowchart TD
    K["Phone Kiosk / Hardware"] -->|"1. Single-Use Token -> POST /api/entry/pair"| AUTH["Issue HttpOnly tmf_scanner Cookie (or X-Scanner-Token)"]
    AUTH -->|"2. Server derives scanner_devices.gym_id"| CHECK["Verify Active & Unrevoked + Client ID Match"]
    P_QR["Phone QR / Upload"] -->|"method: QR"| API["POST /api/entry/check-in"]
    P_ID["Member ID Fallback"] -->|"method: MEMBER_ID"| API
    HW_Q["Future QR Hardware"] -->|"method: QR"| API
    HW_B["Future Biometric HW"] -->|"method: BIOMETRIC"| API
    ADM_S["Admin Portal (/api/admin/qr/scan & /check-in)"] -->|"Unified Internal Call"| ENG["Central Check-In Engine (checkin_service.py)"]
    API --> CHECK --> RES["resolve_identity (QR / MEMBER_ID / Reserved HW)"] --> ENG
    ENG -->|"Result"| DB["PostgreSQL: visits + audit_logs + security_events"]
    DB --> V1["USER: Own Attendance (/user)"]
    DB --> V2["ADMIN: Own Gym Attendance (/admin)"]
    DB --> V3["SUPER_ADMIN: Cross-Gym Attendance (/super-admin)"]
```

### 4.4 Phone QR Check-In Sequence

```mermaid
sequenceDiagram
    participant K as Entrance Phone (/scanner)
    participant API as FastAPI (/api/entry/check-in)
    participant QR as qr_service.py (HMAC + qid)
    participant ENG as checkin_service.py
    participant DB as PostgreSQL

    Note over K,API: Admin Portal (/admin) does NOT need to be open
    K->>K: Scan QR via Camera (or Upload Image via jsQR)
    K->>API: POST /api/entry/check-in (method=QR, credential, scanner_device_id)
    API->>DB: Verify tmf_scanner credential_hash, ACTIVE status & gym_id
    API->>QR: verify_qr_credential(credential, expected_gym_id)
    QR->>DB: Check HMAC-SHA256 & latest member_qr_passes.qr_id
    QR-->>ENG: Normalized user_id + member_code
    ENG->>DB: Validate Gym, Account, Membership Dates/Payment, Visit Today
    alt Eligible & First Visit Today
        ENG->>DB: Savepoint INSERT visits + audit_logs (CHECK_IN_GRANTED)
        API-->>K: 200 ACCESS_GRANTED (Name, Code, Plan, Valid Until, Check-in Time)
    else Ineligible or Duplicate
        ENG->>DB: Write CHECK_IN_DENIED / CHECK_IN_DUPLICATE + security_events
        API-->>K: Structured Denial Code + Auto-Reset Kiosk UI
    end
```

### 4.5 Authentication, Session Rotation & Super Admin MFA Flow

```mermaid
sequenceDiagram
    participant C as Client Browser
    participant A as FastAPI Auth (/api/auth)
    participant DB as PostgreSQL

    C->>A: POST /api/auth/login (email, password)
    A->>DB: Rate limit + Argon2id verify + status ACTIVE
    alt Role == SUPER_ADMIN
        A-->>C: Set HttpOnly tmf_mfa_challenge cookie (5 min)
        C->>A: POST /api/auth/mfa/setup or /mfa/verify (6-digit TOTP)
    end
    A->>DB: Create UserSession (jti, token_family_id, SHA-256 refresh_token_hash)
    A-->>C: Set HttpOnly cookies (tmf_access, tmf_refresh) + tmf_csrf
    C->>A: Protected API call + X-CSRF-Token
    alt Access JWT expired (401)
        C->>A: POST /api/auth/refresh
        A->>DB: Rotate refresh session in same token_family_id
        A-->>C: New tmf_access + tmf_refresh + tmf_csrf
    end
```

### 4.6 Account Onboarding & Tenant-Aware Email Routing

```mermaid
flowchart LR
    REQ["Public /request-account or /signup"] -->|"status = PENDING"| AR["AccountRequest Row"]
    AR -->|"Platform Email (Reply-To: hkoffice2402@gmail.com)"| SA["Super Admin Inbox & /super-admin"]
    SA -->|"Approve + PASSWORD_SETUP Token (24h)"| APP["account_approved Email"]
    SA -->|"Create User + INVITATION Token (24h)"| INV["invitation Email"]
    ADM["Gym Admin Creates Member"] -->|"PASSWORD_SETUP Token (24h)"| PWS["password_setup Email"]
    APP -->|"Gym-Level (resolve_reply_to gym=Gym)"| RS["Resend: From notifications@teammusclefitness.com | Reply-To = gym.contact_email"]
    INV -->|"Gym-Level (resolve_reply_to gym=Gym)"| RS
    PWS -->|"Gym-Level (resolve_reply_to gym=Gym)"| RS
```

---

## 5. Clean-Start Bootstrap & Testing Flow (Development Only)

For local development only (`APP_ENV=development` + `localhost`/`127.0.0.1`), `backend/app.py` supports:

```powershell
# Safe dev-only table wipe (strictly blocked when APP_ENV != 'development' or non-local DB)
cd backend
.\.venv\Scripts\python.exe app.py --reset-dev-db --confirm-dev-reset

# Recreate schema via Alembic and seed Team Muscle Fitness + Super Admin
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe app.py --bootstrap --set-super-admin-password
```

---

## 6. Database Schema (`19` Tables) & API Map

### Tables (`backend/models.py`, Alembic `0001` → `0003`)
- **Tenants, Devices & Identity:** `gyms`, `scanner_devices`, `users`, `sessions`, `one_time_tokens`, `account_requests`
- **Memberships, QR & Billing:** `membership_plans`, `memberships`, `member_qr_passes`, `payments`
- **Club Operations:** `visits` (`uq_visits_user_day`, `method`, `source_type`, `scanner_device_id`), `workout_logs`, `gym_classes`, `class_bookings`, `announcements`, `member_messages`
- **Governance:** `audit_logs`, `security_events`, `portal_settings`

### Endpoints Overview
- **Entry & Scanner Device (`/api/entry/*`):** `POST /pair`, `GET /status`, `GET /health`, `POST /unpair`, `POST /check-in`
- **Auth (`/api/auth/*`, `/auth/*`):** `GET /csrf`, `POST /login`, `POST /mfa/setup`, `POST /mfa/enable`, `POST /mfa/verify`, `POST /reauth`, `POST /refresh`, `POST /logout`, `POST /logout-all`, `POST /forgot-password`, `POST /set-password`, `POST /reset-password`, `POST /change-password`, `POST /verify-email`, `GET /me`, `GET /sessions`, `DELETE /sessions/{id}`
- **Public (`/api/*`):** `GET /health`, `GET /config`, `GET /public/gyms`, `GET /plans`, `GET /classes`, `GET /public/overview`, `POST /enquiries/{kind}`, `POST /account-requests`
- **User (`/api/user/*`):** `GET /me`, `PUT /profile`, `PUT /goal`, `POST /qr/regenerate`, `POST/DELETE /workouts`, `POST/DELETE /bookings`, `POST /messages/{id}/read`
- **Admin (`/api/admin/*`):** `GET /dashboard`, `GET/POST /members`, `GET /members/{id}`, `PUT /members/{id}/profile`, `POST /members/{id}/status`, `POST /members/{id}/qr/regenerate`, `POST /check-in`, `POST /qr/scan`, `GET /attendance`, `GET/POST /scanners`, `POST /scanners/{id}/pair-token`, `PATCH /scanners/{id}`, `GET/POST /plans`, `PUT /plans/{id}`, `GET/POST /payments`, `POST /payments/{id}/confirm`, `GET/POST /classes`, `PATCH /classes/{id}`, `GET/POST /announcements`, `PATCH /announcements/{id}`, `POST /reminders/send`, `GET /reports`, `PUT /gym-settings`
- **Super Admin (`/api/super-admin/*`):** `GET /dashboard`, `GET/POST /gyms`, `PATCH /gyms/{id}`, `GET /account-requests`, `POST /account-requests/{id}/approve`, `POST /account-requests/{id}/reject`, `GET/POST /users`, `POST /users/{id}/status`, `POST /users/{id}/role`, `POST /users/{id}/reset-password`, `GET /attendance`, `GET/POST /scanners`, `POST /scanners/{id}/pair-token`, `PATCH /scanners/{id}`, `GET /memberships`, `GET /payments`, `POST /payments/{id}/refund`, `GET /audit-logs`, `GET /security-events`, `GET /sessions`, `DELETE /sessions/{id}`, `GET/PUT /settings`
