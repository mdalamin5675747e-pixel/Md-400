# -*- coding: utf-8 -*-
"""Lightroom preset sales assistant: এআই অংশ শুধু Google Gemini (GEMINI_API_KEY) ব্যবহার করে; key না থাকলে লোকাল উত্তর।"""
from __future__ import annotations

import logging
import os
import re
import time
import threading
from pathlib import Path

from filters import contains_word
from db import db

BASE_DIR = Path(__file__).resolve().parent
MAX_INPUT_CHARS = 1000
REACTION_COOLDOWN = 60
ADMIN_WHATSAPP = (os.getenv("ADMIN_WHATSAPP") or "01752734229").strip()
_history: dict[int, list[tuple[str, str]]] = {}
_last_reaction: dict[int, float] = {}
_lock = threading.Lock()
MEMORY_DAYS = 90
_memory_writes = 0

def _load_persistent_history(chat_id: int, limit: int = 10):
    """90 দিনের কথোপকথন ডেটাবেস থেকে আনে; expired তথ্য ছাড়া কিছু মুছে না।"""
    now = time.time()
    rows = db.execute("SELECT role,content FROM ai_memory WHERE chat_id=? AND expires>? ORDER BY created DESC LIMIT ?",
                      (int(chat_id), now, limit * 2)).fetchall()
    rows.reverse()
    result = []
    for i in range(0, len(rows) - 1, 2):
        if rows[i][0] == "user" and rows[i+1][0] == "model":
            result.append((rows[i][1], rows[i+1][1]))
    return result[-limit:]

def _save_persistent_turn(chat_id: int, question: str, answer: str):
    global _memory_writes
    now, expiry = time.time(), time.time() + MEMORY_DAYS * 86400
    db.execute("INSERT INTO ai_memory(chat_id,role,content,created,expires) VALUES(?,?,?,?,?)",
               (int(chat_id), "user", question[:MAX_INPUT_CHARS], now, expiry))
    db.execute("INSERT INTO ai_memory(chat_id,role,content,created,expires) VALUES(?,?,?,?,?)",
               (int(chat_id), "model", answer[:4000], now + 0.001, expiry))
    _memory_writes += 1
    if _memory_writes % 100 == 0:
        db.execute("DELETE FROM ai_memory WHERE expires<=?", (now,))

_PRICE_RE = re.compile(
    r"দাম|দর(?!কার)|মূল্য|মুল্য|টাকা|প্রাইস|রেট|কত\s*(পড়|লাগ|হবে|করে)|"
    r"price|cost|how much|\brate\b|\bdam\b|\bdaam\b|\btaka\b|\bkoto\b|\bpricing\b|discount|payment",
    re.IGNORECASE,
)


