"""অ্যাডমিনের Settings মেনু থেকে Telegram group/channel পরিচালনা।"""
import re, time, logging
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.exceptions import TelegramAPIError
from config import config
from db import db

router = Router()
ADMIN = lambda m: bool(m.from_user and m.from_user.id == config.admin_id)
PRIVATE = lambda m: m.chat.type == "private"


def _parse_public_target(raw: str):
    raw = (raw or '').strip()
    m = re.fullmatch(r'(?:https?://)?(?:www\.)?t\.me/([A-Za-z0-9_]{5,})/?', raw)
    if m: return '@' + m.group(1)
    if re.fullmatch(r'@[A-Za-z0-9_]{5,}', raw): return raw
    if re.fullmatch(r'-100\d{5,}', raw): return int(raw)
    raise ValueError('সঠিক পাবলিক t.me লিংক, @username অথবা -100… Chat ID দিন।')


@router.message(Command("target_add"), ADMIN, PRIVATE)
async def target_add(message: Message, bot):
    raw = (message.text or '').partition(' ')[2].strip()
    if not raw:
        return await message.answer('ব্যবহার: /target_add https://t.me/username')
    try:
        ident = _parse_public_target(raw)
        chat = await bot.get_chat(ident)
        if chat.type not in ('group', 'supergroup', 'channel'):
            return await message.answer('❌ এটি গ্রুপ বা চ্যানেল নয়।')
        # নিশ্চিত করি বটের অন্তত প্রয়োজনীয় পোস্ট/মেসেজ অ্যাক্সেস আছে
        try:
            member = await bot.get_chat_member(chat.id, bot.id)
            if member.status not in ('administrator', 'creator'):
                return await message.answer('❌ আগে বটকে এই গ্রুপ/চ্যানেলে অ্যাডমিন করুন, তারপর আবার যোগ করুন।')
        except TelegramAPIError:
            return await message.answer('❌ বটকে চ্যাটে যুক্ত করে প্রয়োজনীয় অ্যাডমিন অনুমতি দিন, তারপর আবার চেষ্টা করুন।')
        invite = chat.invite_link or (f'https://t.me/{chat.username}' if chat.username else '')
        db.execute('''INSERT INTO managed_chats(chat_id,title,username,chat_type,invite_link,added_at)
            VALUES(?,?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title,
            username=excluded.username,chat_type=excluded.chat_type,invite_link=excluded.invite_link''',
            (chat.id, chat.title or str(chat.id), chat.username or '', chat.type, invite, time.time()))
        await message.answer(f'✅ যুক্ত হয়েছে: {chat.title}\nধরন: {chat.type}\nChat ID: {chat.id}\nপ্রতি চ্যাটের সেটিং এই মেনু থেকেই বদলাতে পারবেন।')
    except ValueError as e:
        await message.answer('❌ ' + str(e))
    except TelegramAPIError as e:
        await message.answer('❌ Telegram চ্যাটটি খুঁজে পায়নি। পাবলিক username/link দিন; প্রাইভেট চ্যাটে আগে বটকে যুক্ত করে Chat ID দিন।')
    except Exception:
        logging.exception('target_add failed')
        await message.answer('❌ যোগ করা যায়নি। লিংক ও বটের অ্যাডমিন অনুমতি পরীক্ষা করুন।')


@router.message(Command("target_list"), ADMIN, PRIVATE)
async def target_list(message: Message):
    rows = db.execute('SELECT chat_id,title,chat_type,username,promo_on,reply_on,reaction_on,moderation_on FROM managed_chats ORDER BY added_at DESC').fetchall()
    if not rows: return await message.answer('এখনো কোনো গ্রুপ/চ্যানেল যোগ করা হয়নি। Settings → গ্রুপ ও চ্যানেল ম্যানেজার → যোগ করুন।')
    out = ['📋 যুক্ত গ্রুপ ও চ্যানেল:']
    for cid,title,typ,user,promo,reply,react,mod in rows:
        out.append(f'\n• {title} ({typ})\n  ID: {cid} {("@"+user) if user else ""}\n  Promo:{"ON" if promo else "OFF"} Reply:{"ON" if reply else "OFF"} Reaction:{"ON" if react else "OFF"} Moderation:{"ON" if mod else "OFF"}')
    await message.answer('\n'.join(out)[:4000])


@router.message(Command("target_toggle"), ADMIN, PRIVATE)
async def target_toggle(message: Message):
    parts = (message.text or '').split()
    if len(parts) != 4 or parts[2] not in ('promo','reply','reaction','moderation') or parts[3].lower() not in ('on','off'):
        return await message.answer('ব্যবহার: /target_toggle CHAT_ID promo|reply|reaction|moderation on|off')
    col = {'promo':'promo_on','reply':'reply_on','reaction':'reaction_on','moderation':'moderation_on'}[parts[2]]
    cur = db.execute(f'UPDATE managed_chats SET {col}=? WHERE chat_id=?', (int(parts[3].lower()=='on'), int(parts[1])))
    await message.answer('✅ সেটিং আপডেট হয়েছে।' if cur.rowcount else '❌ এই Chat ID তালিকায় নেই।')


@router.message(Command("target_remove"), ADMIN, PRIVATE)
async def target_remove(message: Message):
    raw = (message.text or '').partition(' ')[2].strip()
    if not raw.lstrip('-').isdigit(): return await message.answer('ব্যবহার: /target_remove CHAT_ID')
    cur = db.execute('DELETE FROM managed_chats WHERE chat_id=?', (int(raw),))
    await message.answer('✅ তালিকা থেকে সরানো হয়েছে।' if cur.rowcount else '❌ এই Chat ID তালিকায় নেই।')
