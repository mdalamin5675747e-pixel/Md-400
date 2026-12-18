"""অ্যাডমিন: ZIP পাঠান → পাসওয়ার্ড যাচাই → নাম → দাম → বিবরণ (Skip) → প্রোডাক্ট।

সব ধাপ শেষ না হওয়া পর্যন্ত ডাটাবেসে কিছু লেখা হয় না, তাই Cancel করলে আগের কিছু বদলায় না।
"""
import asyncio
import html
import io
import time

import pyzipper
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import admin_menu
import commerce
import post_buttons
from config import config
from db import db, get_setting

router = Router()
PRIORITY = 5
ADMIN = F.from_user.id == config.admin_id
PRIVATE = F.chat.type == "private"
MAX_DOWNLOAD = 20 * 1024 * 1024   # Telegram Bot API-র ডাউনলোড সীমা
MAX_UNPACKED = 500 * 1024 * 1024  # zip bomb থেকে সুরক্ষা
_state = {}  # admin_id -> dict


def check_zip(data: bytes, password: str) -> str:
    """ফেরত: ok | wrong | nopassword | broken | toobig"""
    try:
        with pyzipper.AESZipFile(io.BytesIO(data)) as zf:
            files = [i for i in zf.infolist() if not i.is_dir()]
            locked = [i for i in files if i.flag_bits & 1]
            if not locked:
                return "nopassword"
            if sum(i.file_size for i in files) > MAX_UNPACKED:
                return "toobig"
            zf.setpassword(password.encode())
            try:
                for info in locked:
                    with zf.open(info) as f:
                        while f.read(1 << 20):
                            pass
            except Exception:
                return "wrong"
        return "ok"
    except Exception:
        return "broken"


def _kb(*rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows])


CANCEL = [("❌ Cancel", "wiz:cancel")]


def _step(message: Message) -> str:
    uid = message.from_user.id
    if admin_menu._waiting.get(uid) and admin_menu._waiting[uid][0] != "new":
        return ""  # অ্যাডমিন মেনুর কাজ চলছে
    return _state.get(uid, {}).get("step", "")


def _is_new_zip(message: Message) -> bool:
    waiting = admin_menu._waiting.get(message.from_user.id)
    name = (message.document.file_name or "").lower()
    return name.endswith(".zip") and not (message.caption or "").startswith("/")


@router.message(F.document, ADMIN, PRIVATE, _is_new_zip)
async def got_zip(message: Message, bot: Bot):
    uid, doc = message.from_user.id, message.document
    waiting = admin_menu._waiting.pop(uid, None)
    pid = waiting[1] if waiting and waiting[0] == "zip" else 0  # আগের প্রোডাক্টে ZIP যোগ
    _state.pop(uid, None)
    if (doc.file_size or 0) > MAX_DOWNLOAD:
        return await message.answer("❌ ZIP ২০ MB-এর বড়, তাই পাসওয়ার্ড যাচাই করা যাবে না। ছোট ZIP দিন।")
    try:
        buf = await bot.download(doc.file_id)
    except TelegramAPIError:
        return await message.answer("❌ ফাইলটি ডাউনলোড করা যায়নি। আবার পাঠান।")
    data = buf.read()
    state = check_zip(data, "")
    if state == "nopassword":
        return await message.answer("❌ এই ZIP-এ পাসওয়ার্ড নেই। পাসওয়ার্ড দেওয়া ZIP পাঠান।")
    if state in ("broken", "toobig"):
        return await message.answer("❌ ZIP ফাইলটি খোলা যাচ্ছে না বা অতিরিক্ত বড়।")
    _state[uid] = {"step": "password", "data": data, "file_id": doc.file_id, "file_name": doc.file_name, "pid": pid}
    await message.answer("🔐 এই ZIP-এর পাসওয়ার্ড লিখে পাঠান।", reply_markup=_kb(CANCEL))


