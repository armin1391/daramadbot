
# =====================================
# سیستم کسب درآمد و دعوت دوستان EarnBot
# =====================================

import requests
import logging

import config

from database import (
    get_setting,
    get_referral,
    get_referral_count,
    get_pending_referral_count,
    complete_referral
)


# =====================================
# تنظیمات
# =====================================

BOT_TOKEN = config.BOT_TOKEN

API_URL = f"https://tapi.bale.ai/bot{BOT_TOKEN}/"

session = requests.Session()

logger = logging.getLogger("EarnBot.Earning")


# =====================================
# درخواست به API بله
# =====================================

def api_request(method, data=None):

    try:

        response = session.post(
            API_URL + method,
            json=data or {},
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        if result.get("ok"):
            return result.get("result")

        logger.error(
            "Bale API Error: %s",
            result.get("description")
        )

        return None

    except requests.RequestException:

        logger.exception("Bale API Connection Error")

        return None

    except ValueError:

        logger.exception("Invalid API Response")

        return None


# =====================================
# ارسال پیام
# =====================================

def send_message(
    chat_id,
    text,
    reply_to_message_id=None,
    reply_markup=None
):

    data = {
        "chat_id": chat_id,
        "text": text
    }

    if reply_to_message_id is not None:

        data["reply_to_message_id"] = reply_to_message_id

    if reply_markup is not None:

        data["reply_markup"] = reply_markup

    return api_request(
        "sendMessage",
        data
    )


# =====================================
# دریافت نام کاربری ربات
# =====================================

def get_bot_username():

    result = api_request("getMe")

    if not result:
        return None

    return result.get("username")


# =====================================
# ساخت لینک دعوت اختصاصی
# =====================================

def create_referral_link(user_id):

    username = get_bot_username()

    if not username:
        return None

    return f"https://ble.ir/{username}?start={user_id}"


# =====================================
# دریافت مبلغ پاداش دعوت
# =====================================

def get_invite_reward():

    try:

        return max(
            0,
            int(get_setting("invite_reward", 0))
        )

    except (TypeError, ValueError):

        return 0


# =====================================
# دریافت لینک کانال پرداخت‌ها
# =====================================

def get_payment_channel_link():

    return getattr(
        config,
        "PAYMENT_CHANNEL_LINK",
        "لینک کانال پرداخت‌ها هنوز تنظیم نشده است."
    )


# =====================================
# ساخت متن بنر تبلیغاتی
# =====================================

def get_earning_banner(user_id):

    reward = get_invite_reward()

    referral_link = create_referral_link(user_id)

    if not referral_link:
        return None

    template = getattr(
        config,
        "EARNING_BANNER",
        """
🤔 {toman} تومان فقط برای معرفی یک دوست؟!

اولین چیزی که به ذهن می‌رسه اینه:
«مگه می‌شه؟ حتماً یه جای کار می‌لنگه!»

اتفاقاً شک کردن منطقیه! 👀

🛡 توی EarnBot پاداش بدون شرط نیست.

👥 دوستت باید با لینک اختصاصی تو وارد بشه.
✅ عضویت در کانال‌های اسپانسر تأیید بشه.
💰 بعد از تأیید عضویت، پاداش {toman} تومانی برای معرف ثبت می‌شه.

💚 اعتماد با بررسی ساخته می‌شه، نه با وعده!

💳 گزارش پرداخت‌ها:
{payment_channel_link}

🔗 لینک دعوت:
{referral_link}
"""
    )

    try:

        return template.format(
            toman=f"{reward:,}",
            payment_channel_link=get_payment_channel_link(),
            referral_link=referral_link
        )

    except (KeyError, ValueError):

        logger.exception("Earning banner template error")

        return None


# =====================================
# ساخت متن توضیحات کسب درآمد
# =====================================

def get_earning_details(user_id):

    reward = get_invite_reward()

    referral_link = create_referral_link(user_id)

    if not referral_link:
        return None

    template = getattr(
        config,
        "EARNING_DETAILS",
        """
📚 چطور از دعوت دوستان درآمد کسب کنی؟

۱. بنر تبلیغاتی بالا رو برای دوستانت بفرست.

۲. لینک اختصاصی دعوت خودت رو هم براشون ارسال کن.

۳. دوستت باید از طریق لینک تو وارد ربات بشه و ثبت‌نام کنه.

۴. دوستت باید در تمام کانال‌های اسپانسر عضو بشه.

💰 بعد از تأیید عضویت در تمام کانال‌ها،
مبلغ {toman} تومان به حساب تو اضافه می‌شه.

🔗 لینک اختصاصی دعوت تو:
{referral_link}

⚠️ فقط کاربران جدید و دعوت‌های معتبر شامل پاداش می‌شن.
"""
    )

    try:

        return template.format(
            toman=f"{reward:,}",
            referral_link=referral_link
        )

    except (KeyError, ValueError):

        logger.exception("Earning details template error")

        return None


# =====================================
# نمایش بخش کسب درآمد
# =====================================

def handle_earning(message):

    user = message.get("from", {})
    chat = message.get("chat", {})

    user_id = user.get("id")
    chat_id = chat.get("id")

    if user_id is None or chat_id is None:
        return

    # ---------------------------------
    # ساخت پیام اول: بنر + لینک دعوت
    # ---------------------------------

    banner = get_earning_banner(user_id)

    if not banner:

        send_message(
            chat_id,
            "ساخت بنر و لینک دعوت امکان‌پذیر نبود. لطفاً دوباره تلاش کن."
        )

        return

    banner_message = send_message(
        chat_id,
        banner
    )

    if not banner_message:
        return

    # ---------------------------------
    # ساخت پیام دوم: توضیحات + لینک دعوت
    # ---------------------------------

    details = get_earning_details(user_id)

    if not details:

        send_message(
            chat_id,
            "ساخت توضیحات کسب درآمد امکان‌پذیر نبود."
        )

        return

    # ---------------------------------
    # ارسال پیام دوم در پاسخ به بنر
    # ---------------------------------

    send_message(
        chat_id,
        details,
        reply_to_message_id=banner_message.get("message_id")
    )


# =====================================
# دریافت کانال‌های اسپانسر
# =====================================

def get_sponsor_channels():

    channels = getattr(
        config,
        "SPONSOR_CHANNELS",
        []
    )

    return channels if isinstance(channels, list) else []


# =====================================
# بررسی عضویت کاربر در یک کانال
# =====================================

def check_channel_membership(user_id, channel_id):

    result = api_request(
        "getChatMember",
        {
            "chat_id": channel_id,
            "user_id": user_id
        }
    )

    if not result:
        return False

    status = result.get("status")

    if status in ("creator", "administrator", "member"):
        return True

    if status == "restricted":
        return result.get("is_member", False)

    return False


# =====================================
# بررسی عضویت در تمام کانال‌های اسپانسر
# =====================================

def check_all_sponsor_memberships(user_id):

    channels = get_sponsor_channels()

    if not channels:
        return False, "هیچ کانال اسپانسری تنظیم نشده است."

    for channel in channels:

        if not check_channel_membership(
            user_id,
            channel
        ):

            return False, channel

    return True, None


# =====================================
# بررسی عضویت و تکمیل دعوت
# =====================================

def verify_referral(invited_user_id):

    referral = get_referral(invited_user_id)

    if not referral:

        return False, "برای این کاربر دعوتی ثبت نشده است."

    if referral["status"] == "completed":

        return False, "این دعوت قبلاً تکمیل شده است."

    is_member, missing_channel = check_all_sponsor_memberships(
        invited_user_id
    )

    if not is_member:

        return False, "عضویت در تمام کانال‌های اسپانسر تکمیل نشده است."

    # ---------------------------------
    # پرداخت پاداش فقط یک بار
    # ---------------------------------

    success, result = complete_referral(
        invited_user_id
    )

    if not success:

        return False, result

    inviter_id = referral["inviter_id"]

    reward = int(result)

    # ---------------------------------
    # اطلاع‌رسانی به معرف
    # ---------------------------------

    send_message(
        inviter_id,
        (
            "🎉 تبریک! کاربر دعوت‌شده با موفقیت "
            "در تمام کانال‌های اسپانسری عضو شد.\n\n"
            f"💰 مبلغ {reward:,} تومان "
            "به موجودی حساب شما اضافه شد."
        )
    )

    # ---------------------------------
    # اطلاع‌رسانی به کاربر دعوت‌شده
    # ---------------------------------

    send_message(
        invited_user_id,
        "✅ عضویت شما در تمام کانال‌های اسپانسری تأیید شد.\n\n"
        "از همراهی شما با EarnBot ممنونیم 💚"
    )

    logger.info(
        "Referral Completed | Inviter: %s | Invited: %s | Reward: %s",
        inviter_id,
        invited_user_id,
        reward
    )

    return True, reward


# =====================================
# اطلاع‌رسانی ثبت دعوت جدید به معرف
# =====================================

def notify_new_referral(invited_user_id):

    referral = get_referral(invited_user_id)

    if not referral:
        return False

    inviter_id = referral["inviter_id"]

    reward = int(referral["reward"])

    send_message(
        inviter_id,
        (
            "🎉 شما با موفقیت یک کاربر جدید دعوت کردید!\n\n"
            "👤 کاربر وارد ربات شده و ثبت‌نام کرده است.\n\n"
            f"💰 پس از عضویت او در تمام کانال‌های اسپانسری، "
            f"مبلغ {reward:,} تومان به حساب شما اضافه می‌شود."
        )
    )

    return True


# =====================================
# دریافت آمار دعوت‌های کاربر
# =====================================

def get_earning_statistics(user_id):

    successful = get_referral_count(user_id)

    pending = get_pending_referral_count(user_id)

    reward = get_invite_reward()

    return {
        "successful": successful,
        "pending": pending,
        "reward": reward,
        "total_earned": successful * reward
    }