def _normalize_question(text: str) -> str:
    """বাংলা/ইংরেজি প্রশ্নের সহজ whitespace ও punctuation-normalized রূপ।"""
    value = (text or "").casefold().strip()
    value = re.sub(r"[^\w\u0980-\u09ff]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())[:300]


def _trained_answer(chat_id: int, text: str) -> str:
    """প্রথমে নির্দিষ্ট গ্রুপের জ্ঞান, তারপর global জ্ঞান; কেবল শক্ত exact match।"""
    from db import db
    normalized = _normalize_question(text)
    if not normalized:
        return ""
    rows = db.execute(
        "SELECT question,answer FROM ai_knowledge WHERE active=1 AND scope_chat_id IN (?,0) "
        "ORDER BY CASE WHEN scope_chat_id=? THEN 0 ELSE 1 END, id DESC LIMIT 300",
        (int(chat_id), int(chat_id)),
    ).fetchall()
    for question, answer in rows:
        if normalized == _normalize_question(question):
            return answer
    return ""


def _identity_step(chat_id: int, user_id: int, text: str) -> str:
    """সরাসরি পরিচয়-প্রশ্নের নির্ধারিত ৩-ধাপের উত্তর; ৩য়বার সত্য পরিচয়।"""
    from db import db
    row = db.execute("SELECT count FROM ai_identity_counts WHERE chat_id=? AND user_id=?",
                     (int(chat_id), int(user_id))).fetchone()
    count = (row[0] if row else 0) + 1
    db.execute("INSERT INTO ai_identity_counts(chat_id,user_id,count) VALUES(?,?,?) "
               "ON CONFLICT(chat_id,user_id) DO UPDATE SET count=excluded.count",
               (int(chat_id), int(user_id), count))
    if count == 1:
        return "আমি Max—প্রিসেট ও দোকানের কাজে সাহায্য করি। আর কী জানতে চান?"
    if count == 2:
        return "আরে বাদ দাও না! 😊"
    return identity_message()


def _ai_enabled(chat_id: int) -> bool:
    from db import get_setting
    if get_setting("ai_master_on", "1") != "1":
        return False
    scoped = get_setting(f"ai_group_{int(chat_id)}")
    return scoped != "0"


def _custom_instruction() -> str:
    from db import get_setting
    return (get_setting("ai_custom_instruction", "") or "").strip()[:2000]


def _wa_number() -> str:
    """অ্যাডমিনের নম্বরটি কাস্টমারকে দেখানোর উপযোগী করে ফেরত দেয়।"""
    digits = re.sub(r"\D", "", ADMIN_WHATSAPP)
    if digits.startswith("880"):
        return "0" + digits[3:]
    return digits


def _wa_link() -> str:
    digits = re.sub(r"\D", "", ADMIN_WHATSAPP)
    if digits.startswith("0"):
        digits = "880" + digits[1:]
    return "https://wa.me/" + digits if digits else ""


_CONTACT_RE = re.compile(
    r"নিজের?\s*(?:ফোন|মোবাইল|হোয়াটসঅ্যাপ|হোয়াটসঅ্যাপ)|"
    r"(?:ফোন|মোবাইল|হোয়াটসঅ্যাপ|হোয়াটসঅ্যাপ|whatsapp|যোগাযোগ|contact)\s*(?:নম্বর|নাম্বার|number|করব|করতে)|"
    r"(?:নম্বর|নাম্বার)\s*(?:দিন|দাও|দিবেন|পাব|কী|কি|টা|number)|"
    r"\b(?:phone number|mobile number|whatsapp number|contact number|your number)\b|"
    r"\b(?:phone|mobile|whatsapp|contact)\b|"
    # SMS / কল / নাম্বার চাইলেও একই WhatsApp নম্বর দেওয়া হবে
    r"\b(?:sms|text me|call me|call)\b|এস\s?এম\s?এস|টেক্সট|ফোন|কল\s*(?:করব|করতে|দিব|দিতে|করি)|"
    r"(?:আপনার|তোমার|তোমাদের|আপনাদের|ওনার|উনার|অ্যাডমিনের|এডমিনের|মালিকের|ম্যাক্সের|admin|owner|apnar|tomar|apnader)\s*(?:নম্বর|নাম্বার|নাম্বারটা|নম্বরটা|number|nombor|nambar|no\b)|"
    r"(?:নম্বর|নাম্বার|nambar|number)\s*(?:টা)?\s*(?:দাও|দেন|দেও|পাঠান|পাঠাও|লাগবে|চাই|dao|den|din|chai)|"
    r"^\s*(?:নম্বর|নাম্বার|number|nambar)\s*[?؟]?\s*$", re.IGNORECASE,
)


_IDENTITY_TERMS = r"(?:মানুষ|মানুষ|manush|human|person|robot|রোবট|বট|bot|এআই|এ\s?আই|ai|chatgpt|real)"
_IDENTITY_RE = re.compile(
    r"(?:আপনি|তুমি|আপনারা|তুই|apni|tumi|you|u|r u|are you|this is)\s*(?:কি|কী|ki|a|an|just a)?\s*(?:একজন|একটা|একটি|কোনো|কোন)?\s*" + _IDENTITY_TERMS + r"|"
    + _IDENTITY_TERMS + r"\s*(?:নাকি|না কি|naki|or)\s*" + _IDENTITY_TERMS + r"|"
    r"(?:মানুষ|মানুষ|human|real person)\s*(?:নাকি|না কি|naki|or|কি|কী)\s*(?:বট|রোবট|এআই|bot|ai|robot|machine)|"
    r"talking to a (?:bot|human|person|robot)|মানুষের সাথে কথা|সত্যিকারের মানুষ|আসল মানুষ|আসলেই মানুষ", re.IGNORECASE,
)


_AI_LABEL_RE = re.compile(
    r"(আমি\s+Max|I(?:'|’)?m\s+Max|I\s+am\s+Max)\s*,?\s*(?:একটি|একজন|এক জন|an?)?\s*"
    r"(?:AI|A\.I\.|এআই|এ\s?আই|কৃত্রিম\s+বুদ্ধিমত্তা(?:র)?)\s*(?:সহকারী|অ্যাসিস্ট্যান্ট|assistant|বট|bot)?",
    re.IGNORECASE,
)


def strip_ai_label(answer: str) -> str:
    """Gemini নিজে থেকে 'আমি Max, একটি AI সহকারী' বললে ওই অংশ বাদ দেয় (কেউ সরাসরি জিজ্ঞেস করলে identity_message() আলাদাভাবে সত্যি বলে)।"""
    return _AI_LABEL_RE.sub(r"\1", answer or "")


def is_identity_question(text: str) -> bool:
    return bool(_IDENTITY_RE.search(text or ""))


def identity_message() -> str:
    link = _wa_link()
    return ("আমি Max, এই Lightroom Preset Shop-এর একটি এআই সহকারী, মানুষ নই। "
            "প্রিসেট নিয়ে প্রশ্নের উত্তর দিতে পারি। দাম বা অর্ডার নিশ্চিত করতে চাইলে সরাসরি অ্যাডমিনকে মেসেজ করুন"
            + (f": {link}" if link else "।"))


def is_contact_question(text: str) -> bool:
    return bool(_CONTACT_RE.search(text or ""))


def contact_message() -> str:
    number = _wa_number()
    link = _wa_link()
    if number:
        return f"অ্যাডমিনের নম্বর (WhatsApp): {number}\nSMS/কল নয়, WhatsApp-এ মেসেজ করলে দ্রুত উত্তর পাবেন।" + (f"\n{link}" if link else "")
    return "অ্যাডমিনের যোগাযোগের নম্বর এখনো সেট করা হয়নি।"


def _price_lines() -> str:
    from db import db
    """অ্যাডমিন যে দাম দিয়েছেন, শুধু সেটাই (ডাটাবেস থেকে)।"""
    rows = db.execute("SELECT name,price,is_free FROM shop_products WHERE active=1 AND (is_free=1 OR price>0) "
                      "ORDER BY id LIMIT 30").fetchall()
    return "\n".join(f"{n} — " + ("ফ্রি" if free else f"৳{p:,.0f}") for n, p, free in rows)


def price_redirect_message() -> str:
    number = _wa_number()
    link = _wa_link()
    prices = _price_lines()
    head = ("আমাদের প্যাকের দাম:\n" + prices + "\n\n") if prices else ""
    if number:
        return head + f"অর্ডার বা পেমেন্টের তথ্য জানতে অ্যাডমিনের WhatsApp নম্বর: {number}" + (f"\nমেসেজ করুন: {link}" if link else "")
    return head + "অর্ডার বা পেমেন্টের তথ্য জানতে অনুগ্রহ করে অ্যাডমিনের সঙ্গে যোগাযোগ করুন।"


def is_price_question(text: str) -> bool:
    return bool(_PRICE_RE.search(text or ""))


def _unfilled(line: str) -> bool:
    """'লেবেল: (উদাহরণ লেখা)' বা 'লেবেল:' ফাঁকা থাকলে সেই লাইন এখনও পূরণ করা হয়নি।"""
    _, sep, value = line.partition(":")
    value = value.strip()
    return bool(sep) and (not value or (value.startswith("(") and value.endswith(")")))


def _product_info(filled_only: bool = False) -> str:
    path = BASE_DIR / "product_info.txt"
    try:
        lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
    except OSError:
        return ""
    return "\n".join(l for l in lines if not (filled_only and _unfilled(l)))


def _product_answer() -> str:
    info = _product_info()
    if not info:
        return "আমাদের Lightroom preset সম্পর্কে বিস্তারিত তথ্য এখনো যোগ করা হয়নি। অনুগ্রহ করে অ্যাডমিনের সঙ্গে যোগাযোগ করুন।"
    # Keep the answer grounded in the seller-provided product facts.
    facts = []
    for line in info.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if not value or any(marker in value.lower() for marker in ("(যেমন", "(মোবাইল", "(সংখ্যা", "(পেমেন্ট", "(সংক্ষেপ", "(থাকলে", "লিখুন")):
            continue
        facts.append(f"{key.strip()}: {value}")
    if not facts:
        return "আমার কাছে থাকা Lightroom Preset-এর তথ্য এখনো সম্পূর্ণভাবে যোগ করা হয়নি। নির্দিষ্ট তথ্য অ্যাডমিন নিশ্চিত করবেন।"
    return "আমার কাছে যেসব Lightroom Preset পাওয়া যায়, তার তথ্য:\n" + "\n".join(facts[:6])


def _reply_for(text: str) -> str:
    q = (text or "").strip().lower()
    if not q:
        return "আপনার প্রশ্নটি লিখে পাঠান।"
    if is_identity_question(q):
        return identity_message()
    if is_contact_question(q):
        return contact_message()
    if is_price_question(q):
        return price_redirect_message()
    if contains_word(q, ("hello", "hi", "হ্যালো", "হাই", "আসসালামু", "সালাম", "আসসালামু আলাইকুম")):
        return "ওয়ালাইকুমুস সালাম! ❤️ আমি Max। Max Lightroom Preset Shop-এ স্বাগতম। কীভাবে সাহায্য করতে পারি?" if any(k in q for k in ("আসসালামু", "সালাম")) else "হ্যালো! ❤️ আমি Max। Max Lightroom Preset Shop-এ স্বাগতম। কীভাবে সাহায্য করতে পারি?"
    if any(k in q for k in ("কতগুলো", "কত গুলো", "কয়টা", "কয়টা", "কতটি", "how many", "number of presets")):
        for line in _product_info().splitlines():
            key, _, value = line.partition(":")
            value = value.strip()
            if "কয়টি প্রিসেট" in key and value and not value.startswith("("):
                return f"{key.strip()}: {value}"
        return "এক প্যাকে কয়টি প্রিসেট, সেই তথ্য এখনো যোগ করা হয়নি। অনুগ্রহ করে অ্যাডমিনের সঙ্গে যোগাযোগ করে নিশ্চিত হয়ে নিন।"
    if any(k in q for k in ("প্রিসেট কী", "preset ki", "what is a preset", "what are presets", "preset মানে")):
        return ("Lightroom preset হলো আগে থেকে তৈরি করা এডিটিং সেটিংসের সমষ্টি। এটি ছবিতে দ্রুত একটি নির্দিষ্ট রঙ ও টোনের লুক দিতে সাহায্য করে। "
                "ছবিভেদে Exposure ও White Balance সামান্য ঠিক করতে হতে পারে।")
    if any(k in q for k in ("ইনস্টল", "install", "ব্যবহার", "use kor", "কিভাবে লাগাব", "how to use", "apply preset")):
        return ("সাধারণভাবে Lightroom-এ প্রিসেট যোগ করার পর একটি ছবি খুলে Presets অংশ থেকে পছন্দের প্রিসেট বেছে নেওয়া যায়। "
                "তবে আপনার ফাইলের ধরন ও Lightroom সংস্করণ অনুযায়ী ধাপ আলাদা হতে পারে। নির্দিষ্ট নির্দেশনার জন্য অ্যাডমিনের দেওয়া প্যাকের তথ্য দেখুন।")
    if any(k in q for k in ("কী কী", "কি কি", "কোন ধরনের", "ধরন", "প্যাক", "কয়টা", "কয়টা", "কতগুলো", "কত গুলো", "mobile", "desktop", "মোবাইল", "ডেস্কটপ", "ডেলিভারি", "রিফান্ড", "refund", "delivery")):
        return _product_answer()
    if any(k in q for k in ("অর্ডার", "কিনতে", "কিনব", "নিতে চাই", "buy", "order", "purchase")):
        text = "অর্ডার করতে /start থেকে Preset Catalog খুলে পছন্দের Preset বেছে নিন।"
        return text + ("\nপ্রয়োজনে WhatsApp: " + _wa_link() if ADMIN_WHATSAPP else "")
    if any(k in q for k in ("ধন্যবাদ", "thanks", "thank you", "ভালো", "nice", "great")):
        return "আপনাকে স্বাগতম! 😊 Lightroom preset নিয়ে আর কোনো প্রশ্ন থাকলে লিখুন।"
    return ("আমি Max। Lightroom preset সম্পর্কে সাহায্য করতে পারি। প্রিসেট কী, কীভাবে ব্যবহার বা ইনস্টল করবেন, "
            "অথবা প্যাকের তথ্য জানতে প্রশ্ন করুন। নির্দিষ্ট পণ্যের তথ্য না থাকলে অ্যাডমিন নিশ্চিত করবেন।")


def _is_english(text: str) -> bool:
    latin = sum(1 for ch in (text or '') if ('a' <= ch.lower() <= 'z'))
    bengali = sum(1 for ch in (text or '') if '\u0980' <= ch <= '\u09ff')
    banglish = ("apnar", "tomar", "nambar", "number dao", "number den", "dao", "den", "din", "koto", "kivabe", "kothay", "ache", "pabo", "chai", "ki ", "keno", "bhalo")
    return latin >= 3 and latin > bengali and not any(x in (text or '').lower() for x in banglish)

def _english_local_reply(text: str, fallback: str) -> str:
    """Gemini unavailable হলে সাধারণ ইংরেজি প্রশ্নে অন্তত ইংরেজিতে উত্তর।"""
    q = (text or '').lower()
    if any(x in q for x in ('hello','hi','hey','good morning','good evening')):
        return "Hello! ❤️ Welcome to Max Lightroom Preset Shop. How can I help you?"
    if any(x in q for x in ('price','cost','how much','payment')):
        return "For the latest preset prices and payment details, please contact the shop admin. I don't want to give you outdated information."
    if any(x in q for x in ('order','buy','purchase')):
        return "To place an order, open /start and choose a preset from the catalog. If you need help, contact the shop admin."
    if any(x in q for x in ('who are you','are you a bot','are you human','are you ai')):
        return "I'm Max, an AI assistant for this Lightroom Preset Shop. I'm not a human."
    if any(x in q for x in ('thank','thanks')):
        return "You're welcome! 😊 Let me know if you have any other questions about Lightroom presets."
    return "I'm Max. I can help with Lightroom presets, installation, usage, and shop information. For exact product or payment details, please contact the admin."

def get_ai_reply(chat_id: int, text: str) -> str:
    """Compatibility function retained from the supplied module; uses local rules only."""
    text = (text or "").strip()[:MAX_INPUT_CHARS]
    if not text:
        return ""
    answer = _reply_for(text)
    if _is_english(text) and not is_identity_question(text) and not is_contact_question(text):
        answer = _english_local_reply(text, answer)
    with _lock:
        history = _history.setdefault(int(chat_id), [])
        history.append((text, answer))
        del history[:-5]
    _save_persistent_turn(chat_id, text, answer)
    return answer


def _live_catalog() -> str:
    """ডাটাবেসের চালু পণ্য ও দাম, যাতে এআই পুরনো দাম না বলে।"""
    from db import db
    rows = db.execute("SELECT name,price FROM shop_products WHERE active=1 AND (is_free=1 OR price>0) ORDER BY id DESC LIMIT 30").fetchall()
    if not rows:
        return ""
    return "\nএখনকার পণ্য ও দাম (ওপরের তথ্যের সঙ্গে না মিললে এটাই সঠিক):\n" + "\n".join(
        f"- {name}: {'ফ্রি' if price <= 0 else f'{price:.0f} টাকা'}" for name, price in rows)


# ---------------------------------------------------------------------------
# বহু-প্রোভাইডার এআই: একটি ব্যর্থ হলে পরেরটি; সবই ব্যর্থ হলে '' (তখন লোকাল উত্তর)।
#   gemini  : GEMINI_API_KEY (বা মেনুর কী)            — মডেল ব্যর্থ হলে বৈধ মডেলের তালিকা ঘুরে দেখে
#   openai  : যেকোনো OpenAI-সামঞ্জস্য সেবা (OpenAI, Groq, OpenRouter, DeepSeek, Together ...)
#   claude  : Anthropic Claude (ANTHROPIC_API_KEY)
# কী/মডেল/ঠিকানা .env থেকে বা অ্যাডমিনের /settings → 🤖 এআই থেকে; মেনুর মান আগে।
# ---------------------------------------------------------------------------
GEMINI_FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite", "gemini-1.5-flash")
PROVIDER_ORDER = ("gemini", "openai", "claude")
_bad_models: dict = {}  # মডেল -> কখন ব্যর্থ (৬০০ সেকেন্ড এড়িয়ে চলবে)


def _conf(setting_key: str, env_name: str, default: str = "") -> str:
    """মেনুতে সেভ করা মান আগে, না থাকলে .env, না থাকলে ডিফল্ট।"""
    try:
        from db import get_setting
        saved = (get_setting(setting_key) or "").strip()
    except Exception:
        saved = ""
    return saved or (os.getenv(env_name) or "").strip() or default


def _gemini_key() -> str:
    return _conf("gemini_key", "GEMINI_API_KEY")


def _openai_cfg() -> tuple:
    key = _conf("ai_openai_key", "AI_API_KEY") or _conf("", "OPENAI_API_KEY")
    base = (_conf("ai_openai_base", "AI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
    model = _conf("ai_openai_model", "AI_MODEL", "gpt-4o-mini")
    return key, base, model


def _claude_cfg() -> tuple:
    return _conf("ai_claude_key", "ANTHROPIC_API_KEY"), _conf("ai_claude_model", "CLAUDE_MODEL", "claude-haiku-5-5")


def configured_providers() -> list:
    """যেসব প্রোভাইডারের কী দেওয়া আছে, মেনুর বাছাই অনুযায়ী সাজানো।"""
    have = {"gemini": bool(_gemini_key()), "openai": bool(_openai_cfg()[0]), "claude": bool(_claude_cfg()[0])}
    try:
        from db import get_setting
        chosen = (get_setting("ai_provider") or "auto").strip()
    except Exception:
        chosen = "auto"
    order = PROVIDER_ORDER if chosen == "auto" or chosen not in PROVIDER_ORDER else (
        (chosen,) + tuple(p for p in PROVIDER_ORDER if p != chosen))
    return [p for p in order if have[p]]


def ai_available() -> bool:
    return bool(configured_providers())


def _split_history(contents: list) -> list:
    """Gemini-ধাঁচের contents -> [{role, text}] (role: user|assistant)।"""
    out = []
    for c in contents:
        role = "assistant" if c.get("role") == "model" else "user"
        out.append({"role": role, "text": "".join(p.get("text", "") for p in c.get("parts", []))})
    return out


async def _openai_generate(system: str, contents: list, temperature=None) -> str:
    import aiohttp
    key, base, model = _openai_cfg()
    messages = [{"role": "system", "content": system}] + [
        {"role": m["role"], "content": m["text"]} for m in _split_history(contents)]
    payload = {"model": model, "messages": messages, "max_tokens": 900}
    if temperature is not None:
        payload["temperature"] = temperature
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
        async with session.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                                json=payload) as response:
            data = await response.json(content_type=None)
            if response.status != 200:
                raise RuntimeError(f"OpenAI-compatible {response.status}: {str(data)[:200]}")
    return (data["choices"][0]["message"].get("content") or "").strip()


async def _claude_generate(system: str, contents: list, temperature=None) -> str:
    import aiohttp
    key, model = _claude_cfg()
    msgs = _split_history(contents)
    # Claude-এ প্রথম মেসেজ user হতে হয় এবং role পালাক্রমে
    merged = []
    for m in msgs:
        if merged and merged[-1]["role"] == m["role"]:
            merged[-1]["content"] += "\n" + m["text"]
        else:
            merged.append({"role": m["role"], "content": m["text"]})
    while merged and merged[0]["role"] != "user":
        merged.pop(0)
    payload = {"model": model, "max_tokens": 900, "system": system, "messages": merged}
    if temperature is not None:
        payload["temperature"] = min(float(temperature), 1.0)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
        async with session.post("https://api.anthropic.com/v1/messages",
                                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                                json=payload) as response:
            data = await response.json(content_type=None)
            if response.status != 200:
                raise RuntimeError(f"Claude {response.status}: {str(data)[:200]}")
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()


async def test_provider(name: str) -> str:
    """একটি প্রোভাইডারকে ছোট প্রশ্ন পাঠিয়ে দেখে (/aitest-এর জন্য); ব্যর্থ হলে ত্রুটি ছোড়ে।"""
    system = "তুমি Max। এক লাইনে বাংলায় ছোট শুভেচ্ছা দাও।"
    contents = [{"role": "user", "parts": [{"text": "হ্যালো"}]}]
    if name == "gemini":
        return await _gemini_generate(_gemini_key(), system, contents)
    if name == "openai":
        return await _openai_generate(system, contents)
    return await _claude_generate(system, contents)


async def generate_text(system: str, contents: list, temperature=None) -> str:
    """চালু থাকা প্রোভাইডার একে একে চেষ্টা করে প্রথম সফল উত্তর দেয়; সব ব্যর্থ হলে ''।"""
    for name in configured_providers():
        try:
            if name == "gemini":
                text = await _gemini_generate(_gemini_key(), system, contents, temperature=temperature)
            elif name == "openai":
                text = await _openai_generate(system, contents, temperature)
            else:
                text = await _claude_generate(system, contents, temperature)
            if text:
                return text
        except Exception as exc:
            logging.warning("এআই প্রোভাইডার %s ব্যর্থ: %s", name, exc)
    return ""


async def _gemini_generate(key: str, system: str, contents: list, temperature=None) -> str:
    import aiohttp

    try:
        from db import get_setting
        saved = (get_setting("gemini_model") or "").strip()
    except Exception:
        saved = ""
    first = saved or os.getenv("GEMINI_MODEL") or GEMINI_FALLBACK_MODELS[0]
    models = [first] + [m for m in GEMINI_FALLBACK_MODELS if m != first]
    now = time.monotonic()
    models = [m for m in models if now - _bad_models.get(m, -1e9) > 600] or models[:1]
    payload = {"system_instruction": {"parts": [{"text": system}]}, "contents": contents}
    if temperature is not None:
        payload["generationConfig"] = {"temperature": temperature}
    last_error = "Gemini: মডেল নেই"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
        for model in models:
            async with session.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key},
                json=payload,
            ) as response:
                data = await response.json(content_type=None)
                if response.status == 200:
                    try:
                        parts = data["candidates"][0]["content"]["parts"]
                    except (KeyError, IndexError, TypeError):
                        last_error = f"Gemini {model}: ফাঁকা উত্তর"
                        continue
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                    if text:
                        return text
                    last_error = f"Gemini {model}: ফাঁকা উত্তর"
                    continue
                last_error = f"Gemini {response.status} ({model}): {(data.get('error') or {}).get('message', '')}"
                if response.status in (400, 403, 404):  # ভুল/অচল মডেল বা কী: এই মডেল কিছুক্ষণ এড়াই
                    _bad_models[model] = time.monotonic()
                if response.status in (401, 403) and "API key" in last_error:
                    break  # কী-ই ভুল; অন্য মডেলে লাভ নেই
    raise RuntimeError(last_error)


