# Max Preset Bot — Advanced Features & Upgrade Notes

## সংরক্ষিত পুরোনো ব্যবস্থা
মূল ZIP-এর সব 68টি ফাইল রাখা হয়েছে। বিদ্যমান শপ, অর্ডার, পেমেন্ট যাচাই, ZIP/পাসওয়ার্ড, প্রিসেট, প্রচারণা, পোস্ট, FAQ, মডারেশন, রিঅ্যাকশন, AI, ব্যাকআপ ও অ্যাডমিন মেনুর ফাইল বাদ দেওয়া হয়নি। নতুন `target_manager.py` যোগ হয়েছে।

## নতুন: Settings → Group & Channel Manager
অ্যাডমিনের `/settings` → `🔗 গ্রুপ ও চ্যানেল ম্যানেজার` থেকে:
- `/target_add https://t.me/publicusername` — পাবলিক গ্রুপ/চ্যানেল যোগ।
- `/target_list` — যোগ করা চ্যাট ও আলাদা ফিচার-স্ট্যাটাস দেখা।
- `/target_toggle CHAT_ID promo|reply|reaction|moderation on|off` — প্রতি চ্যাটের ফিচার সুইচ।
- `/target_remove CHAT_ID` — তালিকা থেকে সরানো।
- যোগ করা একাধিক গ্রুপ/চ্যানেলে অটো-প্রচারণা চালানোর লক্ষ্য-তালিকায় যুক্ত হয়; `promo_on` বন্ধ থাকলে বাদ থাকে।
- তালিকাভুক্ত গ্রুপ/চ্যানেল অনুযায়ী রিঅ্যাকশন টার্গেটও সীমাবদ্ধ করা হয়।

**Telegram সীমাবদ্ধতা:** শুধু private invite link দিয়ে Bot API কোনো অজানা প্রাইভেট চ্যাট শনাক্ত করতে পারে না। প্রাইভেট গ্রুপ/চ্যানেলে আগে বটকে নিজে যোগ করে অ্যাডমিন করতে হবে; এরপর Chat ID দিয়ে যোগ করা যায়। বটকে অ্যাডমিন করা বা অনুমতি দেওয়া বট নিজে করতে পারে না।

## নতুন: 90-day AI conversation memory
- কথোপকথনের user/model turn SQLite `ai_memory` টেবিলে সংরক্ষিত হয়।
- প্রতিটি turn তৈরির সময় থেকে 90 দিন মেয়াদ; মেয়াদ শেষ না হলে স্বয়ংক্রিয়ভাবে মুছে না।
- প্রসেস রিস্টার্ট হলে আগের সর্বশেষ কথোপকথন DB থেকে পুনরায় পড়ে।
- `/backup`-এর SQLite ব্যাকআপে এই টেবিলও থাকে।
- AI-কে সর্বশেষ বার্তার ভাষায় উত্তর দিতে নির্দেশ দেওয়া হয়েছে; Gemini না থাকলে সাধারণ ইংরেজি প্রশ্নের জন্য ইংরেজি লোকাল উত্তরও আছে।

### জরুরি ডেটা-সুরক্ষা
90 দিনের মেমোরি রাখতে `bot.db` অবশ্যই persistent disk/volume-এ রাখতে হবে। Render/Docker/অন্য hosting-এ ephemeral filesystem হলে deploy/restart-এ ফাইল হারাতে পারে। `.env`-এ `DB_PATH=/app/storage/bot.db` (বা হোস্টের persistent mount path) দিন এবং সেই path-এ persistent disk mount করুন। `BOT_TOKEN`, `ADMIN_ID`, `GEMINI_API_KEY` ইত্যাদি secret কখনো ZIP বা public repository-তে প্রকাশ করবেন না।

