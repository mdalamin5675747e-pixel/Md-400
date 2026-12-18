"""⚙️ মেনু সেটিংস (/settings): বটের সব সেটিং ও সব কাজ বোতাম-মেনুতে (শুধু অ্যাডমিন, ইনবক্সে)।

- সেটিং-বোতাম: botset.SETTINGS তালিকা থেকে নিজে বানায়। চালু/বন্ধ = এক চাপ, তালিকার মান = চাপলে পরেরটা,
  সংখ্যা/লেখা = চাপলে বট জিজ্ঞেস করে, আপনি লিখে পাঠান।
- কাজের বোতাম (ACTIONS): আগের কমান্ডগুলো মেনু থেকেই চলে; আর্গুমেন্ট লাগলে বট জিজ্ঞেস করে।
- কমান্ড মুখস্থ রাখতে হয় না, কিন্তু আগের সব কমান্ডও আগের মতো কাজ করে।
"""
import logging
import time
from datetime import datetime, timezone

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
                           MessageEntity, Update)

import botset
from config import config
from db import set_setting

PRIORITY = 5  # সাধারণ টেক্সট হ্যান্ডলারের আগে, যাতে লেখা-ইনপুট অন্য কোথাও না যায়
router = Router()
ADMIN = F.from_user.id == config.admin_id
PRIVATE = F.chat.type == "private"
dp = None  # main.py বসায়; মেনুর কাজের বোতাম এর মধ্য দিয়ে কমান্ড চালায়
_waiting: dict = {}  # admin_id -> ("set", key) | ("cmd", "/কমান্ড", প্রম্পট)