async def _ask_gemini(key: str, history, text: str) -> str:
    """নামটি আগের মতোই; ভেতরে এখন সব প্রোভাইডার চেষ্টা হয় (key আর লাগে না, সামঞ্জস্যের জন্য রাখা)।"""
    system = (
        "তোমার নাম Max। স্বাভাবিক, আন্তরিক ও সংক্ষিপ্তভাবে কথোপকথন চালাও; আগের কথার প্রসঙ্গ মনে রেখে উত্তর দাও। ব্যবহারকারীর সর্বশেষ বার্তার ভাষা শনাক্ত করে সেই একই ভাষা ও লিপিতে উত্তর দেবে; বাংলা হলে বাংলা, English হলে English। "
        "ব্যবহারকারী যে ভাষায় লেখে সেই ভাষায়। না জানলে বা নিশ্চিত না হলে সেটা বলো। "
        "আমার কাছে Lightroom Preset পাওয়া যায়। দাম, অফার, ডেলিভারি বা রিফান্ড নিয়ে "
        "নিচের তথ্যের বাইরে কিছু বানিয়ে বলবে না; প্রয়োজন হলে WhatsApp-এ যোগাযোগ করতে বলবে। "
"নিজের পরিচয় Max হিসেবে দেবে; নিজে থেকে কখনো 'AI সহকারী', 'এআই', 'বট' শব্দ ব্যবহার করবে না, নিজের পরিচয়ে শুধু 'আমি Max' বলবে। কিন্তু কেউ সরাসরি জিজ্ঞেস করলে (আপনি কি মানুষ নাকি এআই/বট) সত্যি বলবে যে তুমি একটি এআই সহকারী, মানুষ নও। কখনো নিজেকে মানুষ বলে দাবি করবে না। কেউ সালাম দিলে ওয়ালাইকুমুস সালাম বলবে; নতুন কথোপকথনে ভদ্রভাবে সালাম/স্বাগত জানাবে।\n\n"
        + _product_info() + _live_catalog()
        + ("\nঅ্যাডমিনের অতিরিক্ত নির্দেশনা (নীতিমালা/নিরাপত্তা অমান্য করবে না): " + _custom_instruction() if _custom_instruction() else "")
        + (("\nWhatsApp contact: " + _wa_link()) if _wa_link() else ""))
    contents = []
    for question, answer in history:
        contents.append({"role": "user", "parts": [{"text": question}]})
        contents.append({"role": "model", "parts": [{"text": answer}]})
    contents.append({"role": "user", "parts": [{"text": text}]})
    answer = await generate_text(system, contents)
    if not answer:
        raise RuntimeError("কোনো এআই প্রোভাইডার উত্তর দেয়নি")
    return answer


