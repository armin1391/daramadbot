
# =====================================
# دیتابیس اصلی ربات EarnBot
# =====================================

import sqlite3
import os

from datetime import datetime

from config import DATABASE_DIR, DATABASE_PATH, DEFAULT_SETTINGS


# =====================================
# اتصال به دیتابیس
# =====================================

def connect():

    os.makedirs(DATABASE_DIR, exist_ok=True)

    db = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )

    db.row_factory = sqlite3.Row

    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 30000")

    return db


# =====================================
# زمان فعلی
# =====================================

def get_time():

    return datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )


# =====================================
# ساخت جداول دیتابیس
# =====================================

def init_db():

    db = connect()

    try:

        db.execute("PRAGMA journal_mode = WAL")

        db.executescript("""

        CREATE TABLE IF NOT EXISTS users (

            user_id TEXT PRIMARY KEY,
            username TEXT,
            first_name TEXT,

            balance INTEGER DEFAULT 0,

            referrer_id TEXT,

            created_at TEXT

        );


        CREATE TABLE IF NOT EXISTS referrals (

            invited_user_id TEXT PRIMARY KEY,
            inviter_id TEXT NOT NULL,

            reward INTEGER NOT NULL,

            status TEXT NOT NULL DEFAULT 'pending',

            created_at TEXT,
            verified_at TEXT,

            FOREIGN KEY(invited_user_id)
                REFERENCES users(user_id),

            FOREIGN KEY(inviter_id)
                REFERENCES users(user_id)

        );


        CREATE TABLE IF NOT EXISTS transactions (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id TEXT NOT NULL,

            type TEXT NOT NULL,

            amount INTEGER NOT NULL,

            description TEXT,

            created_at TEXT,

            FOREIGN KEY(user_id)
                REFERENCES users(user_id)

        );


        CREATE TABLE IF NOT EXISTS withdrawals (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id TEXT NOT NULL,

            amount INTEGER NOT NULL,

            status TEXT DEFAULT 'pending',

            created_at TEXT,

            processed_at TEXT,

            FOREIGN KEY(user_id)
                REFERENCES users(user_id)

        );


        CREATE TABLE IF NOT EXISTS settings (

            key TEXT PRIMARY KEY,
            value TEXT

        );

        """)

        # =====================================
        # ارتقای دیتابیس‌های قدیمی
        # =====================================

        referral_columns = [
            row["name"]
            for row in db.execute(
                "PRAGMA table_info(referrals)"
            ).fetchall()
        ]

        # دعوت‌های قدیمی قبلاً پاداش گرفته‌اند.
        # بنابراین وضعیت آن‌ها completed می‌شود.

        if "status" not in referral_columns:

            db.execute("""
                ALTER TABLE referrals
                ADD COLUMN status TEXT NOT NULL
                DEFAULT 'completed'
            """)

        if "verified_at" not in referral_columns:

            db.execute("""
                ALTER TABLE referrals
                ADD COLUMN verified_at TEXT
            """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_referrals_inviter
            ON referrals(inviter_id)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_referrals_status
            ON referrals(status)
        """)

        # =====================================
        # تنظیمات اولیه
        # =====================================

        for key, value in DEFAULT_SETTINGS.items():

            db.execute("""
                INSERT OR IGNORE INTO settings
                (key, value)
                VALUES (?, ?)
            """, (key, str(value)))

        db.commit()

        print("EarnBot Database Initialized Successfully")

    finally:

        db.close()


# =====================================
# ثبت کاربر جدید
# =====================================

def register_user(
    user_id,
    username=None,
    first_name=None,
    referrer_id=None
):

    user_id = str(user_id)

    db = connect()

    try:

        db.execute("BEGIN IMMEDIATE")

        existing = db.execute("""
            SELECT user_id
            FROM users
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        if existing:

            db.commit()
            return False

        valid_referrer = None

        if referrer_id:

            referrer_id = str(referrer_id)

            # جلوگیری از دعوت خود کاربر

            if referrer_id != user_id:

                referrer = db.execute("""
                    SELECT user_id
                    FROM users
                    WHERE user_id = ?
                """, (referrer_id,)).fetchone()

                if referrer:

                    valid_referrer = referrer_id

        # ثبت کاربر

        db.execute("""
            INSERT INTO users (
                user_id,
                username,
                first_name,
                balance,
                referrer_id,
                created_at
            )
            VALUES (?, ?, ?, 0, ?, ?)
        """, (
            user_id,
            username,
            first_name,
            valid_referrer,
            get_time()
        ))

        # =====================================
        # ثبت دعوت در وضعیت انتظار
        # =====================================

        if valid_referrer:

            setting = db.execute("""
                SELECT value
                FROM settings
                WHERE key = 'invite_reward'
            """).fetchone()

            reward = int(setting["value"]) if setting else 0

            if reward < 0:
                reward = 0

            db.execute("""
                INSERT INTO referrals (
                    invited_user_id,
                    inviter_id,
                    reward,
                    status,
                    created_at
                )
                VALUES (?, ?, ?, 'pending', ?)
            """, (
                user_id,
                valid_referrer,
                reward,
                get_time()
            ))

        db.commit()

        return True

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()


# =====================================
# دریافت اطلاعات دعوت
# =====================================

def get_referral(invited_user_id):

    db = connect()

    try:

        result = db.execute("""
            SELECT *
            FROM referrals
            WHERE invited_user_id = ?
        """, (str(invited_user_id),)).fetchone()

        return dict(result) if result else None

    finally:

        db.close()


# =====================================
# تکمیل دعوت و پرداخت پاداش
# =====================================

def complete_referral(invited_user_id):

    db = connect()

    try:

        db.execute("BEGIN IMMEDIATE")

        invited_user_id = str(invited_user_id)

        referral = db.execute("""
            SELECT *
            FROM referrals
            WHERE invited_user_id = ?
        """, (invited_user_id,)).fetchone()

        if not referral:

            db.rollback()
            return False, "دعوتی برای این کاربر ثبت نشده است."

        if referral["status"] == "completed":

            db.rollback()
            return False, "پاداش این دعوت قبلاً پرداخت شده است."

        if referral["status"] != "pending":

            db.rollback()
            return False, "وضعیت دعوت معتبر نیست."

        inviter_id = referral["inviter_id"]
        reward = int(referral["reward"])

        # اطمینان از وجود معرف

        inviter = db.execute("""
            SELECT user_id
            FROM users
            WHERE user_id = ?
        """, (inviter_id,)).fetchone()

        if not inviter:

            db.rollback()
            return False, "معرف این دعوت پیدا نشد."

        # =====================================
        # اضافه کردن پاداش به کیف پول
        # =====================================

        if reward > 0:

            db.execute("""
                UPDATE users
                SET balance = balance + ?
                WHERE user_id = ?
            """, (
                reward,
                inviter_id
            ))

            # ثبت تراکنش

            db.execute("""
                INSERT INTO transactions (
                    user_id,
                    type,
                    amount,
                    description,
                    created_at
                )
                VALUES (?, 'referral', ?, ?, ?)
            """, (
                inviter_id,
                reward,
                "پاداش دعوت دوست",
                get_time()
            ))

        # =====================================
        # تغییر وضعیت دعوت
        # =====================================

        db.execute("""
            UPDATE referrals

            SET
                status = 'completed',
                verified_at = ?

            WHERE invited_user_id = ?
            AND status = 'pending'
        """, (
            get_time(),
            invited_user_id
        ))

        db.commit()

        return True, reward

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()


# =====================================
# دریافت دعوت‌های در انتظار
# =====================================

def get_pending_referrals():

    db = connect()

    try:

        result = db.execute("""
            SELECT *
            FROM referrals
            WHERE status = 'pending'
            ORDER BY created_at ASC
        """).fetchall()

        return [dict(row) for row in result]

    finally:

        db.close()


# =====================================
# دریافت اطلاعات کاربر
# =====================================

def get_user(user_id):

    db = connect()

    try:

        result = db.execute("""
            SELECT *
            FROM users
            WHERE user_id = ?
        """, (str(user_id),)).fetchone()

        return dict(result) if result else None

    finally:

        db.close()


# =====================================
# دریافت موجودی کاربر
# =====================================

def get_balance(user_id):

    user = get_user(user_id)

    if not user:
        return 0

    return user["balance"]


# =====================================
# افزایش موجودی کیف پول
# =====================================

def add_balance(
    user_id,
    amount,
    description="افزایش موجودی"
):

    amount = int(amount)

    if amount <= 0:
        return False

    db = connect()

    try:

        db.execute("BEGIN IMMEDIATE")

        result = db.execute("""
            UPDATE users
            SET balance = balance + ?
            WHERE user_id = ?
        """, (
            amount,
            str(user_id)
        ))

        if result.rowcount == 0:

            db.rollback()
            return False

        db.execute("""
            INSERT INTO transactions (
                user_id,
                type,
                amount,
                description,
                created_at
            )
            VALUES (?, 'deposit', ?, ?, ?)
        """, (
            str(user_id),
            amount,
            description,
            get_time()
        ))

        db.commit()

        return True

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()


# =====================================
# تنظیمات ربات
# =====================================

def get_setting(key, default=None):

    db = connect()

    try:

        result = db.execute("""
            SELECT value
            FROM settings
            WHERE key = ?
        """, (key,)).fetchone()

        if result:
            return result["value"]

        return default

    finally:

        db.close()


def set_setting(key, value):

    db = connect()

    try:

        db.execute("""
            INSERT INTO settings (key, value)
            VALUES (?, ?)

            ON CONFLICT(key)
            DO UPDATE SET value = excluded.value
        """, (key, str(value)))

        db.commit()

    finally:

        db.close()


# =====================================
# تعداد دعوت‌های موفق کاربر
# =====================================

def get_referral_count(user_id):

    db = connect()

    try:

        result = db.execute("""
            SELECT COUNT(*)
            FROM referrals
            WHERE inviter_id = ?
            AND status = 'completed'
        """, (str(user_id),)).fetchone()

        return result[0]

    finally:

        db.close()


# =====================================
# تعداد دعوت‌های در انتظار کاربر
# =====================================

def get_pending_referral_count(user_id):

    db = connect()

    try:

        result = db.execute("""
            SELECT COUNT(*)
            FROM referrals
            WHERE inviter_id = ?
            AND status = 'pending'
        """, (str(user_id),)).fetchone()

        return result[0]

    finally:

        db.close()


# =====================================
# لیدربورد کاربران
# =====================================

def get_leaderboard(limit=10):

    db = connect()

    try:

        result = db.execute("""
            SELECT
                user_id,
                first_name,
                username,
                balance,

                (
                    SELECT COUNT(*)
                    FROM referrals
                    WHERE referrals.inviter_id = users.user_id
                    AND referrals.status = 'completed'
                ) AS referrals_count

            FROM users

            ORDER BY referrals_count DESC, user_id ASC

            LIMIT ?
        """, (int(limit),)).fetchall()

        return [dict(row) for row in result]

    finally:

        db.close()


# =====================================
# ثبت درخواست برداشت
# =====================================

def create_withdrawal(user_id, amount):

    amount = int(amount)

    if amount <= 0:
        return False, "مبلغ نامعتبر است."

    db = connect()

    try:

        db.execute("BEGIN IMMEDIATE")

        user_id = str(user_id)

        setting = db.execute("""
            SELECT value
            FROM settings
            WHERE key = 'minimum_withdraw'
        """).fetchone()

        minimum = int(setting["value"]) if setting else 10000

        if amount < minimum:

            db.rollback()
            return False, "مبلغ کمتر از حداقل برداشت است."

        user = db.execute("""
            SELECT balance
            FROM users
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        if not user:

            db.rollback()
            return False, "کاربر پیدا نشد."

        if user["balance"] < amount:

            db.rollback()
            return False, "موجودی کافی نیست."

        # کسر موجودی هنگام ثبت درخواست

        db.execute("""
            UPDATE users
            SET balance = balance - ?
            WHERE user_id = ?
        """, (amount, user_id))

        result = db.execute("""
            INSERT INTO withdrawals (
                user_id,
                amount,
                status,
                created_at
            )
            VALUES (?, ?, 'pending', ?)
        """, (
            user_id,
            amount,
            get_time()
        ))

        withdrawal_id = result.lastrowid

        db.execute("""
            INSERT INTO transactions (
                user_id,
                type,
                amount,
                description,
                created_at
            )
            VALUES (?, 'withdrawal', ?, ?, ?)
        """, (
            user_id,
            -amount,
            f"درخواست برداشت شماره {withdrawal_id}",
            get_time()
        ))

        db.commit()

        return True, withdrawal_id

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()


# =====================================
# بررسی و پردازش درخواست برداشت
# =====================================

def process_withdrawal(withdrawal_id, approve=False):

    db = connect()

    try:

        db.execute("BEGIN IMMEDIATE")

        withdrawal = db.execute("""
            SELECT *
            FROM withdrawals
            WHERE id = ?
        """, (int(withdrawal_id),)).fetchone()

        if not withdrawal:

            db.rollback()
            return False, "درخواست پیدا نشد."

        if withdrawal["status"] != "pending":

            db.rollback()
            return False, "این درخواست قبلاً پردازش شده است."

        if approve:

            new_status = "approved"

        else:

            new_status = "rejected"

            # بازگرداندن موجودی در صورت رد درخواست

            db.execute("""
                UPDATE users
                SET balance = balance + ?
                WHERE user_id = ?
            """, (
                withdrawal["amount"],
                withdrawal["user_id"]
            ))

            db.execute("""
                INSERT INTO transactions (
                    user_id,
                    type,
                    amount,
                    description,
                    created_at
                )
                VALUES (?, 'refund', ?, ?, ?)
            """, (
                withdrawal["user_id"],
                withdrawal["amount"],
                f"بازگشت مبلغ برداشت شماره {withdrawal_id}",
                get_time()
            ))

        db.execute("""
            UPDATE withdrawals

            SET
                status = ?,
                processed_at = ?

            WHERE id = ?
        """, (
            new_status,
            get_time(),
            int(withdrawal_id)
        ))

        db.commit()

        return True, new_status

    except Exception:

        db.rollback()
        raise

    finally:

        db.close()


# =====================================
# مشاهده درخواست‌های برداشت
# =====================================

def get_pending_withdrawals():

    db = connect()

    try:

        result = db.execute("""
            SELECT *
            FROM withdrawals
            WHERE status = 'pending'
            ORDER BY id ASC
        """).fetchall()

        return [dict(row) for row in result]

    finally:

        db.close()


# =====================================
# تعداد کل کاربران
# =====================================

def get_user_count():

    db = connect()

    try:

        result = db.execute("""
            SELECT COUNT(*)
            FROM users
        """).fetchone()

        return result[0]

    finally:

        db.close()


# =====================================
# تاریخچه تراکنش‌های کاربر
# =====================================

def get_transactions(user_id, limit=20):

    db = connect()

    try:

        result = db.execute("""
            SELECT *
            FROM transactions

            WHERE user_id = ?

            ORDER BY id DESC

            LIMIT ?
        """, (
            str(user_id),
            int(limit)
        )).fetchall()

        return [dict(row) for row in result]

    finally:

        db.close()
