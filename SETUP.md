# সেটআপ গাইড

> নতুন: ঐচ্ছিক Gemini AI যুক্ত হয়েছে। নিচের 'API key লাগে না' কথাগুলো শুধু লোকাল উত্তরের জন্য। দেখুন START_HERE_BN.md।

## ১. আগে থেকে বসানো তথ্য
- Admin ID: আপনার নিজের Telegram numeric ID (@userinfobot থেকে পাবেন)
- Channel link: `https://t.me/alamineditz123`
- Channel username/ID: `@alamineditz123`
- `.env` ফাইলে এগুলো আগে থেকেই বসানো আছে। Bot Token নিরাপত্তার কারণে ফাঁকা রাখা হয়েছে।

## ২. প্রয়োজনীয় তথ্য
- Telegram-এর `@BotFather` থেকে বট টোকেন নিন।
- নিজের Telegram numeric user ID নিন (বট চালু হওয়ার পর `/myid` বা আপনার বর্তমান বটের নির্দেশনা অনুযায়ী)।
- চ্যানেল/গ্রুপ ফিচার ব্যবহার করলে `CHANNEL_ID`, `LOG_CHANNEL_ID` ও বটের admin permission ঠিক করুন।
- সেলস সহকারীর জন্য `ADMIN_WHATSAPP` ঐচ্ছিক; নম্বর দিলে দাম/অর্ডার সংক্রান্ত প্রশ্নে WhatsApp link দেখাবে।
- `product_info.txt`-এ নিজের পণ্যের সত্য তথ্য দিন। উদাহরণ/ফাঁকা ঘর বদলে দিন। দাম, অফার বা অযাচাইকৃত তথ্য লিখবেন না।

## ৩. চালু করা
Python 3.10 বা নতুন সংস্করণ ব্যবহার করুন।

Linux/Termux:
```bash
chmod +x start.sh
./start.sh
```

Windows:
```bat
start.bat
```

Docker:
```bash
docker compose up -d --build
```

## ৪. ফ্রি সেলস সহকারী
- ব্যক্তিগত চ্যাটে সাধারণ টেক্সট এবং `/ask প্রশ্ন`-এ উত্তর দেয়।
- দাম/পেমেন্টের প্রশ্নে অ্যাডমিনের WhatsApp যোগাযোগ দেখায় (নম্বর সেট করা থাকলে)।
- পণ্যের নির্দিষ্ট তথ্য `product_info.txt` থেকে নেয়।
- GEMINI_API_KEY থাকলে উত্তর Google Gemini দেয়; না থাকলে বা Gemini ব্যর্থ হলে keyword-ভিত্তিক লোকাল উত্তর যায়। অন্য কোনো AI API key লাগে না।
- `AI_DAILY_LIMIT` কেবল দৈনিক spam control; এটি paid plan নয়।

## ৫. পরীক্ষা
```bash
python -m unittest discover -v
```

## ৬. ফ্রি হোস্টিং সম্পর্কে জরুরি কথা
কোডে কোনো payment, premium বা VIP ব্যবস্থা নেই। তবে free hosting provider-এর sleep, usage, storage ও uptime সীমা থাকতে পারে। তাই এই প্রকল্পের ZIP কোনো নির্দিষ্ট provider-এ ২৪/৭ বিনামূল্যে চালু থাকার নিশ্চয়তা দেয় না।

## ৭. নিরাপত্তা
- `.env`-এ Bot Token থাকে। এটি কাউকে পাঠাবেন না এবং repository-তে commit করবেন না।
- ZIP-এ `.env` আছে; এতে Admin ID ও Channel ID সেট করা, কিন্তু Bot Token ফাঁকা। নিজের টোকেন বসান এবং ফাইলটি কাউকে পাঠাবেন না।
- বট টোকেন ফাঁস হলে BotFather থেকে revoke করে নতুন token নিন।


## ৮. Max Preset Shop

বিস্তারিত customer/admin order, bKash/Nagad manual payment, product upload ও delivery ধাপ `SHOP_SETUP_BN.md`-এ দেওয়া আছে। `.env`-এ bKash ও Nagad—দুটির নম্বরই `01752734229` সেট করা আছে। Payment approve করার আগে নিজের account-এ টাকা এসেছে কি না যাচাই করুন।