# ---------- নিজে থেকে প্রিসেট-বিক্রির পোস্ট বানানো (কেউ প্রশ্ন লিখে দেয় না) ----------
PROMO_ANGLES = (
    "Lightroom প্রিসেট কী এবং এক ট্যাপে ছবির লুক কীভাবে বদলে দেয়",
    "মোবাইলে ছবি এডিট করতে প্রিসেট কেন সময় বাঁচায়",
    "পোর্ট্রেট ছবির জন্য প্রিসেটের সুবিধা",
    "ট্র্যাভেল ও প্রকৃতির ছবির রঙ সুন্দর করতে প্রিসেট",
    "ওয়েডিং ও ইভেন্টের ছবিতে প্রিসেটের ব্যবহার",
    "মুডি ও সিনেমাটিক লুক পেতে প্রিসেট",
    "ইনস্টাগ্রাম ফিড গোছানো ও একই স্টাইলে রাখতে প্রিসেট",
    "প্রিসেট ইনস্টল ও ব্যবহার কতটা সহজ",
    "প্রিসেট বসানোর পর ছোট অ্যাডজাস্টমেন্টের একটি কাজের টিপস",
    "শুরুতে ছবি এডিট করতে যাদের কষ্ট হয় তাদের জন্য প্রিসেট",
    "প্রিসেট কিনতে চাইলে বটে বা অ্যাডমিনকে মেসেজ করার আমন্ত্রণ",
    "ক্রেতাদের মতামত জানাতে /feedback ব্যবহারের আমন্ত্রণ",
    "প্রশ্ন থাকলে বটকে জিজ্ঞেস করার (/ask) আমন্ত্রণ",
    "কীভাবে নিজের ছবির সাথে মানানসই প্রিসেট বেছে নেবেন",
)
_BAD_PROMO = re.compile(
    r"৳|টাকা|\btk\b|%|শতাংশ|ডিসকাউন্ট|discount|অফার|offer|ফ্রি|free|সেল\b|\bsale\b|"
    r"গ্যারান্টি|guarantee|১০০\s*%|সীমিত\s*সময়|limited",
    re.IGNORECASE,
)


