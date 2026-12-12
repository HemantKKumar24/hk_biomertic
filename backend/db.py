import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "gym.sqlite3"
OWNER_MIN_LENGTH = 12
CODE_PATTERN = re.compile(r"[A-Z0-9-]{2,20}")
SLUG_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{1,40}")
USERNAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
ENQUIRY_STAGES = ("new", "trial", "followup", "converted", "archived")
PAYMENT_METHODS = ("UPI", "Cash", "Card", "Bank transfer")
PAYMENT_STATUSES = ("confirmed", "pending", "refunded")
PAYMENT_KINDS = ("membership", "renewal", "other")
BILLING_PERIODS = ("monthly", "quarterly", "yearly", "custom")
WORKOUT_FEELINGS = ("Strong", "Steady", "Tough", "PR Day")
SUPPORTED_MESSAGE_CHANNELS = ("in_app",)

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
    resolved INTEGER NOT NULL DEFAULT 0,
    stage TEXT NOT NULL DEFAULT 'new',
    trial_date TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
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
CREATE TABLE IF NOT EXISTS plans (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price REAL NOT NULL CHECK (price >= 0),
    billing_period TEXT NOT NULL DEFAULT 'monthly',
    duration_days INTEGER NOT NULL DEFAULT 30 CHECK (duration_days BETWEEN 1 AND 3650),
    benefits_json TEXT NOT NULL DEFAULT '[]',
    popular INTEGER NOT NULL DEFAULT 0 CHECK (popular IN (0, 1)),
    available INTEGER NOT NULL DEFAULT 1 CHECK (available IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS membership_settings (
    code TEXT PRIMARY KEY REFERENCES members(code),
    plan TEXT NOT NULL,
    payment_due TEXT NOT NULL,
    paused INTEGER NOT NULL CHECK (paused IN (0, 1)),
    start_date TEXT NOT NULL DEFAULT '',
    purchased_price REAL NOT NULL DEFAULT 0,
    plan_slug TEXT NOT NULL DEFAULT ''
);
CREATE VIEW IF NOT EXISTS membership_status AS
SELECT members.code, name, expires,
       COALESCE(plan, 'General membership') AS plan,
       COALESCE(payment_due, expires) AS payment_due,
       COALESCE(paused, 0) AS paused,
       COALESCE(start_date, '') AS start_date,
       COALESCE(purchased_price, 0) AS purchased_price,
       COALESCE(plan_slug, '') AS plan_slug,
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
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL REFERENCES members(code),
    amount REAL NOT NULL CHECK (amount > 0),
    method TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    paid_at TEXT NOT NULL,
    recorded_by TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'pending', 'refunded')),
    reference TEXT NOT NULL DEFAULT '',
    idempotency_key TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'membership',
    plan_name TEXT NOT NULL DEFAULT '',
    plan_price_snapshot REAL NOT NULL DEFAULT 0,
    refunded_amount REAL NOT NULL DEFAULT 0,
    refund_reason TEXT NOT NULL DEFAULT '',
    refunded_at TEXT NOT NULL DEFAULT '',
    refunded_by TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS member_goals (
    code TEXT PRIMARY KEY REFERENCES members(code),
    weekly_target INTEGER NOT NULL DEFAULT 4 CHECK (weekly_target BETWEEN 1 AND 7),
    focus TEXT NOT NULL DEFAULT 'Strength & Conditioning',
    fitness_goal TEXT NOT NULL DEFAULT '',
    emergency_contact TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS workout_logs (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL REFERENCES members(code),
    day TEXT NOT NULL,
    title TEXT NOT NULL,
    exercises TEXT NOT NULL,
    duration_min INTEGER NOT NULL DEFAULT 45 CHECK (duration_min BETWEEN 5 AND 300),
    feeling TEXT NOT NULL DEFAULT 'Strong',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gym_classes (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    coach TEXT NOT NULL,
    day_of_week TEXT NOT NULL,
    start_time TEXT NOT NULL,
    duration_min INTEGER NOT NULL DEFAULT 60,
    capacity INTEGER NOT NULL DEFAULT 15,
    level TEXT NOT NULL DEFAULT 'All levels',
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);
CREATE TABLE IF NOT EXISTS class_bookings (
    id INTEGER PRIMARY KEY,
    class_id INTEGER NOT NULL REFERENCES gym_classes(id),
    code TEXT NOT NULL REFERENCES members(code),
    session_date TEXT NOT NULL,
    booked_at TEXT NOT NULL,
    UNIQUE(class_id, code, session_date)
);
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    audience TEXT NOT NULL DEFAULT 'all' CHECK (audience IN ('all', 'active', 'expiring')),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);
CREATE TABLE IF NOT EXISTS member_messages (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL REFERENCES members(code),
    kind TEXT NOT NULL DEFAULT 'reminder' CHECK (kind IN ('reminder', 'announcement', 'system')),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'in_app',
    read_at TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS portal_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

DEFAULT_CLASSES = (
    ("Morning Cardio", "Coach Rahemathkhan", "Mon – Sat", "06:00", 60, 30, "All levels"),
    ("Strength Training", "Coach Rahemathkhan", "Mon – Sat", "07:00", 60, 20, "Intermediate"),
    ("Yoga & Flexibility", "Coach Surendar", "Mon – Sat", "18:00", 60, 25, "All levels"),
    ("HIIT Training", "Coach Rahemathkhan", "Mon – Sat", "19:00", 60, 25, "High intensity"),
)

DEFAULT_PLANS = (
    (
        "basic",
        "Basic",
        "Entry gym floor membership for regular strength and cardio training.",
        1999.0,
        "monthly",
        30,
        [
            "Gym floor access during club hours",
            "Strength & cardio equipment usage",
            "Locker facility",
            "Monthly fitness check-in",
        ],
        0,
        1,
        1,
    ),
    (
        "silver",
        "Silver",
        "Balanced membership with coached check-ins and nutrition guidance.",
        2999.0,
        "monthly",
        30,
        [
            "Everything in Basic",
            "2 Personal trainer check-ins / month",
            "Nutrition guidance",
            "Progress tracking & body check-ins",
            "Priority group class booking",
        ],
        1,
        1,
        2,
    ),
    (
        "gold",
        "Gold",
        "High-touch coaching plan with custom meal plans and recovery support.",
        4999.0,
        "monthly",
        30,
        [
            "Everything in Silver",
            "Expanded personal training support",
            "Custom meal planning",
            "Recovery & mobility sessions",
        ],
        0,
        1,
        3,
    ),
    (
        "platinum",
        "Platinum",
        "Full-commitment transformation coaching with dedicated trainer oversight.",
        7999.0,
        "monthly",
        30,
        [
            "Everything in Gold",
            "Dedicated personal trainer",
            "Nutritionist consultations",
            "Physiotherapy & movement screening",
        ],
        0,
        1,
        4,
    ),
)


def get_db_path() -> Path:
    configured = os.environ.get("GYM_DB_PATH")
    return Path(configured) if configured else DEFAULT_DB


@contextmanager
def open_db(db_path: Path | None = None):
    target = db_path or get_db_path()
    db = sqlite3.connect(target)
    db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
    finally:
        db.close()


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_staff_password(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else secrets.token_bytes(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    return f"{salt.hex()}:{value.hex()}"


def verify_staff_password(password: str, stored: str) -> bool:
    if len(password) > 128:
        return False
    salt = bytes.fromhex(stored.split(":", 1)[0])
    return hmac.compare_digest(hash_staff_password(password, salt), stored)


def normalize_phone(value: str) -> str:
    digits = re.sub(r"[ ()+-]", "", value)
    if re.fullmatch(r"[6-9][0-9]{9}", digits):
        return "+91" + digits
    if re.fullmatch(r"91[6-9][0-9]{9}", digits):
        return "+" + digits
    return ""


def cycle_end(today: date) -> date:
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    return next_month - timedelta(days=1)


def new_key_expiry() -> str:
    today = date.today()
    end = cycle_end(today)
    if (end - today).days <= 7:
        end = cycle_end(end + timedelta(days=1))
    return end.isoformat()


def rotate_member_key(db: sqlite3.Connection, code: str) -> str:
    key = secrets.token_urlsafe(18)
    db.execute(
        """
        INSERT INTO member_access (code, key_hash) VALUES (?, ?)
        ON CONFLICT(code) DO UPDATE SET key_hash = excluded.key_hash
        """,
        (code, digest(key)),
    )
    db.execute(
        """
        INSERT INTO member_key_cycles VALUES (?, ?)
        ON CONFLICT(code) DO UPDATE SET valid_through = excluded.valid_through
        """,
        (code, new_key_expiry()),
    )
    db.execute("DELETE FROM member_sessions WHERE code = ?", (code,))
    db.execute("DELETE FROM member_resets WHERE code = ?", (code,))
    return key


def membership_block_reason(status: str) -> str:
    return {
        "Deactivated": "Staff deactivated your membership. Contact the front desk to restore access.",
        "Expired": "Your membership has expired. Contact the front desk to renew your membership.",
        "Payment overdue": "Your membership payment is overdue. Contact the front desk to confirm payment and restore access.",
    }.get(status, "")


def attendance_series(db: sqlite3.Connection, code: str | None = None) -> list[dict]:
    today = date.today()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    query = "SELECT day, count(*) FROM visits WHERE day BETWEEN ? AND ?"
    parameters: list[str] = [days[0].isoformat(), today.isoformat()]
    if code is not None:
        query += " AND code = ?"
        parameters.append(code)
    counts = dict(db.execute(query + " GROUP BY day", parameters))
    return [
        {
            "day": day.isoformat(),
            "weekday": f"{day:%a}",
            "date_label": f"{day:%d %b}",
            "count": counts.get(day.isoformat(), 0),
        }
        for day in days
    ]


def peak_hours_series(db: sqlite3.Connection) -> list[dict]:
    rows = db.execute("SELECT substr(checked_at, 12, 2) AS hr, count(*) FROM visits GROUP BY hr").fetchall()
    counts = {row[0]: row[1] for row in rows if row[0]}
    buckets = [
        ("05-08", "5–8 AM", ("05", "06", "07", "08")),
        ("09-12", "9–12 PM", ("09", "10", "11", "12")),
        ("13-16", "1–4 PM", ("13", "14", "15", "16")),
        ("17-20", "5–8 PM", ("17", "18", "19", "20")),
        ("21-23", "9–11 PM", ("21", "22", "23")),
    ]
    return [
        {"slot": slot, "label": label, "count": sum(counts.get(h, 0) for h in hours)}
        for slot, label, hours in buckets
    ]


def revenue_series(db: sqlite3.Connection, from_day: str | None = None, to_day: str | None = None) -> list[dict]:
    today = date.today()
    start_d = date.fromisoformat(from_day) if from_day else (today - timedelta(days=6))
    end_d = date.fromisoformat(to_day) if to_day else today
    if (end_d - start_d).days > 30:
        start_d = end_d - timedelta(days=30)
    span = max(0, (end_d - start_d).days)
    days = [start_d + timedelta(days=offset) for offset in range(span + 1)]
    rows = db.execute(
        """
        SELECT substr(paid_at, 1, 10) AS d,
               COALESCE(SUM(CASE WHEN status IN ('confirmed', 'refunded') THEN amount - refunded_amount ELSE 0 END), 0)
        FROM payments
        WHERE substr(paid_at, 1, 10) BETWEEN ? AND ?
        GROUP BY d
        """,
        (start_d.isoformat(), end_d.isoformat()),
    ).fetchall()
    totals = {d: float(amt) for d, amt in rows}
    return [
        {
            "day": day.isoformat(),
            "label": f"{day:%a}" if len(days) <= 7 else f"{day:%d %b}",
            "date_label": f"{day:%d %b}",
            "amount": totals.get(day.isoformat(), 0.0),
        }
        for day in days
    ]


def compute_member_streak(db: sqlite3.Connection, code: str) -> dict:
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    visits_week = db.execute(
        "SELECT count(*) FROM visits WHERE code = ? AND day >= ?",
        (code, week_start.isoformat()),
    ).fetchone()[0]
    visits_month = db.execute(
        "SELECT count(*) FROM visits WHERE code = ? AND day >= ?",
        (code, month_start.isoformat()),
    ).fetchone()[0]

    goal_row = db.execute(
        "SELECT weekly_target, focus, fitness_goal, emergency_contact FROM member_goals WHERE code = ?",
        (code,),
    ).fetchone()
    weekly_target = goal_row[0] if goal_row else 4
    focus = goal_row[1] if goal_row else "Strength & Conditioning"
    fitness_goal = goal_row[2] if goal_row else ""
    emergency_contact = goal_row[3] if goal_row else ""

    visit_days = [
        date.fromisoformat(r[0])
        for r in db.execute("SELECT day FROM visits WHERE code = ? ORDER BY day DESC", (code,)).fetchall()
    ]
    week_counts: dict[date, int] = {}
    for d in visit_days:
        wk = d - timedelta(days=d.weekday())
        week_counts[wk] = week_counts.get(wk, 0) + 1

    week_streak = 0
    cursor = week_start
    if week_counts.get(cursor, 0) == 0:
        cursor = week_start - timedelta(days=7)
    while week_counts.get(cursor, 0) > 0:
        week_streak += 1
        cursor -= timedelta(days=7)

    return {
        "visits_this_week": visits_week,
        "visits_this_month": visits_month,
        "weekly_target": weekly_target,
        "focus": focus,
        "fitness_goal": fitness_goal,
        "emergency_contact": emergency_contact,
        "week_streak": week_streak,
    }


def serialize_plan(row: tuple) -> dict:
    slug, name, description, price, billing_period, duration_days, benefits_json, popular, available, sort_order, updated_at = row
    try:
        benefits = json.loads(benefits_json) if benefits_json else []
    except json.JSONDecodeError:
        benefits = []
    return {
        "slug": slug,
        "name": name,
        "description": description,
        "price": float(price),
        "billing_period": billing_period,
        "duration_days": int(duration_days),
        "benefits": benefits if isinstance(benefits, list) else [],
        "popular": bool(popular),
        "available": bool(available),
        "sort_order": int(sort_order),
        "updated_at": updated_at,
    }


def resolve_plan(db: sqlite3.Connection, plan_slug: str = "", plan_name: str = "") -> dict | None:
    if plan_slug:
        row = db.execute(
            """
            SELECT slug, name, description, price, billing_period, duration_days,
                   benefits_json, popular, available, sort_order, updated_at
            FROM plans WHERE slug = ?
            """,
            (plan_slug.strip().lower(),),
        ).fetchone()
        if row:
            return serialize_plan(row)
    if plan_name:
        row = db.execute(
            """
            SELECT slug, name, description, price, billing_period, duration_days,
                   benefits_json, popular, available, sort_order, updated_at
            FROM plans WHERE lower(name) = lower(?)
            """,
            (plan_name.strip(),),
        ).fetchone()
        if row:
            return serialize_plan(row)
    return None


def save_member(db: sqlite3.Connection, code: str, name: str, expires_raw: str) -> tuple[int, str, str | None]:
    clean_name = name.strip()
    if not 1 <= len(clean_name) <= 80:
        return 422, "Enter a member name up to 80 characters.", "name"
    try:
        expires = date.fromisoformat(expires_raw).isoformat()
    except ValueError:
        return 422, "Enter a valid membership expiry date.", "expires"
    current = db.execute("SELECT status FROM membership_status WHERE code = ?", (code,)).fetchone()
    result = db.execute(
        """
        INSERT INTO members VALUES (?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET expires = excluded.expires
        WHERE members.name = excluded.name COLLATE NOCASE
        """,
        (code, clean_name, expires),
    )
    if not result.rowcount:
        return 409, "That code belongs to another member. Enter the original name or choose a new code.", "code"
    if current and current[0] != "Active":
        db.execute(
            """
            INSERT INTO membership_settings (code, plan, payment_due, paused, start_date, purchased_price, plan_slug)
            VALUES (?, 'General membership', ?, 1, ?, 0, '')
            ON CONFLICT(code) DO UPDATE SET paused = 1
            """,
            (code, expires, date.today().isoformat()),
        )
    return 200, f"Membership saved for {clean_name}.", None


def check_in(db: sqlite3.Connection, code: str) -> tuple[int, str, str | None]:
    now = datetime.now()
    day = now.date().isoformat()
    result = db.execute(
        """
        INSERT INTO visits (code, day, checked_at)
        SELECT code, ?, ? FROM membership_status WHERE code = ? AND status = 'Active'
        ON CONFLICT(code, day) DO NOTHING
        """,
        (day, now.isoformat(), code),
    )
    member = db.execute("SELECT name, status FROM membership_status WHERE code = ?", (code,)).fetchone()
    if member is None:
        return 404, "Member code not found. Check the code or add the member first.", "code"
    if result.rowcount:
        return 200, f"Checked in {member[0]}.", None
    if member[1] != "Active":
        return 409, membership_block_reason(member[1]), "code"
    return 409, f"{member[0]} already checked in today.", "code"


def _migrate_tables(db: sqlite3.Connection) -> None:
    cols = {row[1] for row in db.execute("PRAGMA table_info(enquiries)").fetchall()}
    if "stage" not in cols:
        db.execute("ALTER TABLE enquiries ADD COLUMN stage TEXT NOT NULL DEFAULT 'new'")
        db.execute("UPDATE enquiries SET stage = 'converted' WHERE resolved = 1")
    if "trial_date" not in cols:
        db.execute("ALTER TABLE enquiries ADD COLUMN trial_date TEXT NOT NULL DEFAULT ''")
    if "notes" not in cols:
        db.execute("ALTER TABLE enquiries ADD COLUMN notes TEXT NOT NULL DEFAULT ''")

    goal_cols = {row[1] for row in db.execute("PRAGMA table_info(member_goals)").fetchall()}
    if "fitness_goal" not in goal_cols:
        db.execute("ALTER TABLE member_goals ADD COLUMN fitness_goal TEXT NOT NULL DEFAULT ''")
    if "emergency_contact" not in goal_cols:
        db.execute("ALTER TABLE member_goals ADD COLUMN emergency_contact TEXT NOT NULL DEFAULT ''")

    ms_cols = {row[1] for row in db.execute("PRAGMA table_info(membership_settings)").fetchall()}
    ms_altered = False
    if "start_date" not in ms_cols:
        db.execute("ALTER TABLE membership_settings ADD COLUMN start_date TEXT NOT NULL DEFAULT ''")
        ms_altered = True
    if "purchased_price" not in ms_cols:
        db.execute("ALTER TABLE membership_settings ADD COLUMN purchased_price REAL NOT NULL DEFAULT 0")
        ms_altered = True
    if "plan_slug" not in ms_cols:
        db.execute("ALTER TABLE membership_settings ADD COLUMN plan_slug TEXT NOT NULL DEFAULT ''")
        ms_altered = True

    view_cols = {row[1] for row in db.execute("PRAGMA table_info(membership_status)").fetchall()}
    if ms_altered or "start_date" not in view_cols or "purchased_price" not in view_cols:
        db.execute("DROP VIEW IF EXISTS membership_status")
        db.execute(
            """
            CREATE VIEW membership_status AS
            SELECT members.code, name, expires,
                   COALESCE(plan, 'General membership') AS plan,
                   COALESCE(payment_due, expires) AS payment_due,
                   COALESCE(paused, 0) AS paused,
                   COALESCE(start_date, '') AS start_date,
                   COALESCE(purchased_price, 0) AS purchased_price,
                   COALESCE(plan_slug, '') AS plan_slug,
                   CASE
                     WHEN paused = 1 THEN 'Deactivated'
                     WHEN expires < date('now', 'localtime') THEN 'Expired'
                     WHEN payment_due < date('now', 'localtime') THEN 'Payment overdue'
                     ELSE 'Active'
                   END AS status
            FROM members LEFT JOIN membership_settings USING (code)
            """
        )

    pay_cols = {row[1] for row in db.execute("PRAGMA table_info(payments)").fetchall()}
    pay_migrations = (
        ("status", "ALTER TABLE payments ADD COLUMN status TEXT NOT NULL DEFAULT 'confirmed'"),
        ("reference", "ALTER TABLE payments ADD COLUMN reference TEXT NOT NULL DEFAULT ''"),
        ("idempotency_key", "ALTER TABLE payments ADD COLUMN idempotency_key TEXT NOT NULL DEFAULT ''"),
        ("kind", "ALTER TABLE payments ADD COLUMN kind TEXT NOT NULL DEFAULT 'membership'"),
        ("plan_name", "ALTER TABLE payments ADD COLUMN plan_name TEXT NOT NULL DEFAULT ''"),
        ("plan_price_snapshot", "ALTER TABLE payments ADD COLUMN plan_price_snapshot REAL NOT NULL DEFAULT 0"),
        ("refunded_amount", "ALTER TABLE payments ADD COLUMN refunded_amount REAL NOT NULL DEFAULT 0"),
        ("refund_reason", "ALTER TABLE payments ADD COLUMN refund_reason TEXT NOT NULL DEFAULT ''"),
        ("refunded_at", "ALTER TABLE payments ADD COLUMN refunded_at TEXT NOT NULL DEFAULT ''"),
        ("refunded_by", "ALTER TABLE payments ADD COLUMN refunded_by TEXT NOT NULL DEFAULT ''"),
    )
    for col_name, ddl in pay_migrations:
        if col_name not in pay_cols:
            db.execute(ddl)

    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS uniq_payment_reference ON payments(reference) WHERE reference != ''")
    db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uniq_payment_idempotency ON payments(idempotency_key) WHERE idempotency_key != ''"
    )


def init_db(db_path: Path | None = None, owner_password: str | None = None, reset_owner: bool = False) -> None:
    with open_db(db_path) as db:
        db.executescript(SCHEMA)
        _migrate_tables(db)
        owner = db.execute("SELECT 1 FROM staff_accounts WHERE username = 'owner'").fetchone()
        if (not owner or reset_owner) and owner_password:
            if not OWNER_MIN_LENGTH <= len(owner_password) <= 128:
                raise ValueError(f"Use a staff password of {OWNER_MIN_LENGTH} to 128 characters.")
            password_hash = hash_staff_password(owner_password)
            with db:
                if reset_owner:
                    db.execute(
                        """
                        INSERT INTO staff_accounts VALUES ('owner', ?, 'super_admin', 1)
                        ON CONFLICT(username) DO UPDATE SET password_hash = excluded.password_hash
                        """,
                        (password_hash,),
                    )
                    db.execute("DELETE FROM staff_account_sessions WHERE username = 'owner'")
                else:
                    db.execute("INSERT OR IGNORE INTO staff_accounts VALUES ('owner', ?, 'super_admin', 1)", (password_hash,))
        with db:
            db.execute(
                """
                INSERT OR IGNORE INTO member_key_cycles (code, valid_through)
                SELECT code, ? FROM member_access
                """,
                (cycle_end(date.today()).isoformat(),),
            )
            class_count = db.execute("SELECT count(*) FROM gym_classes").fetchone()[0]
            booking_count = db.execute("SELECT count(*) FROM class_bookings").fetchone()[0]
            legacy_seed = db.execute(
                "SELECT count(*) FROM gym_classes WHERE coach = 'Coach Hemant'"
            ).fetchone()[0]
            if class_count == 0 or (booking_count == 0 and legacy_seed > 0):
                db.execute("DELETE FROM gym_classes")
                db.executemany(
                    """
                    INSERT INTO gym_classes (title, coach, day_of_week, start_time, duration_min, capacity, level, active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    DEFAULT_CLASSES,
                )
            plan_count = db.execute("SELECT count(*) FROM plans").fetchone()[0]
            if plan_count == 0:
                now_iso = datetime.now().isoformat()
                db.executemany(
                    """
                    INSERT INTO plans (slug, name, description, price, billing_period, duration_days, benefits_json, popular, available, sort_order, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (slug, name, desc, price, period, days, json.dumps(benefits), pop, avail, order, now_iso)
                        for slug, name, desc, price, period, days, benefits, pop, avail, order in DEFAULT_PLANS
                    ],
                )


def get_qr_secret(db: sqlite3.Connection) -> str:
    env_secret = os.environ.get("GYM_QR_SECRET", "").strip()
    if env_secret:
        return env_secret
    row = db.execute("SELECT value FROM portal_settings WHERE key = 'qr_signing_secret'").fetchone()
    if row and row[0]:
        return row[0]
    generated = secrets.token_urlsafe(32)
    db.execute(
        "INSERT OR IGNORE INTO portal_settings (key, value) VALUES ('qr_signing_secret', ?)",
        (generated,),
    )
    saved = db.execute("SELECT value FROM portal_settings WHERE key = 'qr_signing_secret'").fetchone()
    return saved[0] if saved else generated


def _qr_canonical_message(data: dict) -> str:
    return "|".join(
        [
            str(data.get("v", 1)),
            str(data.get("code", "")).upper(),
            str(data.get("name", "")),
            str(data.get("plan", "")),
            str(data.get("start", "")),
            str(data.get("exp", "")),
            str(data.get("due", "")),
            str(data.get("iat", "")),
        ]
    )


def build_member_qr_payload(
    db: sqlite3.Connection,
    code: str,
    portal_url: str = "https://portal.teammusclefitness.com",
    gym_name: str = "TEAM MUSCLE FITNESS",
) -> str:
    clean_code = code.strip().upper()
    row = db.execute(
        """
        SELECT code, name, plan, status, start_date, expires, payment_due, purchased_price
        FROM membership_status
        WHERE code = ?
        """,
        (clean_code,),
    ).fetchone()
    if not row:
        return ""
    secret = get_qr_secret(db)
    base_url = portal_url.strip().rstrip("/") or "https://portal.teammusclefitness.com"
    payload = {
        "v": 1,
        "club": gym_name,
        "code": row[0],
        "name": row[1],
        "plan": row[2],
        "status": row[3],
        "start": row[4] or "",
        "exp": row[5],
        "due": row[6],
        "price": float(row[7] or 0),
        "url": f"{base_url}/member?code={row[0]}",
        "iat": datetime.now().isoformat(timespec="minutes"),
    }
    sig = hmac.new(
        secret.encode("utf-8"),
        _qr_canonical_message(payload).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    payload["sig"] = sig
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def parse_and_verify_qr_input(db: sqlite3.Connection, raw_input: str) -> tuple[str, bool | None, dict | None]:
    text = (raw_input or "").strip()
    if not text:
        return "", None, None

    if text.startswith("{"):
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            return "", False, None
        if not isinstance(decoded, dict):
            return "", False, None
        code = str(decoded.get("code", "")).strip().upper()
        sig = str(decoded.get("sig", "")).strip()
        if not code or not sig:
            return code, False, decoded
        secret = get_qr_secret(db)
        expected = hmac.new(
            secret.encode("utf-8"),
            _qr_canonical_message(decoded).encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:24]
        return code, hmac.compare_digest(sig, expected), decoded

    if "code=" in text.lower():
        match = re.search(r"[?&]code=([A-Za-z0-9-]{2,20})", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).upper(), None, None

    return text.upper(), None, None