## পুরোনো গ্রুপ লিংক
কোড ও `.env.example`-এ hard-coded `https://t.me/Max_editor_group` fallback সরানো হয়েছে। এখন কোনো গ্রুপ লিংক আগে থেকে জোর করে বসানো নেই; Settings-এর Group & Channel Manager থেকে যোগ করতে হবে। পুরোনো `.env`-এ নিজে `TELEGRAM_GROUP_LINK` সেট করা থাকলে সেটি ফাঁকা করুন।

## পরীক্ষার অবস্থা
`DB_PATH=:memory: pytest -q` দিয়ে 128টি বিদ্যমান টেস্ট পাস করেছে। এটি স্বয়ংক্রিয় Telegram live test নয়; চালানোর আগে `.env`-এ সঠিক Bot Token/Admin ID দিন এবং বটকে লক্ষ্য গ্রুপ/চ্যানেলে যথাযথ admin permission দিন।

## নতুন: Custom AI Training & Control
অ্যাডমিনের জন্য নতুন `ai_control.py` মডিউল যোগ হয়েছে এবং `/settings` → AI অংশে ট্রেনিং অ্যাকশন যুক্ত হয়েছে।
- `/ai_train প্রশ্ন | উত্তর` — সব গ্রুপের জন্য নির্দিষ্ট উত্তর শেখান।
- `/ai_train CHAT_ID প্রশ্ন | উত্তর` — নির্দিষ্ট গ্রুপের জন্য শেখান।
- `/ai_knowledge` — সর্বশেষ ৩০টি সক্রিয় শেখানো তথ্য দেখুন।
- `/ai_forget ID` — শেখানো তথ্য নিষ্ক্রিয় করুন।
- `/ai_instruction আপনার নির্দেশনা` — AI-এর অতিরিক্ত নির্দেশনা সংরক্ষণ/পরিবর্তন; শুধু `/ai_instruction` দিলে বর্তমান নির্দেশনা দেখায়।
- `/ai_master on|off` — সব গ্রুপে AI চালু/বন্ধ।
- `/ai_group CHAT_ID on|off` অথবা গ্রুপে `/ai_group on|off` — গ্রুপভিত্তিক AI চালু/বন্ধ।
- শেখানো exact প্রশ্নের উত্তর সাধারণ AI উত্তরের আগে ব্যবহার হয়। Gemini বা লোকাল fallback সাধারণ প্রশ্নে ব্যবহার হতে পারে; AI-কে ভুল তথ্য না বানাতে নির্দেশ দেওয়া আছে, তবে generative AI-এর ভুলের ঝুঁকি পুরোপুরি দূর করা যায় না।
- পরিচয়-প্রশ্নের তিন ধাপের উত্তর chat ও user অনুযায়ী সংরক্ষিত হয়।

## ফিচার সম্পূর্ণতার সীমা
এই ZIP-এ আগের বটের বিদ্যমান কার্যকর ফিচার, group/channel targeting, conversation memory এবং AI knowledge/control যোগ করা আছে। তবে আগের তালিকার প্রতিটি enterprise/business feature এখনো production-ready নয়। বিশেষ করে automated sales prediction, dynamic pricing, full customer lifetime value, fraud scoring, full VIP/loyalty automation, before/after visual gallery, advanced campaign ROI, real-time cloud backup/disaster recovery এবং full self-healing deployment এখনো পূর্ণাঙ্গভাবে বাস্তবায়িত নয়। Payment provider-এর live gateway/API credentials না থাকায় payment approval-এ manual verification বজায় আছে। Telegram live behavior চালাতে BotFather token, admin ID এবং যথাযথ chat permissions দরকার।

## বিতরণ ZIP-এ কী থাকবে না
নিরাপত্তা ও গ্রাহক-ডেটা সুরক্ষার জন্য ব্যক্তিগত `.env` এবং runtime `bot.db` বিতরণ ZIP-এ রাখা হয়নি। `.env.example` রয়েছে; নতুন ইনস্টলে সেটি কপি করে নিজের credentials বসাতে হবে। পুরোনো `bot.db` আলাদা নিরাপদ স্থানে ব্যাকআপ রাখুন।