# (সেকশন, লেখা, ধরন, মান, প্রম্পট)
#   cmd  : কমান্ডটি এখনই চালায়          ask : আর্গুমেন্ট জিজ্ঞেস করে চালায়
#   cb   : আগের বোতামের callback          info: শুধু ব্যাখ্যা দেখায়
ACTIONS = (
    ("buttons", "👁 পোস্টের বাটন প্রিভিউ", "cmd", "/buttons_preview", ""),
    ("whatsapp", "👁 পোস্টের বাটন প্রিভিউ", "cmd", "/buttons_preview", ""),
    ("whatsapp", "ℹ️ নম্বর যোগ/বদল/মুছা", "info", "",
     "নম্বরের বোতামে চেপে নতুন নম্বর লিখুন (যোগ/বদল), 🗑 চেপে মুছুন। মুছলে সেই WhatsApp বাটন সব পোস্ট ও মেনু থেকে সরে যায়। ২য় নম্বরও একইভাবে।"),
    ("buttons", "ℹ️ বাটন কীভাবে কাজ করে", "info", "",
     "অটো-পোস্ট, AI পোস্ট, /post ও অ্যালবাম — সবার নিচে এই বাটনগুলো যায়: অর্ডার নাও, বট, WhatsApp, গ্রুপ, চ্যানেল। প্রতিটি আলাদা চালু/বন্ধ করা যায় ও লেখা বদলানো যায়। শুধু অ্যাডমিন বদলাতে পারে।"),
    ("promo", "📋 অবস্থা দেখুন", "cmd", "/promo", ""),
    ("promo", "🚀 এখনই একটি করে পোস্ট", "cmd", "/promonow", ""),
    ("promo", "🧪 AI-র নমুনা দেখুন", "cmd", "/promotest", ""),
    ("promo", "📚 ব্যাকআপ পোস্টের তালিকা", "cmd", "/promos", ""),
    ("promo", "➕ ব্যাকআপ পোস্ট যোগ", "ask", "/addpromo", "পোস্টের লেখা পাঠান।"),
    ("promo", "🗑 ব্যাকআপ পোস্ট মুছুন", "ask", "/delpromo", "মোছার পোস্টের আইডি পাঠান।"),
    ("promo", "ℹ️ গ্রুপ কীভাবে সেট হবে", "info", "",
     "গ্রুপ সেট করতে: ওপরের \"গ্রুপের আইডি\" বোতামে আইডি/@নাম দিন, অথবা গ্রুপে গিয়ে অ্যাডমিন হিসেবে /setgroup লিখুন।"),
    ("react", "ℹ️ রিঅ্যাক্ট কীভাবে কাজ করে", "info", "",
     "• বট গ্রুপ ও চ্যানেল দুটোতেই অ্যাডমিন হতে হবে।\n"
     "• বটের নিজের পোস্টে পোস্ট পাঠানোর সাথে সাথেই রিঅ্যাক্ট পড়ে।\n"
     "• চ্যানেলে আপনার নিজের পোস্টেও দেয়; কমেন্ট ও গ্রুপের মেসেজে সদস্যদের লেখাতেও দেয়।\n"
     "• ইমোজি টেলিগ্রামের অনুমোদিত তালিকা থেকেই হতে হবে।"),
    ("reply", "ℹ️ উত্তর কীভাবে কাজ করে", "info", "",
     "• গ্রুপের সদস্য কিছু লিখলে বট রিপ্লাই করে উত্তর দেয় (\"কোন মেসেজে উত্তর দেবে\" থেকে বদলান)।\n"
     "• চ্যানেলে সরাসরি কেউ লিখতে পারে না; চ্যানেলের পোস্টের নিচের কমেন্ট আসে ডিসকাশন গ্রুপে, বট সেখানে উত্তর দেয়।\n"
     "• চ্যানেলে কমেন্ট চাইলে চ্যানেলে একটি ডিসকাশন গ্রুপ যুক্ত করুন এবং বটকে সেই গ্রুপে অ্যাডমিন করুন।\n"
     "• দৈনিক এআই সীমা (\"🤖 এআই\" অংশ) শেষ হলে গ্রুপে চুপ থাকে।"),
    ("mod", "🚫 নিষিদ্ধ শব্দ দেখুন", "cb", "panel:words", ""),
    ("mod", "➕ নিষিদ্ধ শব্দ যোগ", "ask", "/addword", "যে শব্দটি নিষিদ্ধ করবেন সেটি লিখুন।"),
    ("mod", "➖ নিষিদ্ধ শব্দ মুছুন", "ask", "/delword", "যে শব্দটি আবার অনুমোদন করবেন সেটি লিখুন।"),
    ("mod", "ℹ️ গ্রুপে ban/mute", "info", "",
     "গ্রুপে কারও মেসেজে রিপ্লাই দিয়ে লিখুন: /ban · /mute · /warns · /resetwarn"),
    ("shop", "📤 ZIP/পাসওয়ার্ড মেনু", "cmd", "/admin", ""),
    ("shop", "📦 সব পণ্য", "cmd", "/presets", ""),
    ("shop", "📁 প্রিসেট ফাইল", "cb", "shop:files", ""),
    ("shop", "➕ নতুন প্রিসেট", "ask", "/preset_add", "লিখুন: Category | Name | Price | Description\n(ফ্রি হলে Price 0)"),
    ("shop", "🔐 প্রিসেটের ZIP পাসওয়ার্ড", "ask", "/preset_password", "লিখুন: PRODUCT_ID পাসওয়ার্ড"),
    ("shop", "🙈 পণ্য লুকান", "ask", "/preset_hide", "পণ্যের আইডি (PRODUCT_ID) পাঠান।"),
    ("shop", "💳 অপেক্ষমাণ পেমেন্ট", "cmd", "/shop_payments", ""),
    ("shop", "✅ পেমেন্ট অনুমোদন", "ask", "/shop_approve", "পেমেন্ট আইডি (PAYMENT_ID) পাঠান।"),
    ("shop", "❌ পেমেন্ট বাতিল", "ask", "/shop_reject", "পেমেন্ট আইডি (PAYMENT_ID) পাঠান।"),
    ("shop", "🔁 আবার ডেলিভারি", "ask", "/shop_redeliver", "অর্ডারের ডাটাবেস আইডি (ORDER_DB_ID) পাঠান।"),
    ("shop", "🧾 সব অর্ডার", "cmd", "/shop_orders", ""),
    ("shop", "🔄 অর্ডারের অবস্থা বদল", "ask", "/shop_order_status", "লিখুন: ORDER_CODE Processing   (বা Cancelled)"),
    ("shop", "📊 শপ ড্যাশবোর্ড", "cmd", "/shop_dashboard", ""),
    ("shop", "🎟 কুপন তৈরি", "ask", "/coupon_add", "লিখুন: CODE | percent|fixed | VALUE | YYYY-MM-DD | MAX_USES"),
    ("shop", "🏆 পয়েন্ট দিন/কাটুন", "ask", "/shop_points", "লিখুন: USER_ID +50 কারণ   (কাটতে -50)"),
    ("shop", "⭐ VIP লেভেল", "ask", "/vip_set", "লিখুন: USER_ID Regular|Silver|Gold|VIP"),
    ("shop", "🎫 সাপোর্ট টিকিট", "cmd", "/ticket_list", ""),
    ("shop", "💬 টিকিটে উত্তর", "ask", "/ticket_reply", "লিখুন: TICKET_CODE আপনার উত্তর"),
    ("shop", "🔧 টিকিটের অবস্থা", "ask", "/ticket_status", "লিখুন: TICKET_CODE Open|In Progress|Resolved"),
    ("shop", "🕵️ অডিট লগ", "cmd", "/shop_audit", ""),
    ("shop", "🔑 পাসওয়ার্ড লগ", "cmd", "/pw_log", ""),
    ("shop", "📱 অটো-পেমেন্ট (SMS) সেটআপ", "cmd", "/smssetup", ""),
    ("shop", "📈 বিক্রি ও অ্যানালিটিক্স", "cmd", "/shop_analytics", ""),
    ("shop", "🧾 পেমেন্ট রিপোর্ট", "cmd", "/shop_payment_report", ""),
    ("shop", "📄 পেমেন্ট CSV ফাইল", "cmd", "/shop_payment_csv", ""),
    ("shop", "👑 VIP সদস্য তালিকা", "cmd", "/vip_list", ""),
    ("shop", "📖 শপ কমান্ডের সাহায্য", "cmd", "/shop_help", ""),
    ("ai", "🩺 বটের অবস্থা পরীক্ষা (/check)", "cmd", "/check", ""),
    ("ai", "🧪 এআই পরীক্ষা (কোনটা চলছে)", "cmd", "/aitest", ""),
    ("ai", "📚 শেখানো তথ্যের তালিকা", "cmd", "/ai_knowledge", ""),
    ("ai", "➕ AI-কে নতুন তথ্য শেখান", "ask", "/ai_train", "লিখুন: প্রশ্ন | উত্তর  (সব গ্রুপে; নির্দিষ্ট গ্রুপে: /ai_train CHAT_ID প্রশ্ন | উত্তর)"),
    ("ai", "🗑 শেখানো তথ্য নিষ্ক্রিয়", "ask", "/ai_forget", "তথ্যের ID পাঠান।"),
    ("ai", "✏️ AI নির্দেশনা বদল", "ask", "/ai_instruction", "AI-এর জন্য নতুন নির্দেশনা লিখুন।"),
    ("ai", "🌐 সব AI চালু/বন্ধ", "ask", "/ai_master", "on অথবা off লিখুন।"),
    ("ai", "👥 নির্দিষ্ট গ্রুপে AI চালু/বন্ধ", "ask", "/ai_group", "লিখুন: CHAT_ID on  (বা off)"),
    ("ai", "ℹ️ এআই কী দিয়ে চলে", "info", "",
     "এআই উত্তর Gemini, OpenAI-সামঞ্জস্য সেবা (Groq/OpenRouter/OpenAI) বা Claude দিয়ে হয়। যার কী দেওয়া আছে সেটি আগে, ব্যর্থ হলে পরেরটি।\n"
     "কী ওপরের বোতামে পেস্ট করুন (আপনার মেসেজটি বট মুছে দেয়) অথবা .env/Environment-এ দিন। কোনোটাই না থাকলে বট ছোট তৈরি উত্তর দেয়।\n"
     "কোনটা চলছে দেখতে নিচের \"🧪 এআই পরীক্ষা\" চাপুন।"),
    ("content", "❓ FAQ তালিকা", "cb", "panel:faq", ""),
    ("content", "➕ FAQ যোগ", "ask", "/addfaq", "লিখুন: শিরোনাম | কিওয়ার্ড,কিওয়ার্ড | উত্তর"),
    ("content", "➖ FAQ মুছুন", "ask", "/delfaq", "FAQ-এর আইডি পাঠান (তালিকায় দেখুন)।"),
    ("content", "📚 কন্টেন্ট তালিকা", "cmd", "/contents", ""),
    ("content", "➕ ক্যাটাগরি", "ask", "/addcat", "ক্যাটাগরির নাম পাঠান।"),
    ("content", "➖ ক্যাটাগরি মুছুন", "ask", "/delcat", "ক্যাটাগরির নাম পাঠান।"),
    ("content", "➕ কন্টেন্ট", "ask", "/addcontent", "লিখুন: ক্যাটাগরি | শিরোনাম | বিবরণ | https://লিংক"),
    ("content", "➖ কন্টেন্ট মুছুন", "ask", "/delcontent", "কন্টেন্টের আইডি পাঠান।"),
    ("content", "💬 মতামতের তালিকা", "cmd", "/feedbacks", ""),
    ("content", "↩️ মতামতে উত্তর", "ask", "/replyfb", "লিখুন: ID আপনার উত্তর"),
    ("data", "📊 পরিসংখ্যান", "cb", "panel:stats", ""),
    ("data", "💾 ব্যাকআপ (bot.db)", "cmd", "/backup", ""),
    ("data", "📣 সবাইকে ব্রডকাস্ট", "ask", "/broadcast", "ইনবক্সে /start দেওয়া সবাইকে যে লেখা পাঠাবেন সেটি লিখুন।"),
    ("data", "🆔 চ্যাট আইডি (/id)", "cmd", "/id", ""),
    ("data", "🧰 অ্যাডমিন প্যানেল", "cmd", "/panel", ""),
    ("data", "ℹ️ ডেটা ফেরত আনা", "info", "",
     "ব্যাকআপ ফাইলটি (bot.db) বটে পাঠিয়ে ক্যাপশনে /restore লিখুন। মেনুতে বদলানো সেটিংসহ সব ফিরে আসে।"),
    ("backup", "💾 এখনই ব্যাকআপ তৈরি", "cmd", "/backup", ""),
    ("backup", "ℹ️ ৯০ দিনের ব্যাকআপ নীতি", "info", "",
     "দৈনিক ব্যাকআপ লোকাল Persistent Storage-এ এবং অ্যাডমিনের Telegram-এ পাঠানো হয়। retention দিনের বেশি পুরোনো লোকাল কপি মুছে যায়। সার্ভার/ডিস্ক সম্পূর্ণ মুছে গেলে লোকাল কপি থাকবে না; তাই Render Persistent Disk বা অন্য স্থায়ী storage আবশ্যক।"),
    ("targets", "➕ গ্রুপ/চ্যানেল লিংক যোগ", "ask", "/target_add", "পাবলিক গ্রুপ/চ্যানেলের @username বা https://t.me/username পাঠান। প্রাইভেট ইনভাইট লিংক হলে আগে বটকে ওই চ্যাটে যুক্ত করুন।"),
    ("targets", "📋 যুক্ত গ্রুপ/চ্যানেল তালিকা", "cmd", "/target_list", ""),
    ("targets", "⚙️ আলাদা চ্যাট সেটিং বদল", "ask", "/target_toggle", "লিখুন: CHAT_ID promo|reply|reaction|moderation on|off"),
    ("targets", "🗑 গ্রুপ/চ্যানেল সরান", "ask", "/target_remove", "তালিকার CHAT_ID পাঠান।"),
    ("post", "🗓 শিডিউলের তালিকা (/queue)", "cmd", "/queue", ""),
    ("post", "🕒 লেখা-শিডিউলের তালিকা (/posts)", "cmd", "/posts", ""),
    ("post", "➕ লেখা-পোস্ট শিডিউল", "ask", "/schedule", "লিখুন: 2026-12-20 18:00 1440 | পোস্টের লেখা\n(1440 = প্রতিদিন; একবার হলে 0)"),
    ("post", "🗑 শিডিউল বাতিল (/queue)", "ask", "/cancel", "বাতিলের আইডি পাঠান।"),
    ("post", "🗑 লেখা-শিডিউল বাতিল", "ask", "/unschedule", "বাতিলের আইডি পাঠান।"),
    ("post", "ℹ️ ছবি/ভিডিও পোস্ট কীভাবে", "info", "",
     "বটের ইনবক্সে একসঙ্গে ২–১০টি ছবি/ভিডিও Album হিসেবে পাঠালে Preview আসবে; গ্রুপ/চ্যানেল/দুটো বেছে অনুমোদন দিন।\n"
     "একটি ছবি/ভিডিওর জন্য মেসেজে রিপ্লাই দিয়ে /post লিখুন।\n"
     "/post → এখনই চ্যানেলে\n/post 2026-12-20 18:00 → সময় ধরে\n/post 2026-12-20 18:00 1440 → প্রতিদিন\n"
     "বোতাম যোগ: শেষে | বোতামের নাম - https://লিংক\nফুটার ছাড়া: nofooter লিখুন।"),
)


