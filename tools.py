"""সেটআপ সহায়ক ও দৈনিক রিপোর্ট + ব্যাকআপ।"""
import asyncio
import logging
import os
import time
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import FSInputFile, Message

from config import config
from db import DB_PATH, db

router = Router()
router.message.filter(F.from_user.id == config.admin_id)


@router.message(Command("id"))
async def chat_id(message: Message):
    # চ্যানেলের আইডি: চ্যানেলের পোস্ট বটে ফরওয়ার্ড করে তাতে রিপ্লাই দিয়ে /id
    origin = getattr(message.reply_to_message, "forward_origin", None)
    chat = getattr(origin, "chat", None) or message.chat
    await message.answer(f"{chat.title or 'আপনি'}: {chat.id}")


@router.message(Command("check"))
async def check(message: Message, bot: Bot):
    lines = []
    for name, cid in (("চ্যানেল", config.channel_id), ("লগ", config.log_channel_id)):
        if not cid:
            lines.append(f"➖ {name}: সেট করা নেই")
            continue
        try:
            me = await bot.get_chat_member(cid, bot.id)
            ok = me.status == "administrator"
            if ok and name == "চ্যানেল" and not getattr(me, "can_post_messages", True):
                lines.append(f"❌ {name}: অ্যাডমিন, কিন্তু 'পোস্ট করা' অনুমতি নেই")
                continue
            lines.append(f"{'✅' if ok else '❌'} {name}: {'অ্যাডমিন' if ok else 'অ্যাডমিন নয়'} ({cid})")
        except TelegramAPIError as e:
            lines.append(f"❌ {name}: {e}")
    lines.append("✅ AI উত্তর: Gemini key বসানো আছে" if os.getenv("GEMINI_API_KEY")
                 else "➖ AI উত্তর: GEMINI_API_KEY নেই, শুধু তৈরি উত্তর দেবে")
    lines.append(f"{'✅' if config.allowed_domains else '➖'} অনুমোদিত লিংক: "
                 f"{', '.join(config.allowed_domains) or 'নেই (গ্রুপে সব লিংক মোছা হবে)'}")
    await message.answer("\n".join(lines))


async def background(bot: Bot):
    while True:
        now = datetime.now(config.tz)
        key = f"report:{now:%Y-%m-%d}"
        if now.hour >= config.report_hour and not db.execute(
                "SELECT 1 FROM stats WHERE name=?", (key,)).fetchone():
            try:
                users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                feedback = db.execute("SELECT COUNT(*) FROM feedback WHERE created>?",
                                      (time.time() - 86400,)).fetchone()[0]
                text = f"📊 দৈনিক রিপোর্ট\nইউজার: {users}\nনতুন মতামত (২৪ ঘণ্টা): {feedback}"
                if config.channel_id:
                    try:
                        text += f"\nসদস্য: {await bot.get_chat_member_count(config.channel_id)}"
                    except TelegramAPIError:
                        pass  # সদস্য-সংখ্যা না পেলেও রিপোর্ট/ব্যাকআপ যাবে
                await bot.send_document(config.admin_id, FSInputFile(DB_PATH), caption=text)
                db.execute("INSERT INTO stats VALUES(?,1)", (key,))
            except TelegramAPIError as e:
                logging.warning("রিপোর্ট ব্যর্থ: %s", e)
        await asyncio.sleep(600)
