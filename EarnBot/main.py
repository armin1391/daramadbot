
# =====================================
# فایل اصلی ربات EarnBot
# =====================================

import time
import logging
import requests

from config import BOT_TOKEN
from database import (
    init_db,
    register_user,
    get_setting
)

from keyboards import get_main_keyboard

# =====================================
# اتصال به بخش کسب درآمد
# =====================================

from earning import (
    handle_earning,
    notify_new_referral
)

# =====================================
# تنظیمات اصلی
# =====================================

API_URL = f"https://tapi.bale.ai/bot{BOT_TOKEN}/"

POLLING_TIMEOUT = 25
REQUEST_TIMEOUT = 35

session = requests.Session()

# =====================================
# تنظیمات لاگ
# =====================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("EarnBot")


# =====================================
# ارسال درخواست به API بله
# =====================================

def api_request(method, data=None):

    url = API_URL + method

    try:
        response = session.post(
            url,
            data=data or {},
            timeout=REQUEST_TIMEOUT
        )

        result = response.json()

        if not result.get("ok"):
            logger.error(
                "Bale API Error | Method: %s | Response: %s",
                method,
                result
            )
            return None

        return result.get("result")

    except requests.exceptions.Timeout:
        logger.warning("API timeout: %s", method)

    except requests.exceptions.RequestException as error:
        logger.error("API request error: %s", error)

    except ValueError:
        logger.error("Invalid JSON response: %s", method)

    return None


# =====================================
# دریافت پیام‌های جدید
# =====================================

def get_updates(offset=None):

    data = {
        "timeout": POLLING_TIMEOUT
    }

    if offset is not None:
        data["offset"] = offset

    result = api_request(
        "getUpdates",
        data
    )

    return result or []


# =====================================
# ارسال پیام
# =====================================

def send_message(chat_id, text, reply_markup=None):

    data = {
        "chat_id": chat_id,
        "text": text
    }

    if reply_markup is not None:
        data["reply_markup"] = reply_markup

    return api_request(
        "sendMessage",
        data
    )


# =====================================
# استخراج کد دعوت از دستور استارت
# =====================================

def get_referrer_id(message):

    text = message.get("text", "").strip()

    if not text:
        return None

    parts = text.split()

    if len(parts) < 2:
        return None

    command = parts[0].split("@")[0]

    if command != "/start":
        return None

    try:
        referrer_id = int(parts[1])

        if referrer_id <= 0:
            return None

        return referrer_id

    except (ValueError, TypeError):
        return None


# =====================================
# مدیریت دستور استارت
# =====================================

def handle_start(message):

    user = message.get("from", {})
    chat = message.get("chat", {})

    user_id = user.get("id")
    chat_id = chat.get("id")

    if not user_id or not chat_id:
        return

    username = user.get("username")
    first_name = user.get("first_name")

    # ---------------------------------
    # دریافت معرف از لینک دعوت
    # ---------------------------------

    referrer_id = get_referrer_id(message)

    # ---------------------------------
    # ثبت کاربر در دیتابیس
    # ---------------------------------

    is_new = register_user(
        user_id=user_id,
        username=username,
        first_name=first_name,
        referrer_id=referrer_id
    )

    # ---------------------------------
    # اطلاع‌رسانی به معرف
    # فقط برای کاربر جدید
    # ---------------------------------

    if is_new and referrer_id:

        try:
            notify_new_referral(user_id)

        except Exception:
            logger.exception(
                "Failed to notify referrer for user %s",
                user_id
            )

    # ---------------------------------
    # متن خوشامدگویی
    # ---------------------------------

    welcome_text = get_setting(
        "welcome_text",
        "سلام! به ربات کسب درآمد خوش اومدی."
    )

    # ---------------------------------
    # کیبورد اصلی
    # ---------------------------------

    keyboard = get_main_keyboard(user_id)

    send_message(
        chat_id,
        welcome_text,
        reply_markup=keyboard
    )

    logger.info(
        "Start command | User: %s | New: %s",
        user_id,
        is_new
    )


# =====================================
# مدیریت پیام‌های کاربران
# =====================================

def handle_message(message):

    user = message.get("from", {})
    chat = message.get("chat", {})

    user_id = user.get("id")
    chat_id = chat.get("id")

    if not user_id or not chat_id:
        return

    text = message.get("text", "").strip()

    # ---------------------------------
    # دستور استارت
    # ---------------------------------

    if text == "/start" or text.startswith("/start@"):

        handle_start(message)
        return

    # ---------------------------------
    # دکمه کسب درآمد
    # ---------------------------------

    if text == "💰 کسب درآمد":

        handle_earning(message)
        return

    # ---------------------------------
    # کیبورد اصلی
    # ---------------------------------

    keyboard = get_main_keyboard(user_id)

    # ---------------------------------
    # پیام پیش‌فرض
    # ---------------------------------

    send_message(
        chat_id,
        "از دکمه‌های منوی پایین استفاده کن.",
        reply_markup=keyboard
    )


# =====================================
# پردازش آپدیت‌های دریافتی
# =====================================

def process_update(update):

    message = update.get("message")

    if not message:
        return

    try:
        handle_message(message)

    except Exception:
        logger.exception(
            "Error while processing message"
        )


# =====================================
# اجرای اصلی ربات
# =====================================

def main():

    logger.info("Starting EarnBot...")

    # ---------------------------------
    # راه‌اندازی دیتابیس
    # ---------------------------------

    init_db()

    logger.info("Database initialized.")

    # ---------------------------------
    # شروع دریافت پیام‌ها
    # ---------------------------------

    offset = None

    while True:

        try:

            updates = get_updates(offset)

            for update in updates:

                update_id = update.get("update_id")

                if update_id is not None:
                    offset = update_id + 1

                process_update(update)

        except KeyboardInterrupt:

            logger.info("EarnBot stopped.")
            break

        except Exception:

            logger.exception(
                "Main polling error"
            )

            time.sleep(3)


# =====================================
# نقطه شروع برنامه
# =====================================

if __name__ == "__main__":

    main()