# ---------------------------------------------------------------- দৃশ্য বানানো

def _btn(text, data):
    return InlineKeyboardButton(text=text[:60], callback_data=data)


def _rows(buttons, per_row=1):
    return [buttons[i:i + per_row] for i in range(0, len(buttons), per_row)]


def home_view():
    sec_btns = [_btn(label, f"ms:s:{key}") for key, label in botset.SECTIONS]
    rows = _rows(sec_btns, 2)
    rows.append([_btn("📋 সব সেটিং একনজরে", "ms:all")])
    rows.append([_btn("📖 সব কমান্ডের তালিকা", "ms:help")])
    status = ("⚙️ মেনু সেটিংস\n"
              "বটের সব সেটিং ও সব কাজ এখানে। অংশ বেছে নিন।\n\n"
              f"🔁 অটো-পোস্ট: {'চালু' if botset.get_bool('promo_on') else 'বন্ধ'} · প্রতি {botset.get('promo_minutes')} মিনিট\n"
              f"😍 রিঅ্যাকশন: নিজের পোস্টে {_onoff('react_posts_on')} · চ্যানেলে {_onoff('react_channel_on')} · "
              f"গ্রুপে {_onoff('react_group_on')}\n"
              f"💬 উত্তর: গ্রুপে {_onoff('reply_group_on')} · কমেন্টে {_onoff('reply_comments_on')} · ইনবক্সে {_onoff('reply_private_on')}")
    return status, InlineKeyboardMarkup(inline_keyboard=rows)