@router.message(F.text, ADMIN, PRIVATE, lambda m: bool(_step(m)) and not m.text.startswith("/"))
async def got_text(message: Message):
    uid = message.from_user.id
    s, text = _state[uid], message.text.strip()
    step = s["step"]
    if step == "password":
        try:
            await message.delete()  # চ্যাটে পাসওয়ার্ড না থাকুক
        except TelegramAPIError:
            pass
        result = await asyncio.to_thread(check_zip, s["data"], text)
        if _state.get(uid) is not s:  # যাচাই চলাকালে Cancel হয়েছে
            return
        if result != "ok":
            return await message.answer("❌ পাসওয়ার্ড ভুল। আবার লিখুন।", reply_markup=_kb(CANCEL))
        s.pop("data")
        s["password"] = text
        if s["pid"]:  # আগের প্যাক: শুধু দাম লাগবে
            s["step"] = "price"
            return await message.answer("✅ পাসওয়ার্ড সঠিক।\n💰 দাম লিখুন (ফ্রি হলে 0)।", reply_markup=_kb(CANCEL))
        s["step"] = "name"
        return await message.answer("✅ পাসওয়ার্ড সঠিক।\n📝 প্রোডাক্টের নাম লিখুন।", reply_markup=_kb(CANCEL))
    if step == "name":
        s.update(name=text[:100], step="price")
        return await message.answer("💰 দাম লিখুন (ফ্রি হলে 0)।", reply_markup=_kb(CANCEL))
    if step == "price":
        try:
            price = float(text)
            if not 0 <= price < 1e7:
                raise ValueError
        except ValueError:
            return await message.answer("শুধু সংখ্যা লিখুন, যেমন 0 বা 150।", reply_markup=_kb(CANCEL))
        s["price"] = price
        if s["pid"]:
            _state.pop(uid)
            pid = s["pid"]
            db.execute("UPDATE shop_products SET file_id=?,file_name=?,price=?,is_free=? WHERE id=?",
                       (s["file_id"], s["file_name"], price, int(price == 0), pid))
            admin_menu.save_password(uid, pid, s["password"])
            return await message.answer(
                f"✅ ZIP ও দাম যুক্ত হয়েছে।\n\n{post_text(pid)}", parse_mode="HTML",
                reply_markup=_kb([("📢 চ্যানেল ও গ্রুপে পোস্ট করুন", f"wiz:post:{pid}")]))
        s["step"] = "desc"
        return await message.answer("📄 বিবরণ লিখুন, অথবা Skip চাপুন।",
                                    reply_markup=_kb([("⏭ Skip", "wiz:skip")], CANCEL))
    await _save(message, uid, text)


async def _save(message: Message, uid: int, desc: str):
    s = _state.pop(uid)
    cur = db.execute(
        "INSERT INTO shop_products(category,name,description,price,is_free,file_id,file_name,created) "
        "VALUES('Preset',?,?,?,?,?,?,?)",
        (s["name"], desc[:2500], s["price"], int(s["price"] == 0), s["file_id"], s["file_name"], time.time()))
    pid = cur.lastrowid
    admin_menu.save_password(uid, pid, s["password"])
    await message.answer(f"✅ প্রোডাক্ট তৈরি হয়েছে। ID: {pid}\n\n{post_text(pid)}", parse_mode="HTML",
                         reply_markup=_kb([("📢 চ্যানেল ও গ্রুপে পোস্ট করুন", f"wiz:post:{pid}")]))


def post_text(pid: int) -> str:
    row = db.execute("SELECT name,description,price,is_free FROM shop_products WHERE id=? AND active=1 AND (is_free=1 OR price>0)",
                     (pid,)).fetchone()
    if not row:
        return ""
    name, desc, price, free = row
    cost = "সম্পূর্ণ ফ্রি" if free or price <= 0 else f"৳{price:,.0f}"
    desc = (desc or "").strip()[:600]
    return ("✨🔥 <b>NEW PRESET</b> 🔥✨\n━━━━━━━━━━━━━━\n"
            f"🎨 <b>{html.escape(name)}</b>\n"
            f"💰 দাম: <b>{cost}</b>\n"
            + (f"\n📝 {html.escape(desc)}\n" if desc else "")
            + "━━━━━━━━━━━━━━\n👇 অর্ডার করতে নিচের বোতাম চাপুন")


@router.callback_query(F.data.startswith("wiz:"), ADMIN)
async def wizard_click(query: CallbackQuery, bot: Bot):
    await query.answer()
    uid, parts = query.from_user.id, query.data.split(":")
    if parts[1] == "cancel":
        done = _state.pop(uid, None)
        return await query.message.answer("❌ বাতিল হয়েছে। কিছু সেভ হয়নি।" if done else "চলমান কোনো কাজ নেই।")
    if parts[1] == "skip":
        if _state.get(uid, {}).get("step") == "desc":
            await _save(query.message, uid, "")
        return
    if parts[1] == "post":
        pid = int(parts[2])
        text = post_text(pid)
        if not text:
            return await query.message.answer("প্রোডাক্টটি আর নেই।")
        keys = await post_buttons.markup(bot, start=f"p_{pid}")
        chats = {"চ্যানেল": config.channel_id, "গ্রুপ": get_setting("group_id") or config.group_id}
        result = []
        for label, chat in chats.items():
            if not chat:
                continue
            try:
                await bot.send_message(chat, text, parse_mode="HTML", reply_markup=keys)
                result.append(f"✅ {label}")
            except TelegramAPIError as exc:
                result.append(f"❌ {label}: {exc}")
        await query.message.answer("\n".join(result) or "চ্যানেল বা গ্রুপ সেট করা নেই।")


@router.message(CommandStart(deep_link=True), PRIVATE, F.text.regexp(r"^/start(@\w+)? (shop|p_\d+)$"))
async def from_post(message: Message, command: CommandObject):
    commerce._profile(message.from_user)
    if command.args.startswith("p_"):
        pid = int(command.args[2:])
        text = post_text(pid)
        if text:
            return await message.answer(text, parse_mode="HTML",
                                        reply_markup=_kb([("🛒 Order Now", f"shop:buy:{pid}")]))
    await message.answer("🛍 Preset Catalog:", reply_markup=commerce._catalog())
