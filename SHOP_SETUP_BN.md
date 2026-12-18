# Max Shop — দ্রুত সেটআপ (বাংলা)

## প্রথমবার
1. `.env` ফাইলে `BOT_TOKEN` ও `ADMIN_ID` পূরণ করুন।
2. bKash ও Nagad—দুটির receiving number-ই `01752734229` সেট করা আছে (`BKASH_NUMBER` এবং `NAGAD_NUMBER`)। টাকা পাঠানোর আগে নম্বরটি আপনার সক্রিয় merchant/personal receiving account কি না নিশ্চিত করুন।
3. WhatsApp যোগাযোগের জন্য `ADMIN_WHATSAPP=01752734229` আছে।
4. `pip install -r requirements.txt` তারপর `python main.py` চালান।

## Preset যোগ করা
Admin-এর ব্যক্তিগত চ্যাটে:
```text
/preset_add Portrait | Moody Portrait Pack | 250 | Portrait ছবির জন্য Lightroom preset pack
```
তারপর ZIP, XMP বা DNG ফাইল Telegram document হিসেবে পাঠান এবং caption দিন:
```text
/preset_file 1
```
Preview photo/video পাঠিয়ে caption দিন:
```text
/preset_preview 1
```
`/presets` দিয়ে Product ID ও ফাইল যুক্ত হয়েছে কি না দেখুন।

## Customer flow
1. Customer `/start` থেকে Preset Catalog খুলবে।
2. Preset বেছে `Order Now` চাপবে।
3. bKash অথবা Nagad নির্বাচন করবে।
4. Payment করার পর `/txid PAYMENT_ID TRANSACTION_ID` পাঠাবে।
5. Admin নিজের payment account-এ transaction যাচাই করে `/shop_approve PAYMENT_ID` চালাবে।
6. Approval-এর পর ফাইল স্বয়ংক্রিয়ভাবে customer-এর private chat-এ যাবে।
7. Customer `/download MAX-...` দিয়ে নিজের ZIP আবার পেতে পারবে (পাসওয়ার্ড ছাড়া)।
8. পাসওয়ার্ড হারালে customer "পাসওয়ার্ড" (বা `/password`) লিখলে প্রথমবারের পর ২৪ ঘণ্টায় ৩ বার পাবে; অ্যাডমিন দেখবেন `/pw_log`।

**গুরুত্বপূর্ণ:** শুধু Transaction ID জমা দেওয়া payment success নয়। Admin বাস্তবে টাকা পেয়েছেন কি না যাচাই না করে approve করবেন না। Official gateway credentials/API না থাকায় এই build-এ manual verification-ই ব্যবহৃত হয়।

## Admin tools
`/shop_help` — সব shop command।
`/shop_dashboard` — customer/order/payment/revenue summary।
`/shop_orders` — order list।
`/shop_payments` — pending payments।
`/shop_approve ID` বা `/shop_reject ID` — payment decision।
`/shop_redeliver ORDER_DB_ID` — delivery retry।
`/coupon_add CODE | percent|fixed | VALUE | YYYY-MM-DD | MAX_USES`
`/ticket_list`, `/ticket_reply CODE উত্তর`, `/ticket_status CODE Open|In Progress|Resolved`
`/shop_points USER_ID +/-POINTS` এবং `/vip_set USER_ID LEVEL`।

## Free usage
Project code, SQLite, Telegram bot framework ও manual verification flow ব্যবহারে আলাদা subscription নেই। Gemini key optional এবং free quota সীমিত হতে পারে। Hosting provider-এর free tier-এ sleep/uptime সীমা থাকতে পারে; ২৪/৭ availability নিশ্চিত নয়।


## 🔐 ZIP ফাইল ও পাসওয়ার্ড আলাদা করে যোগ করা

1. `/preset_add Category | Name | Price | Description` দিয়ে পণ্য তৈরি করুন।
2. ব্যক্তিগত Admin chat-এ ZIP ফাইল পাঠিয়ে caption দিন: `/preset_file PRODUCT_ID`।
3. আলাদা মেসেজে লিখুন: `/preset_password PRODUCT_ID ZIP_PASSWORD`। পাসওয়ার্ড ডাটাবেসে এনক্রিপ্ট করে রাখা হয়।
4. Preview ছবি আলাদা করে পাঠিয়ে caption দিন: `/preset_preview PRODUCT_ID`। এই Preview-ই অটো-প্রমোশনে ব্যবহার করা হবে।
5. কাস্টমার পেমেন্ট মেথড বেছে নিলে পাসওয়ার্ডযুক্ত ZIP পাবে; পেমেন্ট Admin যাচাই করে approve করার পর পাসওয়ার্ড পাবে।

### Password encryption key

Hosting Environment-এ `PRESET_PASSWORD_KEY` নামে একটি secret যোগ করুন। একবার key তৈরি করতে চালান:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

তৈরি key-টি Environment-এ বসান এবং নিরাপদে ব্যাকআপ রাখুন। key হারালে পুরোনো ZIP password আর decrypt করা যাবে না। key পরিবর্তন করবেন না, যদি না সব পণ্যের password নতুন key দিয়ে পুনরায় সেট করেন।

### Payment verification

বর্তমান সংস্করণে bKash/Nagad-এর সরাসরি merchant API যুক্ত নেই। `/txid`-এ Transaction ID জমা হলে Admin `/shop_payments` দেখে বাস্তব লেনদেন যাচাই করে `/shop_approve PAYMENT_ID` দেবেন। শুধু Transaction ID দেখে বা AI-এর অনুমানে কখনো payment approve হয় না।

### Marketing images

Admin-কে প্রতিটি পণ্যের জন্য `/preset_preview PRODUCT_ID` দিয়ে Preview ছবি যোগ করতে হবে। Auto-promotion সক্রিয় থাকলে Max ওই সংরক্ষিত Preview ছবিগুলোর মধ্যে থেকে ছবি নিয়ে AI-লেখা ক্যাপশনসহ গ্রুপ/চ্যানেলে পোস্ট করবে। ZIP-এর ভেতরের ছবি নিজে থেকে স্বয়ংক্রিয়ভাবে বের করে বাছাই করার ব্যবস্থা এই সংস্করণে নেই।

### Lightroom editing limitation

এই বট XMP/DNG/ZIP ফাইল সংরক্ষণ ও বিক্রি করতে পারে, কিন্তু Telegram সার্ভারে Adobe Lightroom চালিয়ে কাস্টমারের ছবি সম্পাদনা করার পূর্ণ Lightroom engine এই প্রজেক্টে নেই। তাই কাস্টমারের ছবি নিয়ে সত্যিকারের Lightroom-ভিত্তিক edited preview তৈরি করার ফিচারকে চালু বলে দাবি করা হচ্ছে না। এর জন্য Adobe-সমর্থিত processing environment বা আলাদা compatible image-processing engine এবং বাস্তব preset test দরকার।
