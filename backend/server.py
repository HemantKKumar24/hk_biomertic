import argparse
import getpass
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import sqlite3
import ssl
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
ASSETS = {
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/hero.png": ("hero.png", "image/png"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}
GYM = os.environ.get("GYM_NAME", "Hemant Kumar Strength Club")
CSRF = secrets.token_urlsafe(32)
MEMBER_COOKIE = "hk_member"
STAFF_COOKIE = "hk_staff"
SESSION_SECONDS = 8 * 60 * 60
RESET_SECONDS = 30 * 60
OWNER_MIN_LENGTH = 12
CODE_PATTERN = r"[A-Z0-9-]{2,20}"
SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enquiries (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('signup', 'demo')),
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    city TEXT NOT NULL,
    goal TEXT NOT NULL,
    submitted TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS pending_signup_email ON enquiries(email)
    WHERE kind = 'signup' AND resolved = 0;
CREATE UNIQUE INDEX IF NOT EXISTS pending_signup_phone ON enquiries(phone)
    WHERE kind = 'signup' AND resolved = 0;
CREATE TABLE IF NOT EXISTS member_contacts (
    code TEXT PRIMARY KEY REFERENCES members(code),
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS membership_settings (
    code TEXT PRIMARY KEY REFERENCES members(code),
    plan TEXT NOT NULL,
    payment_due TEXT NOT NULL,
    paused INTEGER NOT NULL CHECK (paused IN (0, 1))
);
CREATE VIEW IF NOT EXISTS membership_status AS
SELECT members.code, name, expires,
       COALESCE(plan, 'General membership') AS plan,
       COALESCE(payment_due, expires) AS payment_due,
       COALESCE(paused, 0) AS paused,
       CASE
         WHEN paused = 1 THEN 'Deactivated'
         WHEN expires < date('now', 'localtime') THEN 'Expired'
         WHEN payment_due < date('now', 'localtime') THEN 'Payment overdue'
         ELSE 'Active'
       END AS status
FROM members LEFT JOIN membership_settings USING (code);
CREATE TABLE IF NOT EXISTS staff_accounts (
    username TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('super_admin', 'admin')),
    active INTEGER NOT NULL CHECK (active IN (0, 1))
);
CREATE TABLE IF NOT EXISTS staff_account_sessions (
    token_hash TEXT PRIMARY KEY,
    username TEXT NOT NULL REFERENCES staff_accounts(username),
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS member_access (
    code TEXT PRIMARY KEY REFERENCES members(code),
    key_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS member_key_cycles (
    code TEXT PRIMARY KEY REFERENCES members(code),
    valid_through TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS member_resets (
    code TEXT PRIMARY KEY REFERENCES members(code),
    token_hash TEXT NOT NULL UNIQUE,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS member_sessions (
    token_hash TEXT PRIMARY KEY,
    code TEXT NOT NULL REFERENCES members(code),
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
    code TEXT NOT NULL REFERENCES members(code),
    day TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    PRIMARY KEY (code, day)
);
"""


def escape(value):
    return html.escape(str(value))


ICONS = {
    "dumbbell": '<path d="M6 5H3v14h3zM21 5h-3v14h3zM6 12h12M9 8v8m6-8v8"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    "users": '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18M10 15h4"/>',
    "bolt": '<path d="m13 2-9 12h7l-1 8 10-12h-7l1-8Z"/>',
}


def icon(name):
    return (
        '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        + ICONS[name] + '</svg>'
    )


def page(title, content):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | {escape(GYM)}</title><link rel="stylesheet" href="/style.css"><link rel="icon" href="/favicon.svg" type="image/svg+xml"><script src="/app.js" defer></script>
</head><body><header><div class="wrap nav">
<a class="brand" href="/"><span aria-hidden="true">HK</span>{escape(GYM)}</a>
<nav class="nav-actions" aria-label="Account"><a class="nav-link" href="/features">Features</a><a class="nav-link" href="/guide">How it works</a><a class="nav-link" href="/about">About</a><a class="nav-link" href="/member">Member portal</a><a class="nav-link" href="/desk">Staff</a></nav>
</div></header><main>{content}</main>
<footer class="club-footer"><div class="wrap footer-grid">
<div><strong>{escape(GYM)}</strong><p>Hemant Kumar ? AI Engineer</p><address>Tirumalagiri, Secunderabad, Telangana ? 500015</address></div>
<nav aria-label="Footer"><a href="/features">Features</a><a href="/guide">How it works</a><a href="/#reviews">Member reviews</a><a href="/member">Member portal</a></nav>
<section class="footer-help"><strong>Need help?</strong><p>Our team is here to help you.</p>
<a href="mailto:hkoffice2402@gmail.com">hkoffice2402@gmail.com</a>
<a href="tel:+918686545253">+91 8686545253</a>
<p>Existing Attendo customer? <a href="https://payroll.petpooja.com/login" title="Log in to your Attendo account">Sign in ?</a></p></section>
<nav class="footer-legal" aria-label="Club policies"><a href="/privacy">Privacy Policy</a><a href="/terms">Terms &amp; Conditions</a></nav>
<p class="copyright">? {date.today().year} Hemant Kumar Strength Club</p></div></footer></body></html>"""


def home():
    contact = os.environ.get("GYM_WHATSAPP", "")
    action = ('<a class="button" href="https://wa.me/' + contact + '">Ask about membership</a>'
              if re.fullmatch(r"[1-9][0-9]{7,14}", contact)
              else '<a class="button" href="#membership">Explore membership</a>')
    return page("Training and membership", f"""
<section class="hero"><div class="hero-glow" aria-hidden="true"></div><div class="wrap hero-copy">
<p class="eyebrow hero-label">{icon("bolt")}{escape(GYM)}</p>
<h1>Show up.<br><em>Get stronger.</em></h1>
<p>Build strength one session at a time in Tirumalagiri, Secunderabad.</p><div class="hero-actions">{action}<a class="nav-link" href="/demo">Book a free demo</a></div>
</div></section>
<section class="wrap section" id="membership">
<p class="eyebrow">MEMBERSHIP</p><h2>Make training part of your week.</h2>
<div class="grid">
<article class="card"><div class="icon-tile">{icon("dumbbell")}</div><h3>Find your routine</h3><p>Talk with the gym team about your goals and available membership options.</p></article>
<article class="card"><div class="icon-tile">{icon("check")}</div><h3>Check in at the desk</h3><p>Give staff your member code when you arrive. They'll confirm your membership and record your visit.</p></article>
</div></section>
<section class="wrap section questions"><h2>Before your first visit</h2>
<details><summary>How do I ask about membership?</summary><p>Speak with the gym team about available plans and current rates.</p></details>
<details><summary>How does check-in work?</summary><p>Give the front desk your member code. Staff will confirm your membership and log your visit.</p></details>
<details><summary>What if my membership has expired?</summary><p>Ask the front desk to renew it. Staff can update your expiry date using your existing member code.</p></details>
</section>
<section class="wrap section"><p class="eyebrow">TWO DASHBOARDS</p><h2>Built for staff and members</h2>
<div class="grid">
<article class="card role-card"><div class="icon-tile">{icon("calendar")}</div><h3>For the owner</h3>
<p>See gym-wide attendance, manage memberships and review signup and demo requests.</p>
<a href="/staff/login">Open the staff workspace</a></article>
<article class="card role-card"><div class="icon-tile">{icon("dumbbell")}</div><h3>For members</h3>
<p>Check your membership expiry, show your digital card and track your training visits.</p>
<a href="/member">Open the member dashboard</a></article></div></section>
<section id="reviews" class="wrap section"><p class="eyebrow">MEMBER REVIEWS</p><h2>What members say</h2>
<div class="card review-card"><div class="icon-tile">{icon("users")}</div><p>No member reviews have been published yet.</p>
<a href="/guide">Explore the member experience</a></div></section>""")


FEATURE_GROUPS = (
    ("Membership management", "Available", "Add members, renew memberships, filter active and expired accounts, and issue or reset portal keys."),
    ("Staff attendance", "Available", "Record manual check-ins with expiry and duplicate checks. Search visit history and view weekly attendance."),
    ("Member dashboard", "Available", "Personal sign-in, membership status and expiry, barcode membership card, visit totals, weekly activity and visit history."),
    ("Phone camera scanning", "Compatible devices", "Scan membership barcodes and QR codes containing a member code on supported browsers over HTTPS."),
    ("Club website", "Available", "Membership information, FAQs, interactive walkthrough, club location and optional WhatsApp enquiries."),
    ("Membership and demo requests", "Available", "Request membership or a free walkthrough. Staff can review and resolve requests from their own inbox."),
    ("Online membership payments", "Roadmap", "Collect renewal payments and share receipts."),
    ("Class booking", "Roadmap", "Publish a timetable and let members reserve spaces."),
    ("Workout tracking", "Roadmap", "Log exercises and track personal progress."),
    ("Renewal reminders and exports", "Roadmap", "Send membership reminders and download attendance reports."),
    ("Passkey sign-in", "Roadmap", "Sign in on a personal device using supported fingerprint or Face ID verification."),
)


def features_page():
    cards = "".join(
        f'<article class="card feature-card" data-feature="{state}"><span class="badge feature-badge">{state}</span>'
        f'<h2>{title}</h2><p>{description}</p></article>' for title, state, description in FEATURE_GROUPS
    )
    return page("Features", f"""
<section class="wrap section info-page"><p class="eyebrow">CLUB FEATURES</p><h1>Explore the club app</h1>
<div class="filter-buttons" data-feature-filters hidden>
<button type="button" aria-pressed="true" data-filter="all">All features</button>
<button type="button" class="quiet" aria-pressed="false" data-filter="ready">Available now</button>
<button type="button" class="quiet" aria-pressed="false" data-filter="roadmap">Roadmap</button></div>
<div class="grid feature-grid">{cards}</div></section>""")


def guide_page():
    return page("How it works", f"""
<section class="wrap section info-page"><p class="eyebrow">CLUB WALKTHROUGH</p><h1>From sign-in to check-in</h1>
<div class="walkthrough grid"><img src="/hero.png" alt="Illustration of an athlete preparing to lift" width="1536" height="1024">
<div class="card">
<details open name="walkthrough"><summary>Get access from the front desk</summary><p>Staff create your membership and privately share your member code and access key.</p></details>
<details name="walkthrough"><summary>Open your digital membership card</summary><p>Sign in to the member portal to see your card and membership expiry date.</p></details>
<details name="walkthrough"><summary>Check in when you arrive</summary><p>Show your card to staff. They can type your code or scan the barcode with a compatible phone over HTTPS.</p></details>
<details name="walkthrough"><summary>Track your training visits</summary><p>Your dashboard shows recorded visits, weekly activity and membership status.</p></details>
</div></div><a class="button" href="/member">Open member portal</a></section>""")


def info_page(path):
    content = {
        "/about": ("About the club", """<p>Hemant Kumar Strength Club is based in Tirumalagiri,
Secunderabad, Telangana ? 500015. The club site was built by Hemant Kumar, AI Engineer.</p>
<p>The member portal brings your digital card, membership status and training visits together. Staff can help you choose a membership and get checked in.</p>
<a class="button" href="/signup">Request membership</a>"""),
        "/privacy": ("Privacy Policy", """<h2>Information the app stores</h2>
<p>Signup and demo requests contain the contact details you submit. The club also stores member codes, membership expiry dates, visit timestamps, and session data used to keep you signed in.</p>
<h2>How it is used</h2><p>Staff use these records to respond to requests, manage memberships and confirm visits. Members can view their own records. Supported camera scanning reads membership codes without saving photos or video.</p>
<h2>Questions about your data</h2><p>For a correction or removal request, email <a href="mailto:hkoffice2402@gmail.com">hkoffice2402@gmail.com</a>.</p>"""),
        "/terms": ("Terms & Conditions", """<h2>Membership and access</h2>
<p>An online request does not activate a membership. Club staff confirm membership, fees, access dates and applicable rules directly with you.</p>
<h2>Using your account</h2><p>Keep your access key private. Ask staff to correct any attendance entries or replace a lost access key.</p>
<h2>Check-in</h2><p>Show your member card or provide your member code at the front desk. Staff confirm eligibility and record the visit.</p>
<h2>Contact</h2><p>Contact the club at <a href="mailto:hkoffice2402@gmail.com">hkoffice2402@gmail.com</a> with questions about access or membership.</p>"""),
    }
    title, body = content[path]
    return page(title, f'<section class="wrap section info-page policy"><h1>{escape(title)}</h1>{body}</section>')


def enquiry_page(kind, values=None, errors=None, success=False):
    values, errors = values or {}, errors or {}
    signup = kind == "signup"
    title = "Join the club" if signup else "Book a free demo"
    description = ("Request a membership. Staff will confirm the details and send your access key."
                   if signup else "Request a 10-minute walkthrough of club check-in and the member dashboard.")
    if success:
        return page(title, f"""<div class="wrap section portal"><section class="card">
<h1>Request received</h1><p>The club team will follow up using the contact details you shared.</p><p>Your request is pending staff review.</p>
<a class="button" href="/">Back to the club</a></section></div>""")
    controls = []
    for name, label, kind_input, maxlength, autocomplete in (
        ("name", "Your name", "text", 80, "name"),
        ("email", "Email address", "email", 120, "email"),
        ("phone", "Phone number (+91)", "tel", 20, "tel"),
        ("city", "City", "text", 80, "address-level2"),
        ("goal", "Training goal or what you?d like to see", "text", 180, "off"),
    ):
        invalid = ' aria-invalid="true"' if name in errors else ""
        required = "" if name == "goal" else " required"
        value = escape(values.get(name, ""))
        error = escape(errors.get(name, ""))
        controls.append(
            f'<label>{label}<input type="{kind_input}" name="{name}" value="{value}" maxlength="{maxlength}" '
            f'autocomplete="{autocomplete}" aria-describedby="error-{name}"{required}{invalid}></label>'
            f'<span class="field-error" id="error-{name}">{error}</span>'
        )
    return page(title, f"""
<section class="wrap section auth-layout"><div class="auth-photo"><span>{escape(GYM)}</span></div>
<div class="card auth-panel"><h1>{title}</h1><p>{description}</p>
{'<p class="notice arrive" data-tone="error" role="alert">Check the highlighted fields and try again.</p>' if errors else ''}
{fields('/' + kind)}{"".join(controls)}
<p>See the club?s <a href="/privacy">Privacy Policy</a> and <a href="/terms">Terms &amp; Conditions</a>.</p>
<button>{"Request membership" if signup else "Request my demo"}</button></form>
<p>Already a member? <a href="/member">Sign in</a></p></div></section>""")


def inbox_page(db):
    requests = db.execute("""
        SELECT id, kind, name, email, phone, city, goal, submitted FROM enquiries
        WHERE resolved = 0 ORDER BY id DESC
    """).fetchall()
    cards = []
    for ident, kind, name, email, phone, city, goal, submitted in requests:
        controls = '<button>Mark handled</button>'
        if kind == "signup":
            controls = """<label>Member code<input name="code" maxlength="20" required></label>
<label>Membership plan<input name="plan" maxlength="80" value="General membership" required></label>
<label>Valid through<input type="date" name="expires" required></label>
<label>Payment due date<input type="date" name="payment_due" required></label><button>Activate membership</button>"""
        cards.append(f"""<article class="card"><span class="badge feature-badge">{kind.title()}</span>
<h2>{escape(name)}</h2><p>{escape(email)} ? {escape(phone)}<br>{escape(city)} ? {escape(submitted[:10])}</p>
<p>{escape(goal)}</p>{fields('/staff/requests')}<input name="id" type="hidden" value="{ident}">{controls}</form></article>""")
    return page("Staff requests", f"""<section class="wrap section info-page"><a href="/desk">Back to front desk</a>
<h1>Requests</h1><p>{len(cards)} open</p><div class="grid">{"".join(cards) or '<p>No open requests.</p>'}</div></section>""")


def normalize_phone(value):
    digits = re.sub(r"[ ()+-]", "", value)
    if re.fullmatch(r"[6-9][0-9]{9}", digits):
        return "+91" + digits
    if re.fullmatch(r"91[6-9][0-9]{9}", digits):
        return "+" + digits
    return ""


def membership_form(row, error=""):
    code, name, expires, plan, due, paused, status = row
    notice = f'<p class="notice" data-tone="error" role="alert">{escape(error)}</p>' if error else ""
    return page("Manage membership", f"""
<section class="wrap section portal"><a href="/desk">Back to front desk</a>
<h1>Manage membership</h1><p>{escape(name)} ? {escape(code)} ? {escape(status)}</p>
<section class="card">{notice}{fields('/staff/membership')}<input type="hidden" name="code" value="{escape(code)}">
<label>Membership plan<input name="plan" value="{escape(plan)}" maxlength="80" required></label>
<label>Valid through<input type="date" name="expires" value="{escape(expires)}" required></label>
<label>Payment due date<input type="date" name="payment_due" value="{escape(due)}" required></label>
<p>After confirming payment, enter the new dates and choose Activate or reactivate.</p>
<div class="check-actions"><button name="action" value="save">Save changes</button>
<button name="action" value="activate">Activate or reactivate</button>
<button name="action" value="pause" class="quiet" formnovalidate>Deactivate</button></div></form></section></section>""")


def membership_block_reason(status):
    return {
        "Deactivated": "Staff deactivated your membership. Contact the front desk to restore access.",
        "Expired": "Your membership has expired. Contact the front desk to renew your membership.",
        "Payment overdue": "Your membership payment is overdue. Contact the front desk to confirm payment and restore access.",
    }.get(status, "")


def fields(action):
    return f'<form method="post" action="{action}"><input type="hidden" name="csrf" value="{CSRF}">'


def attendance_chart(db, heading, code=None):
    today = date.today()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    query = "SELECT day, count(*) FROM visits WHERE day BETWEEN ? AND ?"
    parameters = [days[0].isoformat(), today.isoformat()]
    if code is not None:
        query += " AND code = ?"
        parameters.append(code)
    counts = dict(db.execute(query + " GROUP BY day", parameters))
    peak = max(counts.values(), default=1)
    bars = []
    for day in days:
        count = counts.get(day.isoformat(), 0)
        height = max(2, round(count / peak * 64))
        bars.append(
            f'<li><span>{count}</span><svg viewBox="0 0 24 66" aria-hidden="true">'
            f'<rect x="2" y="{66 - height}" width="20" height="{height}" rx="3"/></svg>'
            f'<time datetime="{day.isoformat()}">{day:%a}<span class="sr-only"> {day:%d %b}</span></time></li>'
        )
    return f"""<section class="card activity" id="attendance-chart"><div class="record-heading">
<h2>{heading}</h2><p>{sum(counts.values())} visits ? last 7 days</p></div>
<ul class="chart" aria-label="Daily attendance counts">{"".join(bars)}</ul></section>"""


def hash_staff_password(password, salt=None):
    salt = salt if salt is not None else secrets.token_bytes(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    return f"{salt.hex()}:{value.hex()}"


def verify_staff_password(password, stored):
    if len(password) > 128:
        return False
    salt = bytes.fromhex(stored.split(":", 1)[0])
    return hmac.compare_digest(hash_staff_password(password, salt), stored)


def staff_team(db, error=""):
    accounts = db.execute("SELECT username, active FROM staff_accounts WHERE role = 'admin' ORDER BY username").fetchall()
    rows = []
    for username, active in accounts:
        name = escape(username)
        label, action = ("Disable", "disable") if active else ("Enable", "enable")
        rows.append(f"""<section class="card"><h2>{name}</h2><p>{'Active' if active else 'Disabled'}</p>
{fields('/staff/team')}<input type="hidden" name="username" value="{name}"><input type="hidden" name="action" value="{action}">
<button class="quiet">{label} account</button></form>
<details><summary>Reset password</summary>{fields('/staff/team')}<input type="hidden" name="username" value="{name}">
<input type="hidden" name="action" value="reset"><label>New password ({OWNER_MIN_LENGTH}?128 characters)
<input type="password" name="password" autocomplete="new-password" minlength="{OWNER_MIN_LENGTH}" maxlength="128" required></label>
<button>Reset password</button></form></details></section>""")
    notice = f'<p class="notice" data-tone="error" role="alert">{escape(error)}</p>' if error else ""
    return page("Staff accounts", f"""
<section class="wrap section info-page"><a href="/desk">Back to front desk</a><h1>Staff accounts</h1>
<p><strong>owner</strong> ? Super admin</p>{notice}
<div class="grid"><section class="card"><h2>Add an admin</h2>{fields('/staff/team')}
<input type="hidden" name="action" value="create">
<label>Username<input name="username" autocomplete="off" minlength="3" maxlength="32" required></label>
<p>Use 3 to 32 letters, numbers, dots, underscores or hyphens. Share credentials privately.</p>
<label>Password ({OWNER_MIN_LENGTH}?128 characters)
<input name="password" type="password" autocomplete="new-password" minlength="{OWNER_MIN_LENGTH}" maxlength="128" required></label>
<button>Create admin</button></form></section>{"".join(rows)}</div></section>""")


def staff_sign_in(message=""):
    return sign_in_page(
        "Staff sign-in", f"Use your staff username and password ({OWNER_MIN_LENGTH} characters minimum). The super admin signs in as owner.", "/staff/login",
        "Username", "username", "Password", message,
        '<a href="/member">Go to member sign-in</a>',
    )


def sign_in_page(title, description, action, label, field, password_label, message, alternate, value=""):
    notice = f'<p class="notice arrive" data-tone="error" role="alert">{escape(message)}</p>' if message else ""
    return page(title, f"""
<div class="wrap section auth-layout">
<div class="auth-photo"><span>{escape(GYM)}</span></div>
<section class="card auth-panel"><div class="icon-tile">{icon("users")}</div><h1>{title}</h1>
<p>{description}</p>{notice}{fields(action)}
<label>{label}<input name="{field}" required maxlength="120" autocomplete="username" value="{escape(value)}"></label>
<label>{password_label}<input name="key" type="password" required autocomplete="current-password" {'minlength="' + str(OWNER_MIN_LENGTH) + '"' if field == "username" else ""}></label>
<button type="button" class="quiet password-toggle" data-toggle-password hidden>Show {password_label.lower()}</button>
<button type="submit">Sign in</button></form><p>{alternate}</p><p><a href="/terms">Terms &amp; Conditions</a> ? <a href="/privacy">Privacy Policy</a></p></section></div>""")


def dashboard(db, message, severity, staff):
    today = date.today().isoformat()
    visits = db.execute("""
        SELECT name, visits.code, checked_at FROM visits
        JOIN members USING (code) ORDER BY day DESC, checked_at DESC LIMIT 100
    """).fetchall()
    today_count = db.execute("SELECT count(*) FROM visits WHERE day = ?", (today,)).fetchone()[0]
    members = db.execute("SELECT code, name, expires, status FROM membership_status ORDER BY name, code").fetchall()
    active = sum(status == "Active" for _, _, _, status in members)
    staff_role = "Super admin" if staff[1] == "super_admin" else "Admin"
    team_link = '<a href="/staff/team">Staff accounts</a>' if staff[1] == "super_admin" else ""
    pending = db.execute("SELECT count(*) FROM enquiries WHERE resolved = 0").fetchone()[0]
    visit_rows = "".join(
        f'<tr data-record><td>{escape(name)}</td><td>{escape(code)}</td><td>{escape(at[:10])}</td>'
        f'<td>{escape(at[11:16])}</td></tr>' for name, code, at in visits
    )
    member_rows = []
    for code, name, expires, status in members:
        member_rows.append(
            f'<tr data-record data-status="{status}"><td><strong>{escape(name)}</strong></td>'
            f'<td><code>{escape(code)}</code></td><td>{escape(expires)}</td>'
            f'<td><span class="badge {'active' if status == 'Active' else 'expired'}">{status}</span></td>'
            f'<td><button type="button" class="quiet" data-renew data-code="{escape(code)}" '
            f'data-name="{escape(name)}" data-expires="{escape(expires)}">Renew</button> '
            f'<a class="quiet account-link" href="/staff/membership?code={quote(code)}">Manage</a> '
            f'<a class="quiet account-link" href="/member-access?code={quote(code)}">Portal access</a></td></tr>'
        )
    notice = f'<p class="notice" data-tone="{severity}" role="status">{escape(message)}</p>' if message else ""
    return page("Staff workspace", f"""
<div class="wrap section desk">
<div class="desk-heading"><div><p class="eyebrow">STAFF WORKSPACE</p><h1>Front desk</h1></div>
<div class="staff-actions"><span>{escape(staff[0])} ? {staff_role}</span><time datetime="{today}">{date.today():%d %b %Y}</time>
{fields('/staff/logout')}<button type="submit" class="quiet">Sign out</button></form></div></div>
<nav class="dash-jumps" aria-label="Dashboard shortcuts"><a href="#attendance-chart">Activity</a><a href="/staff/requests">Requests ({pending} open)</a>{team_link}
<a href="#membership-editor">Add a member</a><a href="#members-panel">Members</a><a href="#visits-panel">Visit history</a></nav>
<div class="stats" id="stats">
<div>{icon('check')}<span>Check-ins today</span><strong>{today_count}</strong></div>
<div>{icon('users')}<span>Active memberships</span><strong>{active}</strong></div>
<div>{icon('clock')}<span>Inactive memberships</span><strong>{len(members) - active}</strong></div>
</div>{notice}
{attendance_chart(db, "Weekly gym attendance")}
<div class="grid desk-grid">
<section class="card check-card"><h2 class="icon-heading">{icon("check")} Record a visit</h2><p>Enter the member code to check them in.</p>{fields('/check-in')}
<label>Member code<input name="code" required maxlength="20" autocapitalize="characters" autocomplete="off" placeholder="e.g. HK-101" aria-describedby="check-error"></label>
<span class="field-error" id="check-error" data-error="code"></span>
<div class="check-actions"><button type="submit">Check in</button><button type="button" class="quiet" data-camera>Scan membership card</button></div>
<video class="scan-preview" playsinline muted hidden></video><p class="scan-status" role="status"></p><p class="feedback" tabindex="-1" role="status" aria-live="polite"></p></form></section>
<section class="card" id="membership-editor"><h2 class="icon-heading">{icon("calendar")} Add or renew a membership</h2>{fields('/members')}
<label>Member code<input name="code" required maxlength="20" autocapitalize="characters" autocomplete="off" placeholder="e.g. HK-101" aria-describedby="member-code-error"></label>
<span class="field-error" id="member-code-error" data-error="code"></span>
<label>Member name<input name="name" required maxlength="80" autocomplete="off" aria-describedby="member-name-error"></label>
<span class="field-error" id="member-name-error" data-error="name"></span>
<label>Valid through<input type="date" name="expires" required aria-describedby="member-date-error"></label>
<span class="field-error" id="member-date-error" data-error="expires"></span>
<button>Save membership</button><p class="feedback" tabindex="-1" role="status" aria-live="polite"></p></form></section>
</div>
<section class="card records" id="members-panel">
<div class="record-heading"><h2>Members</h2><div class="filters">
<label>Search members<input type="search" data-search placeholder="Name or code"></label>
<label>Status<select data-status-filter><option value="">All memberships</option><option>Active</option><option>Expired</option><option>Payment overdue</option><option>Deactivated</option></select></label>
</div></div>
<div class="scroll"><table><thead><tr><th>Member</th><th>Code</th><th>Valid through</th><th>Status</th><th><span class="sr-only">Action</span></th></tr></thead>
<tbody>{"".join(member_rows)}</tbody></table></div>
<p class="empty" data-empty data-default="Add your first member above." {"hidden" if members else ""}>Add your first member above.</p></section>
<section class="card records" id="visits-panel">
<div class="record-heading"><div><h2>Visit history</h2><p>Latest 100 visits</p></div>
<div class="filters"><label>Search visits<input type="search" data-search placeholder="Name, code or date"></label></div></div>
<div class="scroll"><table><thead><tr><th>Member</th><th>Code</th><th>Date</th><th>Time</th></tr></thead>
<tbody>{visit_rows}</tbody></table></div>
<p class="empty" data-empty data-default="No visits recorded yet." {"hidden" if visits else ""}>No visits recorded yet.</p></section>
</div>""")


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def member_sign_in(message="", code=""):
    return sign_in_page(
        "Member sign-in", "Use your email, phone or member code with your current access key. If it has expired, ask the front desk for a reset link.", "/member/login",
        "Email, phone or member code", "code", "Access key", message, '<a href="/signup">Request membership</a> ? <a href="/staff/login">Staff sign-in</a>', code,
    )


def cycle_end(today):
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    return next_month - timedelta(days=1)


def new_key_expiry():
    today = date.today()
    end = cycle_end(today)
    # A rotation during the reminder window covers the coming month.
    if (end - today).days <= 7:
        end = cycle_end(end + timedelta(days=1))
    return end.isoformat()


def rotate_member_key(db, code):
    key = secrets.token_urlsafe(18)
    db.execute("""
        INSERT INTO member_access (code, key_hash) VALUES (?, ?)
        ON CONFLICT(code) DO UPDATE SET key_hash = excluded.key_hash
    """, (code, digest(key)))
    db.execute("""
        INSERT INTO member_key_cycles VALUES (?, ?)
        ON CONFLICT(code) DO UPDATE SET valid_through = excluded.valid_through
    """, (code, new_key_expiry()))
    db.execute("DELETE FROM member_sessions WHERE code = ?", (code,))
    db.execute("DELETE FROM member_resets WHERE code = ?", (code,))
    return key


def key_confirmation(key, target, label):
    return f"""<p class="notice" data-tone="success" role="status">New key issued. Save it now.</p>
<label>Access key<input value="{escape(key)}" readonly spellcheck="false"></label>
<p>The key works through {new_key_expiry()}. It is displayed only here. Existing member sessions have been signed out.</p>
<a class="button" href="{target}">{label}</a>"""


def member_access(code, name, key=None, valid_through=None, reset=None):
    if key:
        content = key_confirmation(key, "/desk", "Back to front desk")
        content += '<p>Share the member code and key privately with the member.</p><a href="/staff/requests">Back to requests</a>'
    elif reset:
        content = f"""<label>One-time reset link<input value="/member/reset?token={escape(reset)}" data-reset-link readonly></label>
<p>Share this link privately. It expires in 30 minutes and can be used once. The existing key remains in effect until it expires or the member uses the link.</p>"""
    else:
        detail = (f"An access key already exists and is valid through {escape(valid_through)}. Only the member can see a new key after using the reset link."
                  if valid_through else "Generate the member?s first key and share it privately.")
        label = "Create one-time reset link" if valid_through else "Generate access key"
        content = f"""{fields('/member-access')}
<input type="hidden" name="code" value="{escape(code)}"><p>{detail}</p>
<button>{label}</button></form>"""
    return page("Manage member access", f"""
<div class="wrap section portal"><a href="/desk">Back to front desk</a><h1>Member access</h1>
<p>{escape(name)} ? {escape(code)}</p><section class="card">{content}</section></div>""")


def reset_page(token="", key=None):
    if key:
        content = key_confirmation(key, "/member", "Sign in with new key")
    elif token:
        content = f"""{fields('/member/reset')}<input type="hidden" name="token" value="{escape(token)}">
<p>Generate a new key for your membership. Save it before leaving the page.</p><button>Reset my access key</button></form>"""
    else:
        content = '<p>This link is invalid or has expired. Ask the front desk for a new one.</p>'
    return page("Reset member access", f'<div class="wrap section portal"><h1>Reset member access</h1><section class="card">{content}</section></div>')


# Code 39 uses nine alternating bars and spaces per character. A set bit marks a wide element.
CODE39 = dict(zip(
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-*",
    (0x034, 0x121, 0x061, 0x160, 0x031, 0x130, 0x070, 0x025, 0x124, 0x064,
     0x109, 0x049, 0x148, 0x019, 0x118, 0x058, 0x00D, 0x10C, 0x04C, 0x01C,
     0x103, 0x043, 0x142, 0x013, 0x112, 0x052, 0x007, 0x106, 0x046, 0x016,
     0x181, 0x0C1, 0x1C0, 0x091, 0x190, 0x0D0, 0x085, 0x094),
))


def member_barcode(code):
    x = 10
    bars = []
    for character in "*" + code + "*":
        pattern = CODE39[character]
        for index in range(9):
            width = 3 if pattern & (1 << (8 - index)) else 1
            if index % 2 == 0:
                bars.append(f'<rect x="{x}" y="6" width="{width}" height="42"/>')
            x += width
        x += 1
    return (
        f'<svg class="membership-barcode" viewBox="0 0 {x + 9} 54" role="img" '
        'aria-label="Scannable member code" xmlns="http://www.w3.org/2000/svg">'
        + "".join(bars) + "</svg>"
    )


def member_dashboard(db, code, name, expires, plan, payment_due, key_expiry):
    state = "Active" if expires >= date.today().isoformat() else "Expired"
    visits = db.execute(
        "SELECT day, checked_at FROM visits WHERE code = ? ORDER BY day DESC LIMIT 100", (code,)
    ).fetchall()
    count = db.execute("SELECT count(*) FROM visits WHERE code = ?", (code,)).fetchone()[0]
    days_left = (date.fromisoformat(key_expiry) - date.today()).days
    reminder = ('<p class="notice" data-tone="info" role="status">Your access key is due for renewal. Rotate it now to keep signing in next month.</p>'
                if days_left <= 7 else "")
    rows = "".join(f"<tr><td>{escape(day)}</td><td>{escape(at[11:16])}</td></tr>" for day, at in visits)
    history = f"<table><thead><tr><th>Date</th><th>Time</th></tr></thead><tbody>{rows}</tbody></table>"
    return page("My membership", f"""
<div class="wrap section portal member-portal">
<div class="desk-heading"><div><p class="eyebrow">MEMBER PORTAL</p><h1>Hi, {escape(name)}</h1></div>
{fields('/member/logout')}<button class="quiet">Sign out</button></form></div>
<div class="grid">
<section class="card"><h2>Membership card</h2><p>Show this card to the front desk.</p>
<div class="member-card">{member_barcode(code)}<strong>{escape(code)}</strong></div>
<p><span class="badge {state.lower()}">{state}</span> ? Valid through {escape(expires)}</p><p><strong>Plan</strong> {escape(plan)}<br><strong>Payment due</strong> {escape(payment_due)}</p></section>
<section class="card"><h2>My attendance</h2><p><strong>{count}</strong> total visits</p>
<p>{'Last visit: ' + escape(visits[0][0]) if visits else 'Your first visit will appear here.'}</p></section>
</div>
{attendance_chart(db, "My training activity", code)}
<section class="card records"><h2>Portal access key</h2><p>Valid through {escape(key_expiry)}.</p>{reminder}
<details><summary>Change my access key</summary><p>The app generates a new key. The previous key and active sessions will stop working immediately.</p>
{fields('/member/rotate')}<button>Generate new key</button></form></details></section>
<section class="card records"><h2>My visit history</h2>
{history if visits else '<p>No visits recorded yet.</p>'}</section>
</div>""")


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        if urlsplit(self.path).path == "/member/reset":
            self.log_message("%s /member/reset %s %s", self.command, str(code), str(size))
        else:
            super().log_request(code, size)

    def reply(self, content, kind="text/html", status=200, headers=()):
        data = content.encode("utf-8")
        self.send_payload(data, f"{kind}; charset=utf-8", status, headers)

    def send_payload(self, data, kind, status=200, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self'; frame-ancestors 'none'; form-action 'self'")
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def authorized(self, super_admin=False):
        token = self.session_token(STAFF_COOKIE)
        self.staff = None
        if token:
            with closing(self.database()) as db:
                self.staff = db.execute("""
                    SELECT username, role FROM staff_account_sessions JOIN staff_accounts USING (username)
                    WHERE token_hash = ? AND expires_at > ? AND active = 1
                """, (digest(token), int(time.time()))).fetchone()
        if self.staff:
            if super_admin and self.staff[1] != "super_admin":
                self.reply(page("Access restricted", '<section class="wrap section portal"><h1>Super admin only</h1><a href="/desk">Back to front desk</a></section>'), status=403)
                return False
            return True
        if self.headers.get("Accept") == "application/json":
            self.result(401, "Sign in to the staff workspace and try again.")
        else:
            self.reply("", status=303, headers=[("Location", "/staff/login")])
        return False

    def database(self):
        db = sqlite3.connect(self.server.db_path)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def session_token(self, name):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            entry = cookie.get(name)
            return entry.value if entry else ""
        except CookieError:
            return ""

    def session_cookie(self, name, path, token, max_age):
        secure = "; Secure" if self.server.secure else ""
        return (
            f"{name}={token}; Path={path}; Max-Age={max_age}; "
            f"HttpOnly; SameSite=Strict{secure}"
        )

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            self.reply(home())
        elif url.path in {"/about", "/privacy", "/terms"}:
            self.reply(info_page(url.path))
        elif url.path in {"/signup", "/demo"}:
            self.reply(enquiry_page(url.path[1:], success=url.query == "received"))
        elif url.path == "/staff/team":
            if self.authorized(super_admin=True):
                with closing(self.database()) as db:
                    self.reply(staff_team(db))
        elif url.path == "/staff/membership":
            if self.authorized():
                code = parse_qs(url.query).get("code", [""])[0]
                with closing(self.database()) as db:
                    row = db.execute("SELECT * FROM membership_status WHERE code = ?", (code,)).fetchone()
                if row:
                    self.reply(membership_form(row))
                else:
                    self.reply("Member not found.", "text/plain", 404)
        elif url.path == "/staff/requests":
            if self.authorized():
                with closing(self.database()) as db:
                    self.reply(inbox_page(db))
        elif url.path == "/features":
            self.reply(features_page())
        elif url.path == "/guide":
            self.reply(guide_page())
        elif url.path == "/staff/login":
            self.reply(staff_sign_in())
        elif url.path in ASSETS:
            filename, kind = ASSETS[url.path]
            self.send_payload((FRONTEND / filename).read_bytes(), kind)
        elif url.path == "/member/reset":
            token = parse_qs(url.query).get("token", [""])[0]
            with closing(self.database()) as db:
                valid = db.execute(
                    "SELECT 1 FROM member_resets WHERE token_hash = ? AND expires_at > ?",
                    (digest(token), int(time.time())),
                ).fetchone()
            self.reply(reset_page(token if valid else ""), status=200 if valid else 410)
        elif url.path == "/member":
            with closing(self.database()) as db:
                member = self.member_session(db)
                if member and member[6] != "Active":
                    self.reply(member_sign_in(membership_block_reason(member[6])), status=403)
                elif member and member[5] >= date.today().isoformat():
                    self.reply(member_dashboard(db, *member[:6]))
                else:
                    self.reply(member_sign_in())
        elif url.path == "/member-access":
            if self.authorized():
                code = parse_qs(url.query).get("code", [""])[0]
                with closing(self.database()) as db:
                    member = db.execute("""
                        SELECT name, valid_through FROM members LEFT JOIN member_key_cycles USING (code)
                        WHERE code = ?
                    """, (code,)).fetchone()
                if member:
                    self.reply(member_access(code, member[0], valid_through=member[1]))
                else:
                    self.reply("Member not found.", "text/plain", 404)
        elif url.path == "/desk":
            if self.authorized():
                query = parse_qs(url.query)
                message = query.get("message", [""])[0][:200]
                severity = "error" if query.get("severity") == ["error"] else "success"
                with closing(self.database()) as db:
                    self.reply(dashboard(db, message, severity, self.staff))
        else:
            self.reply("Page not found.", "text/plain", 404)

    def do_POST(self):
        path = urlsplit(self.path).path
        member_route = path in {"/member/login", "/member/logout", "/member/rotate", "/member/reset"}
        staff_login = path == "/staff/login"
        enquiry = path in {"/signup", "/demo"}
        if not (member_route or staff_login or enquiry) and path not in {"/members", "/check-in", "/member-access", "/staff/logout", "/staff/requests", "/staff/membership", "/staff/team"}:
            self.reply("Page not found.", "text/plain", 404)
            return
        if not (member_route or staff_login or enquiry) and not self.authorized(super_admin=path == "/staff/team"):
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError
            form = parse_qs(self.rfile.read(size).decode("utf-8"), max_num_fields=8)
        except ValueError:
            self.reply("Invalid form. Reopen the page and try again.", "text/plain", 400)
            return
        token = form.get("csrf", [""])[0].encode("utf-8")
        if not hmac.compare_digest(token, CSRF.encode()):
            if staff_login or path == "/staff/logout":
                self.reply(staff_sign_in("Refresh the page and try again."), status=403)
            elif member_route:
                self.reply(member_sign_in("Refresh the portal and try again."), status=403)
            else:
                self.result(403, "Refresh the front desk and try again.")
            return
        if enquiry:
            self.submit_enquiry(path[1:], form)
            return
        if path == "/staff/team":
            self.update_staff(form)
            return
        if path == "/staff/membership":
            self.update_membership(form)
            return
        if path == "/staff/requests":
            self.resolve_enquiry(form)
            return
        if staff_login or path == "/staff/logout":
            self.handle_staff_post(path, form)
            return
        code = form.get("code", [""])[0].strip().upper()
        if path in {"/member/rotate", "/member/reset"}:
            self.handle_key_change(path, form)
            return
        if member_route:
            self.handle_member_post(path, form.get("code", [""])[0].strip(), form)
            return
        if not re.fullmatch(CODE_PATTERN, code):
            self.result(422, "Enter 2 to 20 letters, numbers or hyphens.", "code")
            return
        if path == "/member-access":
            self.create_member_key(code)
            return
        try:
            with closing(self.database()) as db, db:
                result = save_member(db, code, form) if path == "/members" else check_in(db, code)
        except sqlite3.Error as error:
            self.log_error("Database request failed: %s", error)
            self.result(503, "The database is unavailable. Try again in a moment.")
            return
        self.result(*result)

    def submit_enquiry(self, kind, form):
        values = {name: form.get(name, [""])[0].strip() for name in ("name", "email", "phone", "city", "goal")}
        email = values["email"].lower()
        phone = normalize_phone(values["phone"])
        errors = {}
        if not 1 <= len(values["name"]) <= 80:
            errors["name"] = "Enter your name."
        if len(email) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            errors["email"] = "Enter a valid email address."
        if not phone:
            errors["phone"] = "Enter a valid Indian mobile number."
        if not 1 <= len(values["city"]) <= 80:
            errors["city"] = "Enter your city."
        if len(values["goal"]) > 180:
            errors["goal"] = "Keep this to 180 characters."
        if not errors:
            with closing(self.database()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                existing = db.execute(
                    "SELECT 1 FROM member_contacts WHERE email = ? OR phone = ?", (email, phone)
                ).fetchone() if kind == "signup" else None
                try:
                    if existing:
                        raise sqlite3.IntegrityError
                    db.execute("""
                        INSERT INTO enquiries (kind,name,email,phone,city,goal,submitted)
                        VALUES (?,?,?,?,?,?,?)
                    """, (kind, values["name"], email, phone, values["city"], values["goal"], datetime.now().isoformat()))
                except sqlite3.IntegrityError:
                    errors["email"] = "A membership or pending request already uses this email or phone."
        if errors:
            self.reply(enquiry_page(kind, values, errors), status=422)
        else:
            self.reply("", status=303, headers=[("Location", "/" + kind + "?received")])

    def update_membership(self, form):
        code = form.get("code", [""])[0]
        action = form.get("action", [""])[0]
        error = ""
        with closing(self.database()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM membership_status WHERE code = ?", (code,)).fetchone()
            if not row:
                self.reply("Member not found.", "text/plain", 404)
                return
            _, _, expires, plan, due, paused, status = row
            if action == "pause":
                paused = 1
            elif action in {"save", "activate"}:
                try:
                    plan, expires, due = self.membership_details(form)
                    if action == "save" and status != "Active":
                        paused = 1
                    if action == "activate":
                        paused = 0
                except ValueError:
                    error = "Enter a plan and current or future expiry and payment dates."
            else:
                error = "Choose an action and try again."
            if not error:
                db.execute("UPDATE members SET expires = ? WHERE code = ?", (expires, code))
                db.execute("""
                    INSERT INTO membership_settings VALUES (?, ?, ?, ?)
                    ON CONFLICT(code) DO UPDATE SET plan = excluded.plan, payment_due = excluded.payment_due,
                        paused = excluded.paused
                """, (code, plan, due, paused))
                if action == "activate" and status != "Active":
                    db.execute("DELETE FROM member_sessions WHERE code = ?", (code,))
        if error:
            self.reply(membership_form(row, error), status=422)
        else:
            self.reply("", status=303, headers=[("Location", "/desk?message=Membership%20updated")])

    def membership_details(self, form):
        plan = form.get("plan", [""])[0].strip()
        expires = date.fromisoformat(form.get("expires", [""])[0])
        due = date.fromisoformat(form.get("payment_due", [""])[0])
        if not 1 <= len(plan) <= 80 or min(expires, due) < date.today():
            raise ValueError
        return plan, expires.isoformat(), due.isoformat()

    def resolve_enquiry(self, form):
        ident = form.get("id", [""])[0]
        if not re.fullmatch(r"[0-9]{1,18}", ident):
            self.reply("Invalid request.", "text/plain", 400)
            return
        code = form.get("code", [""])[0].strip().upper()
        member = None
        key = None
        error = ""
        try:
            with closing(self.database()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    "SELECT kind,name,email,phone FROM enquiries WHERE id = ? AND resolved = 0", (ident,)
                ).fetchone()
                if row is None:
                    error = "This request has already been handled."
                elif row[0] == "signup":
                    plan, expires, due = self.membership_details(form)
                    if not re.fullmatch(CODE_PATTERN, code):
                        raise ValueError
                    db.execute("INSERT INTO members VALUES (?,?,?)", (code, row[1], expires))
                    db.execute("INSERT INTO membership_settings VALUES (?,?,?,0)", (code, plan, due))
                    db.execute("INSERT INTO member_contacts VALUES (?,?,?)", (code, row[2], row[3]))
                    key = rotate_member_key(db, code)
                    member = row[1]
                if row is not None:
                    db.execute("UPDATE enquiries SET resolved = 1 WHERE id = ?", (ident,))
        except ValueError:
            error = "Enter a valid member code, plan, and current or future expiry and payment dates."
        except sqlite3.IntegrityError:
            error = "That member code, email or phone is already in use."
        if error:
            self.reply(page("Request could not be handled", f'<div class="wrap section portal"><p class="notice" data-tone="error">{escape(error)}</p><p><a href="/staff/requests">Back to requests</a></p></div>'), status=409)
        elif member:
            self.reply(member_access(code, member, key))
        else:
            self.reply("", status=303, headers=[("Location", "/staff/requests")])

    def update_staff(self, form):
        action = form.get("action", [""])[0]
        username = form.get("username", [""])[0].strip().lower()
        password = form.get("password", [""])[0]
        error = ""
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,31}", username) or username == "owner":
            error = "Use a username of 3 to 32 letters, numbers, dots, underscores or hyphens. The owner account is reserved."
        elif action in {"create", "reset"} and not OWNER_MIN_LENGTH <= len(password) <= 128:
            error = f"Use a password of {OWNER_MIN_LENGTH} to 128 characters."
        elif action not in {"create", "reset", "disable", "enable"}:
            error = "Choose a staff account action."
        with closing(self.database()) as db:
            if not error:
                password_hash = hash_staff_password(password) if action in {"create", "reset"} else None
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    account = db.execute("SELECT role FROM staff_accounts WHERE username = ?", (username,)).fetchone()
                    if action == "create" and not account:
                        db.execute("INSERT INTO staff_accounts VALUES (?, ?, 'admin', 1)", (username, password_hash))
                    elif action != "create" and account and account[0] == "admin":
                        if action == "reset":
                            db.execute("UPDATE staff_accounts SET password_hash = ? WHERE username = ?", (password_hash, username))
                        else:
                            db.execute("UPDATE staff_accounts SET active = ? WHERE username = ?", (int(action == "enable"), username))
                        db.execute("DELETE FROM staff_account_sessions WHERE username = ?", (username,))
                    else:
                        error = "The username is already in use or the admin account cannot be found."
            if error:
                self.reply(staff_team(db, error), status=422)
            else:
                self.reply("", status=303, headers=[("Location", "/staff/team")])

    def handle_staff_post(self, path, form):
        previous = digest(self.session_token(STAFF_COOKIE))
        if path == "/staff/logout":
            with closing(self.database()) as db, db:
                db.execute("DELETE FROM staff_account_sessions WHERE token_hash = ?", (previous,))
            cookie = self.session_cookie(STAFF_COOKIE, "/", "", 0)
            target = "/staff/login"
        else:
            username = form.get("username", [""])[0].strip().lower()
            password = form.get("key", [""])[0]
            now = int(time.time())
            token = secrets.token_urlsafe(32)
            with closing(self.database()) as db:
                account = db.execute(
                    "SELECT password_hash FROM staff_accounts WHERE username = ? AND active = 1", (username,)
                ).fetchone()
                password_hash = account[0] if account else self.server.dummy_password_hash
                valid = verify_staff_password(password, password_hash) and account is not None
                if valid:
                    with db:
                        db.execute("DELETE FROM staff_account_sessions WHERE expires_at <= ? OR token_hash = ?", (now, previous))
                        saved = db.execute("""
                            INSERT INTO staff_account_sessions
                            SELECT ?, username, ? FROM staff_accounts
                            WHERE username = ? AND password_hash = ? AND active = 1
                        """, (digest(token), now + SESSION_SECONDS, username, password_hash))
                        valid = saved.rowcount == 1
            if not valid:
                self.reply(staff_sign_in("The username or password is incorrect, or the account is disabled."), status=401)
                return
            cookie = self.session_cookie(STAFF_COOKIE, "/", token, SESSION_SECONDS)
            target = "/desk"
        self.reply("", status=303, headers=[("Location", target), ("Set-Cookie", cookie)])

    def member_session(self, db):
        return db.execute("""
            SELECT membership_status.code, name, expires, plan, payment_due, valid_through, status FROM membership_status
            JOIN member_sessions USING (code) JOIN member_key_cycles USING (code)
            WHERE token_hash = ? AND expires_at > ?
        """, (digest(self.session_token(MEMBER_COOKIE)), int(time.time()))).fetchone()

    def handle_key_change(self, path, form):
        with closing(self.database()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if path == "/member/reset":
                token = form.get("token", [""])[0]
                row = db.execute(
                    "SELECT code FROM member_resets WHERE token_hash = ? AND expires_at > ?",
                    (digest(token), int(time.time())),
                ).fetchone()
            else:
                row = self.member_session(db)
                if row and (row[6] != "Active" or row[5] < date.today().isoformat()):
                    row = None
            key = rotate_member_key(db, row[0]) if row else None
        if not key:
            if path == "/member/reset":
                self.reply(reset_page(), status=410)
            else:
                self.reply(member_sign_in("Sign in again or contact staff for a reset link."), status=401)
            return
        self.reply(reset_page(key=key), headers=[
            ("Set-Cookie", self.session_cookie(MEMBER_COOKIE, "/member", "", 0))
        ])

    def create_member_key(self, code):
        with closing(self.database()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            member = db.execute("""
                SELECT name, valid_through FROM members LEFT JOIN member_key_cycles USING (code)
                WHERE code = ?
            """, (code,)).fetchone()
            if member:
                if member[1]:
                    token = secrets.token_urlsafe(32)
                    db.execute("""
                        INSERT INTO member_resets VALUES (?, ?, ?)
                        ON CONFLICT(code) DO UPDATE SET token_hash = excluded.token_hash,
                            expires_at = excluded.expires_at
                    """, (code, digest(token), int(time.time()) + RESET_SECONDS))
                    content = member_access(code, member[0], reset=token)
                else:
                    content = member_access(code, member[0], key=rotate_member_key(db, code))
        if member:
            self.reply(content)
        else:
            self.reply("Member not found.", "text/plain", 404)

    def handle_member_post(self, path, code, form):
        if path == "/member/logout":
            with closing(self.database()) as db, db:
                db.execute("DELETE FROM member_sessions WHERE token_hash = ?", (digest(self.session_token(MEMBER_COOKIE)),))
            cookie = self.session_cookie(MEMBER_COOKIE, "/member", "", 0)
        else:
            key = form.get("key", [""])[0]
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            with closing(self.database()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                candidates = db.execute("""
                    SELECT member_access.code, key_hash, valid_through, status FROM member_access
                    JOIN member_key_cycles USING (code) JOIN membership_status USING (code) LEFT JOIN member_contacts USING (code)
                    WHERE member_access.code = ? OR email = ? OR phone = ?
                """, (code.upper(), code.lower(), normalize_phone(code))).fetchall()
                key_hash = digest(key)
                access = next((row for row in candidates if hmac.compare_digest(row[1], key_hash)), None)
                expired = access and access[2] < date.today().isoformat()
                blocked = membership_block_reason(access[3]) if access else ""
                if access and not expired and not blocked:
                    db.execute("DELETE FROM member_sessions WHERE expires_at <= ?", (now,))
                    db.execute("DELETE FROM member_sessions WHERE token_hash = ?", (digest(self.session_token(MEMBER_COOKIE)),))
                    db.execute("INSERT INTO member_sessions VALUES (?, ?, ?)",
                               (digest(token), access[0], now + SESSION_SECONDS))
            if blocked:
                self.reply(member_sign_in(blocked, code[:120]), status=403)
                return
            if expired:
                self.reply(member_sign_in("Your access key expired. Ask the front desk for a reset link.", code[:120]), status=403)
                return
            if not access:
                self.reply(member_sign_in("The sign-in details are incorrect.", code[:120]), status=401)
                return
            cookie = self.session_cookie(MEMBER_COOKIE, "/member", token, SESSION_SECONDS)
        self.reply("", status=303, headers=[("Location", "/member"), ("Set-Cookie", cookie)])

    def result(self, status, message, field=None):
        if self.headers.get("Accept") == "application/json":
            self.reply(json.dumps({"message": message, "field": field}), "application/json", status)
            return
        severity = "success" if status < 400 else "error"
        location = "/desk?severity=" + severity + "&message=" + quote(message)
        self.reply("", status=303, headers=[("Location", location)])


def save_member(db, code, form):
    name = form.get("name", [""])[0].strip()
    if not 1 <= len(name) <= 80:
        return 422, "Enter a member name up to 80 characters.", "name"
    try:
        expires = date.fromisoformat(form.get("expires", [""])[0]).isoformat()
    except ValueError:
        return 422, "Enter a valid membership expiry date.", "expires"
    current = db.execute("SELECT status FROM membership_status WHERE code = ?", (code,)).fetchone()
    result = db.execute("""
        INSERT INTO members VALUES (?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET expires = excluded.expires
        WHERE members.name = excluded.name COLLATE NOCASE
    """, (code, name, expires))
    if not result.rowcount:
        return 409, "That code belongs to another member. Enter the original name or choose a new code.", "code"
    if current and current[0] != "Active":
        db.execute("""
            INSERT INTO membership_settings (code, plan, payment_due, paused)
            VALUES (?, 'General membership', ?, 1)
            ON CONFLICT(code) DO UPDATE SET paused = 1
        """, (code, expires))
    return 200, f"Membership saved for {name}."


def check_in(db, code):
    now = datetime.now()
    day = now.date().isoformat()
    result = db.execute("""
        INSERT INTO visits (code, day, checked_at)
        SELECT code, ?, ? FROM membership_status WHERE code = ? AND status = 'Active'
        ON CONFLICT(code, day) DO NOTHING
    """, (day, now.isoformat(), code))
    member = db.execute("SELECT name, status FROM membership_status WHERE code = ?", (code,)).fetchone()
    if member is None:
        return 404, "Member code not found. Check the code or add the member first.", "code"
    if result.rowcount:
        return 200, f"Checked in {member[0]}."
    if member[1] != "Active":
        return 409, membership_block_reason(member[1]), "code"
    return 409, f"{member[0]} already checked in today.", "code"


def main():
    parser = argparse.ArgumentParser(description="Run the gym prototype on your computer.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / "gym.sqlite3")
    parser.add_argument("--tls-cert", type=Path, help="Trusted HTTPS certificate in PEM format")
    parser.add_argument("--tls-key", type=Path, help="Private key for the HTTPS certificate")
    parser.add_argument("--reset-owner-password", action="store_true", help="Reset the stored owner password and exit")
    options = parser.parse_args()
    if bool(options.tls_cert) != bool(options.tls_key):
        parser.error("Provide both --tls-cert and --tls-key to enable HTTPS.")
    context = None
    if options.tls_cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(options.tls_cert, options.tls_key)
    with closing(sqlite3.connect(options.db)) as db:
        db.executescript(SCHEMA)
        owner = db.execute("SELECT 1 FROM staff_accounts WHERE username = 'owner'").fetchone()
        if not owner or options.reset_owner_password:
            password = os.environ.get("GYM_OWNER_PASSWORD") or getpass.getpass(
                f"Set the super admin password for owner ({OWNER_MIN_LENGTH} to 128 characters): "
            )
            if not OWNER_MIN_LENGTH <= len(password) <= 128:
                parser.error(f"Use a staff password of {OWNER_MIN_LENGTH} to 128 characters.")
            password_hash = hash_staff_password(password)
            with db:
                if options.reset_owner_password:
                    db.execute("""
                        INSERT INTO staff_accounts VALUES ('owner', ?, 'super_admin', 1)
                        ON CONFLICT(username) DO UPDATE SET password_hash = excluded.password_hash
                    """, (password_hash,))
                    db.execute("DELETE FROM staff_account_sessions WHERE username = 'owner'")
                else:
                    db.execute("INSERT OR IGNORE INTO staff_accounts VALUES ('owner', ?, 'super_admin', 1)", (password_hash,))
        if options.reset_owner_password:
            print("Super admin password updated.")
            return
        with db:
            db.execute("""
                INSERT OR IGNORE INTO member_key_cycles (code, valid_through)
                SELECT code, ? FROM member_access
            """, (cycle_end(date.today()).isoformat(),))
    with ThreadingHTTPServer((options.host, options.port), Handler) as server:
        server.secure = context is not None
        if context:
            server.socket = context.wrap_socket(server.socket, server_side=True)
        scheme = "https" if context else "http"
        server.dummy_password_hash = hash_staff_password(secrets.token_urlsafe(24))
        server.db_path = options.db
        print(f"Gym site listening on {scheme}://{options.host}:{options.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

