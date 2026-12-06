import argparse
import base64
import binascii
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
from datetime import date, datetime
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
SESSION_SECONDS = 8 * 60 * 60
CODE_PATTERN = r"[A-Z0-9-]{2,20}"
SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS member_access (
    code TEXT PRIMARY KEY REFERENCES members(code),
    key_hash TEXT NOT NULL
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
<nav class="nav-actions" aria-label="Account"><a class="nav-link" href="/member">Member portal</a><a class="nav-link" href="/desk">Staff</a></nav>
</div></header><main>{content}</main>
<footer class="wrap site-footer"><span>{escape(GYM)}</span><a href="/desk">Staff workspace</a></footer></body></html>"""


def home():
    contact = os.environ.get("GYM_WHATSAPP", "")
    action = ('<a class="button" href="https://wa.me/' + contact + '">Ask about membership</a>'
              if re.fullmatch(r"[1-9][0-9]{7,14}", contact)
              else '<a class="button" href="#membership">Explore membership</a>')
    return page("Training and membership", f"""
<section class="hero"><div class="hero-glow" aria-hidden="true"></div><div class="wrap hero-copy">
<p class="eyebrow hero-label">{icon("bolt")}{escape(GYM)}</p>
<h1>Show up.<br><em>Get stronger.</em></h1>
<p>Build strength one session at a time.</p>{action}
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
</section>""")


def fields(action):
    return f'<form method="post" action="{action}"><input type="hidden" name="csrf" value="{CSRF}">'


def dashboard(db, message, severity):
    today = date.today().isoformat()
    visits = db.execute("""
        SELECT name, visits.code, checked_at FROM visits
        JOIN members USING (code) ORDER BY day DESC, checked_at DESC LIMIT 100
    """).fetchall()
    today_count = db.execute("SELECT count(*) FROM visits WHERE day = ?", (today,)).fetchone()[0]
    members = db.execute("SELECT code, name, expires FROM members ORDER BY name, code").fetchall()
    active = sum(expires >= today for _, _, expires in members)
    visit_rows = "".join(
        f'<tr data-record><td>{escape(name)}</td><td>{escape(code)}</td><td>{escape(at[:10])}</td>'
        f'<td>{escape(at[11:16])}</td></tr>' for name, code, at in visits
    )
    member_rows = []
    for code, name, expires in members:
        status = "Active" if expires >= today else "Expired"
        member_rows.append(
            f'<tr data-record data-status="{status}"><td><strong>{escape(name)}</strong></td>'
            f'<td><code>{escape(code)}</code></td><td>{escape(expires)}</td>'
            f'<td><span class="badge {status.lower()}">{status}</span></td>'
            f'<td><button type="button" class="quiet" data-renew data-code="{escape(code)}" '
            f'data-name="{escape(name)}" data-expires="{escape(expires)}">Renew</button> '
            f'<a class="quiet account-link" href="/member-access?code={quote(code)}">Portal access</a></td></tr>'
        )
    notice = f'<p class="notice" data-tone="{severity}" role="status">{escape(message)}</p>' if message else ""
    return page("Staff workspace", f"""
<div class="wrap section desk">
<div class="desk-heading"><div><p class="eyebrow">STAFF WORKSPACE</p><h1>Front desk</h1></div>
<time datetime="{today}">{date.today():%d %b %Y}</time></div>
<div class="stats" id="stats">
<div>{icon('check')}<span>Check-ins today</span><strong>{today_count}</strong></div>
<div>{icon('users')}<span>Active memberships</span><strong>{active}</strong></div>
<div>{icon('clock')}<span>Expired memberships</span><strong>{len(members) - active}</strong></div>
</div>{notice}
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
<label>Status<select data-status-filter><option value="">All memberships</option><option>Active</option><option>Expired</option></select></label>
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
    notice = f'<p class="notice" data-tone="error" role="alert">{escape(message)}</p>' if message else ""
    return page("Member sign-in", f"""
<div class="wrap section portal"><h1>Member sign-in</h1>
<p>Use the member code and access key provided by the front desk.</p>
{notice}<section class="card">{fields('/member/login')}
<label>Member code<input name="code" required maxlength="20" autocomplete="username" autocapitalize="characters" value="{escape(code)}"></label>
<label>Access key<input name="key" type="password" required maxlength="80" autocomplete="current-password"></label>
<button>Sign in</button></form></section></div>""")


def member_access(code, name, key=None):
    if key is None:
        content = f"""{fields('/member-access')}
<input type="hidden" name="code" value="{escape(code)}">
<p>Generate a key for this member. Generating a new key signs out their existing sessions.</p>
<button>Generate access key</button></form>"""
    else:
        content = f"""<p class="notice" data-tone="success" role="status">Access key created.</p>
<label>Access key<input value="{escape(key)}" readonly spellcheck="false"></label>
<p>Share the key privately with the member. This page displays it once.</p>"""
    return page("Manage member access", f"""
<div class="wrap section portal"><a href="/desk">Back to front desk</a><h1>Member access</h1>
<p>{escape(name)} ? {escape(code)}</p><section class="card">{content}</section></div>""")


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


def member_dashboard(db, code, name, expires):
    state = "Active" if expires >= date.today().isoformat() else "Expired"
    visits = db.execute(
        "SELECT day, checked_at FROM visits WHERE code = ? ORDER BY day DESC LIMIT 100", (code,)
    ).fetchall()
    count = db.execute("SELECT count(*) FROM visits WHERE code = ?", (code,)).fetchone()[0]
    rows = "".join(f"<tr><td>{escape(day)}</td><td>{escape(at[11:16])}</td></tr>" for day, at in visits)
    history = f"<table><thead><tr><th>Date</th><th>Time</th></tr></thead><tbody>{rows}</tbody></table>"
    return page("My membership", f"""
<div class="wrap section portal member-portal">
<div class="desk-heading"><div><p class="eyebrow">MEMBER PORTAL</p><h1>Hi, {escape(name)}</h1></div>
{fields('/member/logout')}<button class="quiet">Sign out</button></form></div>
<div class="grid">
<section class="card"><h2>Membership card</h2><p>Show this card to the front desk.</p>
<div class="member-card">{member_barcode(code)}<strong>{escape(code)}</strong></div>
<p><span class="badge {state.lower()}">{state}</span> ? Valid through {escape(expires)}</p></section>
<section class="card"><h2>My attendance</h2><p><strong>{count}</strong> total visits</p>
<p>{'Last visit: ' + escape(visits[0][0]) if visits else 'Your first visit will appear here.'}</p></section>
</div>
<section class="card records"><h2>My visit history</h2>
{history if visits else '<p>No visits recorded yet.</p>'}</section>
</div>""")


class Handler(BaseHTTPRequestHandler):
    def reply(self, content, kind="text/html", status=200, headers=()):
        data = content.encode("utf-8")
        self.send_payload(data, f"{kind}; charset=utf-8", status, headers)

    def send_payload(self, data, kind, status=200, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self'; frame-ancestors 'none'; form-action 'self'")
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        try:
            scheme, value = self.headers.get("Authorization", "").split(" ", 1)
            credentials = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error):
            scheme, credentials = "", b""
        if scheme.lower() == "basic" and hmac.compare_digest(credentials, self.server.credentials):
            return True
        self.reply("Sign in with username owner and the startup password.", "text/plain", 401,
                   [("WWW-Authenticate", 'Basic realm="Gym front desk", charset="UTF-8"')])
        return False

    def database(self):
        db = sqlite3.connect(self.server.db_path)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def member_session_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            entry = cookie.get(MEMBER_COOKIE)
            return entry.value if entry else ""
        except CookieError:
            return ""

    def member_cookie(self, token, max_age):
        secure = "; Secure" if self.server.secure else ""
        return (
            f"{MEMBER_COOKIE}={token}; Path=/member; Max-Age={max_age}; "
            f"HttpOnly; SameSite=Strict{secure}"
        )

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            self.reply(home())
        elif url.path in ASSETS:
            filename, kind = ASSETS[url.path]
            self.send_payload((FRONTEND / filename).read_bytes(), kind)
        elif url.path == "/member":
            with closing(self.database()) as db:
                member = db.execute("""
                    SELECT members.code, name, expires FROM members
                    JOIN member_sessions USING (code)
                    WHERE token_hash = ? AND expires_at > ?
                """, (digest(self.member_session_token()), int(time.time()))).fetchone()
                self.reply(member_dashboard(db, *member) if member else member_sign_in())
        elif url.path == "/member-access":
            if self.authorized():
                code = parse_qs(url.query).get("code", [""])[0]
                with closing(self.database()) as db:
                    member = db.execute("SELECT name FROM members WHERE code = ?", (code,)).fetchone()
                if member:
                    self.reply(member_access(code, member[0]))
                else:
                    self.reply("Member not found.", "text/plain", 404)
        elif url.path == "/desk":
            if self.authorized():
                query = parse_qs(url.query)
                message = query.get("message", [""])[0][:200]
                severity = "error" if query.get("severity") == ["error"] else "success"
                with closing(self.database()) as db:
                    self.reply(dashboard(db, message, severity))
        else:
            self.reply("Page not found.", "text/plain", 404)

    def do_POST(self):
        path = urlsplit(self.path).path
        member_route = path in {"/member/login", "/member/logout"}
        if not member_route and path not in {"/members", "/check-in", "/member-access"}:
            self.reply("Page not found.", "text/plain", 404)
            return
        if not member_route and not self.authorized():
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError
            form = parse_qs(self.rfile.read(size).decode("utf-8"), max_num_fields=6)
        except ValueError:
            self.reply("Invalid form. Reopen the page and try again.", "text/plain", 400)
            return
        token = form.get("csrf", [""])[0].encode("utf-8")
        if not hmac.compare_digest(token, CSRF.encode()):
            if member_route:
                self.reply(member_sign_in("Refresh the portal and try again."), status=403)
            else:
                self.result(403, "Refresh the front desk and try again.")
            return
        code = form.get("code", [""])[0].strip().upper()
        if member_route:
            self.handle_member_post(path, code, form)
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

    def create_member_key(self, code):
        key = secrets.token_urlsafe(18)
        with closing(self.database()) as db, db:
            # Acquire the write lock before changing credentials and invalidating sessions.
            db.execute("BEGIN IMMEDIATE")
            member = db.execute("SELECT name FROM members WHERE code = ?", (code,)).fetchone()
            if member:
                db.execute("""
                    INSERT INTO member_access VALUES (?, ?)
                    ON CONFLICT(code) DO UPDATE SET key_hash = excluded.key_hash
                """, (code, digest(key)))
                db.execute("DELETE FROM member_sessions WHERE code = ?", (code,))
        if member:
            self.reply(member_access(code, member[0], key))
        else:
            self.reply("Member not found.", "text/plain", 404)

    def handle_member_post(self, path, code, form):
        if path == "/member/logout":
            with closing(self.database()) as db, db:
                db.execute("DELETE FROM member_sessions WHERE token_hash = ?", (digest(self.member_session_token()),))
            cookie = self.member_cookie("", 0)
        else:
            key = form.get("key", [""])[0]
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            with closing(self.database()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                access = db.execute("SELECT key_hash FROM member_access WHERE code = ?", (code,)).fetchone()
                valid = hmac.compare_digest(access[0] if access else "0" * 64, digest(key))
                if valid:
                    db.execute("DELETE FROM member_sessions WHERE expires_at <= ?", (now,))
                    db.execute("DELETE FROM member_sessions WHERE token_hash = ?", (digest(self.member_session_token()),))
                    db.execute("INSERT INTO member_sessions VALUES (?, ?, ?)",
                               (digest(token), code, now + SESSION_SECONDS))
            if not valid:
                self.reply(member_sign_in("The member code or access key is incorrect.", code[:20]), status=401)
                return
            cookie = self.member_cookie(token, SESSION_SECONDS)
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
    result = db.execute("""
        INSERT INTO members VALUES (?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET expires = excluded.expires
        WHERE members.name = excluded.name COLLATE NOCASE
    """, (code, name, expires))
    if not result.rowcount:
        return 409, "That code belongs to another member. Enter the original name or choose a new code.", "code"
    return 200, f"Membership saved for {name}."


def check_in(db, code):
    now = datetime.now()
    day = now.date().isoformat()
    result = db.execute("""
        INSERT INTO visits (code, day, checked_at)
        SELECT code, ?, ? FROM members WHERE code = ? AND expires >= ?
        ON CONFLICT(code, day) DO NOTHING
    """, (day, now.isoformat(), code, day))
    member = db.execute("SELECT name, expires FROM members WHERE code = ?", (code,)).fetchone()
    if member is None:
        return 404, "Member code not found. Check the code or add the member first.", "code"
    if result.rowcount:
        return 200, f"Checked in {member[0]}."
    if member[1] < day:
        return 409, f"Membership expired for {member[0]}. Renew it before checking in.", "code"
    return 409, f"{member[0]} already checked in today.", "code"


def main():
    parser = argparse.ArgumentParser(description="Run the gym prototype on your computer.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / "gym.sqlite3")
    parser.add_argument("--tls-cert", type=Path, help="Trusted HTTPS certificate in PEM format")
    parser.add_argument("--tls-key", type=Path, help="Private key for the HTTPS certificate")
    options = parser.parse_args()
    if bool(options.tls_cert) != bool(options.tls_key):
        parser.error("Provide both --tls-cert and --tls-key to enable HTTPS.")
    context = None
    if options.tls_cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(options.tls_cert, options.tls_key)
    password = os.environ.get("GYM_OWNER_PASSWORD") or getpass.getpass("Set the front-desk password: ")
    if len(password) < 12:
        parser.error("Use a front-desk password of at least 12 characters.")
    with closing(sqlite3.connect(options.db)) as db:
        db.executescript(SCHEMA)
    with ThreadingHTTPServer((options.host, options.port), Handler) as server:
        server.secure = context is not None
        if context:
            server.socket = context.wrap_socket(server.socket, server_side=True)
        scheme = "https" if context else "http"
        server.credentials = f"owner:{password}".encode("utf-8")
        server.db_path = options.db
        print(f"Gym site listening on {scheme}://{options.host}:{options.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

