# TEAM MUSCLE FITNESS

Interactive gym & member portal powered by **FastAPI** (`backend/`) and **Next.js** (`frontend/`), backed by SQLite (`gym.sqlite3`).

## Quick start (PowerShell)

### 1. Start the FastAPI backend (Terminal 1)

From `gym_studio\backend`:

```powershell
# Create virtual environment and install dependencies (first time only)
C:\Users\heman\AppData\Local\Python\bin\python3.12.exe -m venv myenv
.\myenv\Scripts\python.exe -m pip install -r requirements.txt

# Run backend with auto-reload
.\myenv\Scripts\python.exe -m uvicorn main:app --reload
```

### 2. Start the Next.js frontend (Terminal 2)

From `gym_studio\frontend`:

```powershell
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:3000`.

## Role Separation & Portals

- **Members (`/member`)**: Sign in with member code, email, or mobile number + access key; complete profile setup, track weekly streaks & workout logs, book group classes, view payments, rotate key, and sign out.
- **Front-Desk Staff / Admin (`/admin` → `/desk`)**: Unlisted URL (not linked in public navigation). Staff can check in members, manage memberships, record payments, manage classes/CRM, change their own password, and sign out—with no visibility into superadmin controls. (`/staff/login` also aliases to `/admin`.)
- **Superadmin / Developer (`/dev-console`)**: Completely hidden route (`hk_dev` cookie, `404` when unauthenticated or accessed by an `admin`). Manages front-desk admin accounts, system stats, and operator password.

## Subdomain Linking (`portal.teammusclefitness.com`)

Recommended subdomain: **`portal.teammusclefitness.com`** (linked with **`https://www.teammusclefitness.com`**).
- Set `NEXT_PUBLIC_MAIN_SITE_URL=https://www.teammusclefitness.com`
- Set `NEXT_PUBLIC_PORTAL_URL=https://portal.teammusclefitness.com`
- Set `COOKIE_DOMAIN=.teammusclefitness.com` and `GYM_SECURE_COOKIES=1` on the FastAPI backend
- `CORS_ORIGINS` already allows `https://portal.teammusclefitness.com` and `https://www.teammusclefitness.com` by default.
