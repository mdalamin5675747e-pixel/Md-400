import os as _os; _os.environ.setdefault("DB_PATH", ":memory:")  # আসল bot.db ছোঁয়া চলবে না
import asyncio
import os
import unittest
from unittest.mock import patch

import ai_brain


class SalesAssistantTests(unittest.TestCase):
    def setUp(self):
        ai_brain.reset_history(123)

    def test_price_redirect_without_number_is_free_and_safe(self):
        with patch.object(ai_brain, "ADMIN_WHATSAPP", ""):
            answer = ai_brain.get_ai_reply(123, "দাম কত?")
        self.assertIn("অ্যাডমিন", answer)
        self.assertNotIn("wa.me/", answer)

    def test_no_fixed_price_or_discount_is_claimed(self):
        answer = ai_brain.get_ai_reply(123, "দাম কত?")
        for old in ("৫০% ছাড়", "১০০ টাকা", "১২৫ টাকা"):
            self.assertNotIn(old, answer)

    def test_price_redirect_with_number(self):
        with patch.object(ai_brain, "ADMIN_WHATSAPP", "01700111222"):
            answer = ai_brain.price_redirect_message()
        self.assertIn("https://wa.me/8801700111222", answer)

    def test_contact_question_returns_admin_number(self):
        with patch.object(ai_brain, "ADMIN_WHATSAPP", "01752734229"):
            for question in ("আপনার নাম্বারটা দিন", "WhatsApp নম্বর কী?", "phone number please"):
                answer = ai_brain.get_ai_reply(123, question)
                self.assertIn("01752734229", answer)
                self.assertIn("https://wa.me/8801752734229", answer)

    def test_sms_call_and_banglish_number_questions_return_whatsapp_number(self):
        with patch.object(ai_brain, "ADMIN_WHATSAPP", "01752734229"):
            for q in ("SMS করব, নাম্বার দিন", "আপনার নাম্বার কত?", "apnar number dao", "ফোন নম্বর", "কল করব", "নাম্বার", "tomar nambar den", "এসএমএস পাঠাব কোথায়"):
                self.assertIn("01752734229", ai_brain.get_ai_reply(1, q), q)

    def test_identity_question_answers_truthfully(self):
        for q in ("আপনি কি মানুষ নাকি এআই?", "are you a bot?", "তুমি কি রোবট", "human or ai?", "আপনি কি বট?", "are you a real person"):
            a = ai_brain.get_ai_reply(1, q)
            self.assertIn("এআই", a, q)
            self.assertIn("মানুষ নই", a, q)

    def test_identity_not_triggered_by_normal_questions(self):
        for q in ("এই বটে কিভাবে অর্ডার করব?", "প্রিসেট কী?", "দাম কত?", "ধন্যবাদ"):
            self.assertNotIn("মানুষ নই", ai_brain.get_ai_reply(1, q), q)

    def test_ai_label_stripped_from_gemini_answer(self):
        self.assertEqual(ai_brain.strip_ai_label("হ্যালো! আমি Max, একটি AI সহকারী। কীভাবে সাহায্য করতে পারি?"), "হ্যালো! আমি Max। কীভাবে সাহায্য করতে পারি?")
        self.assertNotIn("AI", ai_brain.strip_ai_label("Hi! I'm Max, an AI assistant. Need help?"))
        self.assertEqual(ai_brain.strip_ai_label("Lightroom প্রিসেট AI দিয়ে বানানো নয়"), "Lightroom প্রিসেট AI দিয়ে বানানো নয়")

    def test_greeting_skips_gemini_even_with_key(self):
        import asyncio
        with patch.dict("os.environ", {"GEMINI_API_KEY": "k"}), patch.object(ai_brain, "_ask_gemini", side_effect=AssertionError("Gemini ডাকা উচিত না")):
            a = asyncio.run(ai_brain.get_ai_reply_async(5, "হাই"))
        self.assertIn("আমি Max", a)
        self.assertNotIn("AI", a)

    def test_non_contact_questions_not_hijacked(self):
        with patch.object(ai_brain, "ADMIN_WHATSAPP", "01752734229"):
            for q in ("এক প্যাকে কতগুলো preset?", "প্রিসেট কী?", "number of presets"):
                self.assertNotIn("01752734229", ai_brain.get_ai_reply(1, q), q)

    def test_contact_question_bypasses_gemini_and_returns_number(self):
        async def should_not_run(*args, **kwargs):
            raise AssertionError("contact question must use the verified configured number")

        with patch.object(ai_brain, "ADMIN_WHATSAPP", "01752734229"), \
             patch.dict(os.environ, {"GEMINI_API_KEY": "x"}), \
             patch.object(ai_brain, "_ask_gemini", should_not_run):
            answer = asyncio.run(ai_brain.get_ai_reply_async(123, "আমার WhatsApp নাম্বারটা দিবেন?"))
        self.assertIn("01752734229", answer)

    def test_preset_definition(self):
        answer = ai_brain.get_ai_reply(123, "প্রিসেট কী?")
        self.assertIn("Lightroom preset", answer)

    def test_unknown_question_does_not_invent_product_facts(self):
        # প্যাকের সংখ্যা এখন product_info.txt-এ আছে, তাই সেটাই বলবে (বানানো সংখ্যা নয়)
        answer = ai_brain.get_ai_reply(123, "আপনার প্যাকে কতগুলো ফাইল আছে?")
        for n in ("৪০টি", "৬০টি", "৫০০টি"):
            self.assertIn(n, answer)

    def test_hi_inside_a_word_is_not_a_greeting(self):
        self.assertFalse(ai_brain.get_ai_reply(123, "is this for mobile?").startswith("হ্যালো"))

    def test_general_question_goes_to_gemini_when_key_set(self):
        async def fake(key, history, text):
            return "ঢাকা"

        with patch.dict(os.environ, {"GEMINI_API_KEY": "x"}), patch.object(ai_brain, "_ask_gemini", fake):
            answer = asyncio.run(ai_brain.get_ai_reply_async(123, "বাংলাদেশের রাজধানী কী?"))
        self.assertEqual(answer, "ঢাকা")

    def test_gemini_failure_falls_back(self):
        async def fail(key, history, text):
            raise RuntimeError("limit")

        with patch.dict(os.environ, {"GEMINI_API_KEY": "x"}), patch.object(ai_brain, "_ask_gemini", fail):
            answer = asyncio.run(ai_brain.get_ai_reply_async(123, "হাই"))
        self.assertIn("হ্যালো", answer)

    def test_promo_cleaning_and_validation(self):
        raw = '"**✨ প্রিসেট** দিয়ে ছবির লুক বদলান\n\n\n\n# ঘরে বসেই, মোবাইলে 📸 বটে মেসেজ করুন"'
        cleaned = ai_brain.clean_promo(raw)
        self.assertNotIn("**", cleaned)
        self.assertNotIn("#", cleaned)
        self.assertNotIn("\n\n\n", cleaned)
        self.assertTrue(ai_brain.valid_promo(cleaned))
        for bad in ("প্রিসেট মাত্র ৫০০ টাকায় পাচ্ছেন, বটে মেসেজ করে অর্ডার করুন আজই 📸📸",
                    "এখন ৩০% ডিসকাউন্টে প্রিসেট নিন, বটে মেসেজ করে অর্ডার করুন সহজেই 📸",
                    "ফ্রি প্রিসেট নিতে বটে মেসেজ করুন, ছবির লুক বদলে ফেলুন এখনই 📸📸",
                    "ছোট", "অ" * 1000):
            self.assertFalse(ai_brain.valid_promo(ai_brain.clean_promo(bad)), bad)

    def test_generate_promo_post(self):
        seen = {}

        async def fake(key, system, contents, temperature=None):
            seen.update(system=system, ask=contents[0]["parts"][0]["text"])
            return "**প্রিসেট** দিয়ে ছবির রঙ সুন্দর করুন, মোবাইলেই। বটে মেসেজ করে জেনে নিন 🎨📱"

        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            self.assertEqual(asyncio.run(ai_brain.generate_promo_post("বিষয়")), "")  # key নেই
        with patch.dict(os.environ, {"GEMINI_API_KEY": "x"}), patch.object(ai_brain, "_gemini_generate", fake):
            text = asyncio.run(ai_brain.generate_promo_post(ai_brain.promo_angle(3), ["আগের পোস্ট ক"]))
        self.assertTrue(text.startswith("প্রিসেট দিয়ে"))
        self.assertIn("দাম", seen["system"])  # বানিয়ে দাবি না করার নিয়ম দেওয়া আছে
        self.assertIn(ai_brain.promo_angle(3), seen["ask"])
        self.assertIn("আগের পোস্ট ক", seen["ask"])

        async def bad(key, system, contents, temperature=None):
            return "মাত্র ৯৯ টাকায় প্রিসেট নিন, এখনই বটে মেসেজ করুন, দারুণ ছবি পাবেন 📸"
        with patch.dict(os.environ, {"GEMINI_API_KEY": "x"}), patch.object(ai_brain, "_gemini_generate", bad):
            self.assertEqual(asyncio.run(ai_brain.generate_promo_post("বিষয়")), "")

    def test_unfilled_product_lines_are_not_given_to_post_writer(self):
        self.assertTrue(ai_brain._unfilled("প্যাকে কয়টি প্রিসেট: (সংখ্যা লিখুন)"))
        self.assertTrue(ai_brain._unfilled("অন্যান্য জরুরি কথা: "))
        self.assertFalse(ai_brain._unfilled("প্রিসেটের ধরন: পোর্ট্রেট ও ট্র্যাভেল"))
        info = ai_brain._product_info(filled_only=True)
        self.assertNotIn("(যেমন", info)
        self.assertIn("Lightroom", info)

    def test_angles_cover_preset_sales_topics(self):
        self.assertGreaterEqual(len(ai_brain.PROMO_ANGLES), 10)
        self.assertEqual(ai_brain.promo_angle(0), ai_brain.promo_angle(len(ai_brain.PROMO_ANGLES)))

    def test_empty_message(self):
        self.assertEqual(ai_brain.get_ai_reply(123, "   "), "")

    def test_reaction_cooldown(self):
        ai_brain._last_reaction.pop(123, None)
        self.assertIsNotNone(ai_brain.get_reaction_reply(123))
        self.assertIsNone(ai_brain.get_reaction_reply(123))

    def test_first_reaction_allowed_when_monotonic_uptime_is_short(self):
        ai_brain._last_reaction.pop(456, None)
        with patch.object(ai_brain.time, "monotonic", return_value=1.0):
            self.assertIsNotNone(ai_brain.get_reaction_reply(456))
            self.assertIsNone(ai_brain.get_reaction_reply(456))


if __name__ == "__main__":
    unittest.main()