def _onoff(key) -> str:
    return "✅" if botset.get_bool(key) else "⛔"


def _section_title(sec: str) -> str:
    return dict(botset.SECTIONS).get(sec, sec)


def section_view(sec: str):
    items = [s for s in botset.SETTINGS if s.section == sec]
    lines = [_section_title(sec), "চাপ দিলে বদলায়:"]
    buttons = []
    for item in items:
        value = botset.display(item)
        if item.kind == "bool":
            on = botset.get_bool(item.key)
            buttons.append(_btn(f"{'✅' if on else '⛔'} {item.label}: {value}", f"ms:t:{item.key}"))
        elif item.kind == "choice":
            buttons.append(_btn(f"🔀 {item.label}: {value}", f"ms:c:{item.key}"))
        else:
            buttons.append(_btn(f"✏️ {item.label}: {value}", f"ms:i:{item.key}"))
            if item.key in botset.DELETABLE and botset.get(item.key):
                buttons.append(_btn(f"🗑 {item.label} মুছুন", f"ms:d:{item.key}"))
        if item.help:
            lines.append(f"• {item.label}: {item.help}")
    rows = _rows(buttons)
    acts = [(i, a) for i, a in enumerate(ACTIONS) if a[0] == sec]
    if acts:
        rows.append([_btn("— কাজ —", "ms:noop")])
        act_btns = [_btn(a[1], a[3] if a[2] == "cb" else f"ms:x:{i}") for i, a in acts]
        rows += _rows(act_btns, 2)
    rows.append([_btn("⬅️ মেনু সেটিংস", "ms:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def all_text() -> list:
    """সব সেটিংয়ের বর্তমান মান; ৪০০০ অক্ষর পার হলে ভাগ করে।"""
    chunks, cur = [], ""
    for key, label in botset.SECTIONS:
        block = f"\n{label}\n" + "".join(
            f"• {s.label}: {botset.display(s)}\n" for s in botset.SETTINGS if s.section == key)
        if len(cur) + len(block) > 3800:
            chunks.append(cur)
            cur = ""
        cur += block
    return chunks + [cur] if cur else chunks


# ---------------------------------------------------------------- কমান্ড চালানো

async def run_command(bot: Bot, chat, user, text: str, reply_id: int | None = None) -> bool:
    """মেনু থেকে একটি কমান্ড অ্যাডমিনের নিজের লেখার মতো চালায়। না পারলে False।

    reply_id: চ্যাটে সত্যিই থাকা একটি মেসেজের আইডি (মেনুর বার্তা বা অ্যাডমিনের নিজের লেখা)। কমান্ডের message.reply()
    এই মেসেজেই যায়; বানানো আইডি দিলে টেলিগ্রাম "message to be replied not found" বলে কমান্ড ব্যর্থ হতো।"""
    if dp is None:
        return False
    try:
        cmd = text.split()[0]
        msg = Message(message_id=int(reply_id or int(time.time()) % 2_000_000_000), date=datetime.now(timezone.utc),
                      chat=chat, from_user=user, text=text,
                      entities=[MessageEntity(type="bot_command", offset=0, length=len(cmd))]).as_(bot)
        await dp.feed_update(bot, Update(update_id=int(time.time() * 1000) % 2_000_000_000, message=msg))
        return True
    except Exception:
        logging.exception("মেনু থেকে কমান্ড চালানো যায়নি: %s", text)
        return False


async def _edit(query: CallbackQuery, text: str, markup):
    try:
        await query.message.edit_text(text, reply_markup=markup)
    except (TelegramAPIError, AttributeError) as e:
        if "not modified" in str(e).lower():
            return
        await query.message.answer(text, reply_markup=markup)


def _clear_waiting(uid: int):
    _waiting.pop(uid, None)


# ---------------------------------------------------------------- হ্যান্ডলার

@router.message(Command("settings", "menu_settings"), ADMIN, PRIVATE)
async def open_menu(message: Message):
    _clear_waiting(message.from_user.id)
    text, markup = home_view()
    await message.answer(text, reply_markup=markup)


def _after_change(key: str):
    """কিছু সেটিং বদলালে সময়সূচিও ঠিক করতে হয় (/promo, /promointerval-এর মতো)।"""
    if key == "promo_on" and botset.get_bool("promo_on"):
        set_setting("promo_next", str(time.time() + 30))
    elif key == "promo_minutes":
        set_setting("promo_next", str(time.time() + botset.get_int("promo_minutes") * 60))


@router.callback_query(F.data.startswith("ms:"), ADMIN)
async def click(query: CallbackQuery, bot: Bot):
    await query.answer()
    uid = query.from_user.id
    parts = query.data.split(":", 2)
    action, arg = parts[1], (parts[2] if len(parts) > 2 else "")
    if action == "noop":
        return
    _clear_waiting(uid)
    if action == "home":
        text, markup = home_view()
        return await _edit(query, text, markup)
    if action == "s":
        if arg not in dict(botset.SECTIONS):
            return
        text, markup = section_view(arg)
        return await _edit(query, text, markup)
    if action == "all":
        for chunk in all_text():
            await query.message.answer("📋 সব সেটিং" + chunk)
        return
    if action == "help":
        from panel import HELP
        return await query.message.answer(HELP)
    if action == "d":
        item = botset.BY_KEY.get(arg)
        if not item or item.key not in botset.DELETABLE:
            return
        botset.save(item.key, "")
        _after_change(item.key)
        text, markup = section_view(item.section)
        return await _edit(query, text, markup)
    if action in ("t", "c", "i"):
        item = botset.BY_KEY.get(arg)
        if not item:
            return
        if action == "t":
            botset.save(item.key, botset.OFF if botset.get_bool(item.key) else botset.ON)
            _after_change(item.key)
        elif action == "c":
            values = [v for v, _ in item.choices]
            now = botset.get(item.key)
            nxt = values[(values.index(now) + 1) % len(values)] if now in values else values[0]
            botset.save(item.key, nxt)
            _after_change(item.key)
        else:
            return await _ask_value(query, item)
        text, markup = section_view(item.section)
        return await _edit(query, text, markup)
    if action == "x":
        try:
            sec, label, kind, value, prompt = ACTIONS[int(arg)]
        except (ValueError, IndexError):
            return
        if kind == "info":
            return await query.message.answer(f"{label}\n\n{prompt}")
        if kind == "cmd":
            ok = await run_command(bot, query.message.chat, query.from_user, value, reply_id=query.message.message_id)
            if not ok:
                await query.message.answer(f"কমান্ডটি হাতে লিখুন: {value}")
            return
        if kind == "ask":
            _waiting[uid] = ("cmd", value, prompt)
            return await query.message.answer(f"{label}\n{prompt}\n\nবাতিল করতে /settings")


async def _ask_value(query: CallbackQuery, item):
    _waiting[query.from_user.id] = ("set", item.key)
    lines = [f"✏️ {item.label}", f"এখন: {botset.display(item)}"]
    if item.help:
        lines.append(item.help)
    if item.kind in ("int", "float"):
        lines.append(f"সংখ্যা লিখুন ({item.lo:g}–{item.hi:g})।")
    if item.key == "react_emojis":
        lines.append("অনুমোদিত ইমোজি: " + " ".join(botset.ALLOWED_REACTIONS))
    if item.kind == "text" and item.key not in ("react_emojis",):
        lines.append("ফাঁকা করতে - লিখুন।")
    lines.append("\nনতুন মান লিখে পাঠান। বাতিল করতে /settings")
    await query.message.answer("\n".join(lines))


def _blocked_by_other_wizard(uid: int) -> bool:
    """ZIP/পাসওয়ার্ড মেনু (admin_menu) অপেক্ষায় থাকলে তার লেখা আমরা নিই না; তাতে পাসওয়ার্ড সেটিংয়ে ঢুকবে না।"""
    try:
        import admin_menu
        return bool(admin_menu._waiting.get(uid))
    except Exception:
        return False


def _is_waiting_text(message: Message) -> bool:
    uid = message.from_user.id
    if uid not in _waiting or not message.text or message.text.startswith("/"):
        return False
    if _blocked_by_other_wizard(uid):
        _waiting.pop(uid, None)
        return False
    return True


@router.message(F.text, ADMIN, PRIVATE, _is_waiting_text)
async def take_input(message: Message, bot: Bot):
    uid = message.from_user.id
    state = _waiting[uid]
    if state[0] == "cmd":
        _waiting.pop(uid, None)
        value = message.text.strip()

        # /ai_master is a one-word On/Off setting. Do not feed a synthetic
        # Message into ai_control.master_control: its reply() would target a
        # message_id that Telegram never received, causing
        # "message to be replied not found". Update the setting directly and
        # answer the real admin message instead.
        if state[1] == "/ai_master":
            from db import get_setting, set_setting
            normalized = value.casefold()
            if normalized not in {"on", "off"}:
                current = get_setting("ai_master_on", "1") == "1"
                return await message.answer(
                    f"❌ শুধু On অথবা Off লিখুন।\\nবর্তমান AI Master: "
                    f"{'চালু' if current else 'বন্ধ'}"
                )
            set_setting("ai_master_on", "1" if normalized == "on" else "0")
            return await message.answer(
                f"✅ পুরো AI সিস্টেম {'চালু' if normalized == 'on' else 'বন্ধ'} হয়েছে।"
            )

        cmd = f"{state[1]} {value}"
        if not await run_command(bot, message.chat, message.from_user, cmd, reply_id=message.message_id):
            await message.answer(f"কমান্ডটি হাতে লিখুন: {cmd}")
        return
    item = botset.BY_KEY.get(state[1])
    if not item:
        _waiting.pop(uid, None)
        return
    ok, value, note = botset.parse(item, message.text)
    if not ok:  # ভুল হলে আবার লেখার সুযোগ; বাতিল করতে /settings
        return await message.answer(f"❌ {note}\nআবার লিখুন, বা বাতিল করতে /settings")
    _waiting.pop(uid, None)
    botset.save(item.key, value)
    _after_change(item.key)
    if item.secret:  # গোপন কী চ্যাটে পড়ে না থাকুক
        try:
            await message.delete()
        except TelegramAPIError:
            pass
    text, markup = section_view(item.section)
    await message.answer(f"✅ সেভ হয়েছে: {item.label} = {botset.display(item)}"
                         + (f"\n⚠️ {note}" if note else "") + "\n\n" + text, reply_markup=markup)
