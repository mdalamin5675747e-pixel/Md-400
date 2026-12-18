# Max — Telegram Lightroom Preset Assistant & Shop

পুরোনো বটের মডিউলগুলো রেখে `commerce.py` নামে আলাদা Preset Commerce মডিউল যোগ করা হয়েছে। পুরোনো FAQ, Gemini AI, auto-promotion, channel/group posting, scheduling, moderation, welcome, feedback, footer, content catalog এবং backup/restore মডিউল রাখা হয়েছে।

## খরচ
- Python, aiogram, SQLite এবং Telegram Bot API ব্যবহার করা হয়েছে; কোড চালানোর জন্য আলাদা subscription লাগে না।
- Gemini AI ঐচ্ছিক। API key না থাকলেও লোকাল AI fallback ও বাকি বট ফিচার চলে। Gemini free tier-এর quota/terms Google নির্ধারণ করে।
- bKash/Nagad এখানে manual verification-এ চলে; শুধু Transaction ID জমা দিলেই payment success হয় না।
- bKash/Nagad merchant/payment provider-এর নিজস্ব transaction/merchant fee থাকতে পারে।
- Free hosting-এর uptime/storage/sleep সীমা থাকে; ২৪/৭ ফ্রি uptime নিশ্চিত করা যায় না।

## Setup
1. Python 3.10+ install করুন।
2. `.env.example` কপি করে `.env` করুন।
3. `BOT_TOKEN` এবং নিজের `ADMIN_ID` সেট করুন।
4. `ADMIN_WHATSAPP=01752734229` রাখা আছে; চাইলে নিজের নম্বর দিন।
5. bKash ও Nagad-এর নম্বর `01752734229` আগে থেকেই সেট করা আছে।
6. `product_info.txt`-এ যাচাই করা preset তথ্য লিখুন।
7. `pip install -r requirements.txt`
8. `python main.py`

Windows-এ `start.bat`; Linux/Termux-এ `bash start.sh`; Docker-এ `docker compose up -d --build` ব্যবহার করতে পারেন।

## Customer commands
- `/start` — Max main menu
- `/max` — Preset shop menu
- `/contact` — WhatsApp contact
- `/download MAX-...` — নিজের approved order-এর ZIP আবার ডাউনলোড (পাসওয়ার্ড ছাড়া)
- `/password` বা শুধু "পাসওয়ার্ড" লিখলে — কেনা ZIP-এর পাসওয়ার্ড আবার (২৪ ঘণ্টায় ৩ বার)
- অ্যাডমিন: `/pw_log` — কে পাসওয়ার্ড আবার চেয়েছে
- `/txid PAYMENT_ID TRANSACTION_ID` — manual payment reference জমা
- `/coupon_apply CODE` — coupon apply
- `/referral` — নিজের referral link
- `/review PRODUCT_ID 1-5 [review]` — verified purchase review
- `/support আপনার সমস্যা` — support ticket
- `/promotions on|off` — promotional messages preference

## Admin shop commands
- `/shop_help` — command help
- `/preset_add Category | Name | Price | Description` — product create; free preset-এর price 0
- Preset ZIP/XMP/DNG ফাইল Telegram document হিসেবে পাঠিয়ে caption দিন: `/preset_file PRODUCT_ID`
- Preview photo/video পাঠিয়ে caption দিন: `/preset_preview PRODUCT_ID`
- `/presets`, `/preset_hide PRODUCT_ID`
- `/shop_dashboard`, `/shop_orders`, `/shop_payments`
- `/shop_approve PAYMENT_ID`, `/shop_reject PAYMENT_ID`
- `/shop_redeliver ORDER_DB_ID`
- `/coupon_add CODE | percent|fixed | VALUE | YYYY-MM-DD | MAX_USES`
- `/shop_points USER_ID +/-POINTS [কারণ]`
- `/vip_set USER_ID Regular|Silver|Gold|VIP`
- `/ticket_list`, `/ticket_reply CODE উত্তর`, `/ticket_status CODE Open|In Progress|Resolved`
- `/shop_audit`

## Payment & delivery safety
- Customer selects bKash or Nagad, then submits a transaction ID using `/txid`.
- Payment stays `Pending` until an admin manually checks the actual transaction in their payment account.
- Only `/shop_approve PAYMENT_ID` after the admin has checked the payment can approve it.
- Approval is blocked if the product has no delivery file.
- Delivery uses Telegram `file_id`; the order owner is checked before download.
- This ZIP does not claim official gateway/API verification. Merchant credentials and provider API access were not supplied, so manual verification is used.

## Important implementation scope
The included commerce module implements product creation/file upload, catalog, order creation, manual bKash/Nagad payment review, private file delivery/re-download, customer profile, basic coupons, referral attribution/reward on first paid delivery, reviews, support ticket creation/reply/status, admin metrics and audit records. Advanced gateway integration, full VIP rule automation, full before/after galleries, rich broadcast segmentation/analytics exports, AI support escalation workflows, and complete translation of every legacy screen are not yet implemented. Do not treat those items as production-complete.

## Custom AI Training & Control
- `/ai_train প্রশ্ন | উত্তর` — নির্দিষ্ট প্রশ্নের উত্তর শেখান।
- `/ai_train CHAT_ID প্রশ্ন | উত্তর` — নির্দিষ্ট গ্রুপের জন্য শেখান।
- `/ai_knowledge`, `/ai_forget ID`, `/ai_instruction নির্দেশনা` — শেখানো তথ্য ও নির্দেশনা পরিচালনা।
- `/ai_master on|off`, `/ai_group CHAT_ID on|off` — AI-এর সামগ্রিক/গ্রুপভিত্তিক নিয়ন্ত্রণ।
- `/settings` মেনুর AI অংশ থেকেও ট্রেনিংয়ের অ্যাকশন চালানো যায়।

## Tests
Run:
```bash
python -m pytest -q
```
The original project test suite is retained. Live Telegram, live payment, and real delivery require valid credentials and a test Telegram account; they cannot be simulated by offline unit tests.

## Security
- Never share `.env` or your Telegram Bot Token.
- `.env.example` is a template. Keep real tokens only in local environment variables.
- Keep admin account secure. Back up `bot.db` regularly using `/backup`.


### নতুন ZIP password delivery
ZIP ফাইল `/preset_file PRODUCT_ID` দিয়ে এবং পাসওয়ার্ড আলাদাভাবে `/preset_password PRODUCT_ID PASSWORD` দিয়ে যোগ করুন। `PRESET_PASSWORD_KEY` Environment-এ সেট করা বাধ্যতামূলক। বিস্তারিত `SHOP_SETUP_BN.md`-এ আছে।