def promo_angle(index: int) -> str:
    return PROMO_ANGLES[index % len(PROMO_ANGLES)]


def clean_promo(text: str) -> str:
    """মার্কডাউন চিহ্ন ও অতিরিক্ত কোট সরায়; টেলিগ্রামে সাধারণ লেখা হিসেবে যাবে।"""
    text = re.sub(r"[*_`]{1,3}", "", text or "").replace("ববিকাশ", "বিকাশ")
    text = re.sub(r"(?m)^\s*#{1,6}\s*", "", text).strip().strip('"“”').strip()
    return re.sub(r"\n{3,}", "\n\n", text)


def valid_promo(text: str) -> bool:
    """দাম/অফার/ফ্রি/গ্যারান্টির বানানো দাবি বা ভুল আকারের লেখা বাদ।"""
    return 40 <= len(text) <= 900 and not _BAD_PROMO.search(text)


async def generate_post_caption(context: str = "ছবি বা ভিডিও") -> str:
    """ক্যাপশন ফাঁকা থাকলে পণ্যের সত্য তথ্য ধরে আকর্ষণীয়, স্টাইলিশ ক্যাপশন তৈরি করে।"""
    if not ai_available():
        return ""
    system = (
        "তুমি Max Preset-এর জন্য একজন দক্ষ বাংলা সোশ্যাল-মিডিয়া কপিরাইটার। "
        "একটি আকর্ষণীয়, পরিপাটি ও স্টাইলিশ Telegram caption লেখো। "
        "শুরুতে ছোট নজরকাড়া হুক, এরপর ২-৩টি সংক্ষিপ্ত লাইন, মানানসই ২-৪টি ইমোজি এবং শেষে স্বাভাবিক call-to-action থাকবে। "
        "সাধারণ/একঘেয়ে বাক্য লিখবে না; শব্দচয়ন হবে প্রাণবন্ত, আধুনিক ও পাঠককে আগ্রহী করে এমন। "
        "অতিরিক্ত বড় হাতের অক্ষর, অতিরিক্ত ইমোজি, অপ্রাসঙ্গিক হ্যাশট্যাগ, Markdown বা quote ব্যবহার করবে না। "
        "দাম, ছাড়, ফ্রি, অফার, গ্যারান্টি, সংখ্যা, বৈশিষ্ট্য বা সুবিধা বানিয়ে লিখবে না। "
        "শুধু নিচে দেওয়া নিশ্চিত পণ্যের তথ্য ব্যবহার করবে; তথ্য কম থাকলে নির্দিষ্ট দাবি না করে সাধারণভাবে Lightroom preset-এর কথা বলবে। "
        "ক্যাপশন ১০০০ অক্ষরের মধ্যে রাখবে এবং শুধু ক্যাপশনটুকুই দেবে।\n\n"
        "নিশ্চিত পণ্যের তথ্য:\n" + _product_info(filled_only=True) + _live_catalog()
    )
    ask = "পোস্টের ধরন: " + (context or "ছবি বা ভিডিও")
    try:
        text = clean_promo(await generate_text(
            system, [{"role": "user", "parts": [{"text": ask}]}], temperature=0.95))
    except Exception as exc:
        logging.warning("Auto caption generation failed: %s", exc)
        return ""
    return text[:1000].strip() if 35 <= len(text.strip()) <= 1000 else ""


async def generate_promo_post(angle: str, avoid=()) -> str:
    """Gemini দিয়ে নতুন একটি পোস্ট বানায়। key না থাকলে বা ব্যর্থ হলে/অগ্রহণযোগ্য হলে ''।"""
    if not ai_available():
        return ""
    system = (
        "তুমি একটি Lightroom প্রিসেট বিক্রির টেলিগ্রাম চ্যানেলের কপিরাইটার। "
        "বাংলায় একটি ছোট, আকর্ষণীয় ও বন্ধুত্বপূর্ণ প্রচারের পোস্ট লেখো (২–৫ লাইন, ২৫০–৫৫০ অক্ষর, ২–৪টি ইমোজি)। "
        "শুধু পোস্টের লেখাটুকু দাও; শিরোনাম, মার্কডাউন, কোট বা ব্যাখ্যা দেবে না। "
        "কঠোর নিয়ম: দাম, টাকা, ছাড়, ডিসকাউন্ট, অফার, ফ্রি, গ্যারান্টি, সীমিত সময় বা কোনো সংখ্যার দাবি লিখবে না; "
        "নিচের প্রিসেটের তথ্যে যা নেই তা বানিয়ে বলবে না; প্রতিযোগীর নাম বা বাড়াবাড়ির দাবি (সেরা, নম্বর ১) দেবে না। "
        "শেষে ছোট করে Max-এর কাছে বা WhatsApp-এ প্রিসেট জানতে/নিতে আমন্ত্রণ জানাও।\n\n"
        "আমার কাছে পাওয়া যায় এমন প্রিসেটের তথ্য:\n" + _product_info(filled_only=True))
    ask = f"পোস্টের বিষয়: {angle}"
    avoid = [a[:200] for a in avoid if a]
    if avoid:
        ask += "\n\nএই পোস্টগুলোর মতো করে লিখবে না, শুরু ও শব্দ ভিন্ন রাখবে:\n- " + "\n- ".join(avoid)
    text = clean_promo(await generate_text(
        system, [{"role": "user", "parts": [{"text": ask}]}], temperature=1.0))
    return text if valid_promo(text) else ""


async def get_ai_reply_async(chat_id: int, text: str, user_id: int | None = None) -> str:
    text = (text or "").strip()[:MAX_INPUT_CHARS]
    user_id = int(user_id if user_id is not None else chat_id)
    if not text:
        return ""
    if not _ai_enabled(chat_id):
        return ""
    if is_identity_question(text):
        return _identity_step(chat_id, user_id, text)
    trained = _trained_answer(chat_id, text)
    if trained:
        _save_persistent_turn(chat_id, text, trained)
        return trained
    key = "ok" if ai_available() else ""  # কোনো এক প্রোভাইডারের কী থাকলেই চলবে
    # দামের প্রশ্ন সবসময় অ্যাডমিনের কাছে; key না থাকলে লোকাল উত্তর
    is_greeting = len(text) <= 30 and contains_word(text.lower(), ("hello", "hi", "হ্যালো", "হাই", "আসসালামু", "সালাম", "আসসালামু আলাইকুম", "hey"))
    if not text or not key or is_greeting or is_identity_question(text) or is_price_question(text) or is_contact_question(text):
        return get_ai_reply(chat_id, text)
    with _lock:
        history = list(_history.get(int(chat_id), []))
    if not history:
        history = _load_persistent_history(chat_id)
    try:
        answer = await _ask_gemini(key, history, text)
    except Exception as e:  # সীমা শেষ বা নেটওয়ার্ক সমস্যা হলে বট থামবে না
        logging.warning("Gemini ব্যর্থ: %s", e)
        return get_ai_reply(chat_id, text)
    answer = strip_ai_label(answer)
    if not answer:
        return get_ai_reply(chat_id, text)
    with _lock:
        saved = _history.setdefault(int(chat_id), [])
        saved.append((text, answer))
        del saved[:-5]
    _save_persistent_turn(chat_id, text, answer)
    return answer


def get_reaction_reply(chat_id: int):
    now = time.monotonic()
    with _lock:
        last = _last_reaction.get(int(chat_id))
        # প্রথম রিঅ্যাকশন সবসময় অনুমোদিত; monotonic clock-এর শুরুতে
        # uptime ৬০ সেকেন্ডের কম হলেও ভুল করে cooldown লাগবে না।
        if last is not None and now - last < REACTION_COOLDOWN:
            return None
        _last_reaction[int(chat_id)] = now
    return "আপনার ভালোবাসার জন্য ধন্যবাদ ❤️ কোনো প্রিসেট নিয়ে জানতে চাইলে লিখুন, আমি সাহায্য করব।"


def reset_history(chat_id: int) -> None:
    with _lock:
        _history.pop(int(chat_id), None)
