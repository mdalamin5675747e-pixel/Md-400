import os as _os; _os.environ.setdefault("DB_PATH", ":memory:")  # আসল bot.db ছোঁয়া চলবে না
"""ইনবক্স/গ্রুপে চুপ থাকা, কমান্ড আটকে যাওয়া ও এআই ফলব্যাকের পরীক্ষা। আসল টেলিগ্রাম/ইন্টারনেট লাগে না।"""
import asyncio
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import test_promo  # noqa: F401  (env + নকল aiogram বসায়)

import ai  # noqa: E402
import ai_brain  # noqa: E402
import botset  # noqa: E402
import commerce  # noqa: E402
import publisher  # noqa: E402
from config import config  # noqa: E402
from db import db, set_setting  # noqa: E402

ROOT = Path(__file__).parent


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def reset():
    db.execute("DELETE FROM settings")
    db.execute("DELETE FROM shop_payment_sessions")


def private_msg(text, user_id=42):
    return SimpleNamespace(text=text, from_user=SimpleNamespace(id=user_id, is_bot=False),
                           chat=SimpleNamespace(id=user_id, type="private"), media_group_id=None)


class SwallowRegressionTests(unittest.TestCase):
    """একটি হ্যান্ডলার None ফেরত দিলে aiogram ধরে নেয় মেসেজ সামলানো হয়েছে; তাই ব্রড হ্যান্ডলার ফিল্টার দিয়ে সীমিত থাকতে হবে।"""

    def setUp(self):
        reset()

    def test_payment_collector_ignores_users_without_session(self):
        self.assertFalse(commerce._in_payment_session(private_msg("হ্যালো, দাম কত?")))
        self.assertFalse(commerce._in_payment_session(private_msg("/ask প্রশ্ন")))
        self.assertFalse(commerce._in_payment_session(private_msg("/faq")))

    def test_payment_collector_still_takes_text_during_payment(self):
        db.execute("INSERT OR REPLACE INTO shop_payment_sessions(user_id,payment_id,stage,created) VALUES(?,?,?,0)",
                   (42, 1, "phone"))
        self.assertTrue(commerce._in_payment_session(private_msg("01712345678")))
        self.assertFalse(commerce._in_payment_session(private_msg("/cancel")))  # কমান্ড পরের হ্যান্ডলারে
        self.assertFalse(commerce._in_payment_session(private_msg("01712345678", user_id=43)))  # অন্য জন

    def test_album_collector_only_for_admin_private(self):
        admin = SimpleNamespace(chat=SimpleNamespace(type="private"), from_user=SimpleNamespace(id=config.admin_id))
        member = SimpleNamespace(chat=SimpleNamespace(type="supergroup"), from_user=SimpleNamespace(id=5))
        stranger = SimpleNamespace(chat=SimpleNamespace(type="private"), from_user=SimpleNamespace(id=5))
        self.assertTrue(publisher._admin_private_album(admin))
        self.assertFalse(publisher._admin_private_album(member))
        self.assertFalse(publisher._admin_private_album(stranger))

    def test_no_unfiltered_catch_all_text_handler_before_ai(self):
        """AI/FAQ/about-এর আগের মডিউলে `@router.message(F.text, PRIVATE)`-ধাঁচের খোলা হ্যান্ডলার থাকবে না।"""
        for name in ("commerce.py", "publisher.py"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"@router\.message\(F\.text, PRIVATE\)\n")
            self.assertNotRegex(text, r"@router\.message\(F\.media_group_id\)\n")


class GroupReplyFallbackTests(unittest.TestCase):
    def setUp(self):
        reset()
        db.execute("DELETE FROM ai_usage")

    def group_message(self):
        return SimpleNamespace(chat=SimpleNamespace(id=-1001, type="supergroup"),
                               from_user=SimpleNamespace(id=5, is_bot=False), reply=AsyncMock())

    def test_replies_even_when_ai_returns_generic_answer(self):
        m = self.group_message()
        generic = ai.GENERIC_PREFIX + " সাহায্য করতে পারি।"
        with patch.object(ai, "get_ai_reply_async", AsyncMock(return_value=generic)):
            run(ai.group_chat(m, "আজকের দিনটা সুন্দর", 5))
        m.reply.assert_awaited_once()

    def test_replies_even_when_ai_crashes(self):
        m = self.group_message()
        with patch.object(ai, "get_ai_reply_async", AsyncMock(side_effect=RuntimeError("down"))):
            run(ai.group_chat(m, "কেমন আছেন সবাই", 5))
        m.reply.assert_awaited_once()

    def test_real_ai_answer_is_sent_as_is(self):
        m = self.group_message()
        with patch.object(ai, "get_ai_reply_async", AsyncMock(return_value="এটি আসল উত্তর")):
            run(ai.group_chat(m, "প্রিসেট কী?", 5))
        self.assertEqual(m.reply.await_args.args[0], "এটি আসল উত্তর")

    def test_fallback_can_be_switched_off_in_menu(self):
        botset.save("reply_fallback_on", "0")
        m = self.group_message()
        generic = ai.GENERIC_PREFIX + " সাহায্য করতে পারি।"
        with patch.object(ai, "get_ai_reply_async", AsyncMock(return_value=generic)):
            run(ai.group_chat(m, "আজকের দিনটা সুন্দর", 5))
        m.reply.assert_not_awaited()  # পুরোনো আচরণ

    def test_fallback_language_follows_the_message(self):
        self.assertTrue(re.search(r"[A-Za-z]", ai.friendly_fallback("hello everyone how are you")))
        self.assertTrue(re.search(r"[\u0980-\u09ff]", ai.friendly_fallback("কেমন আছেন সবাই")))

    def test_default_cooldown_is_short(self):
        self.assertLessEqual(botset.get_int("reply_cooldown"), 3)


class MultiProviderTests(unittest.TestCase):
    ENV = ("GEMINI_API_KEY", "AI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")

    def setUp(self):
        reset()
        self.env = patch.dict(_os.environ, {k: "" for k in self.ENV})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_no_keys_means_no_provider(self):
        self.assertEqual(ai_brain.configured_providers(), [])
        self.assertFalse(ai_brain.ai_available())
        self.assertEqual(run(ai_brain.generate_text("s", [{"role": "user", "parts": [{"text": "hi"}]}])), "")

    def test_keys_from_env_or_menu_are_found_in_order(self):
        _os.environ["ANTHROPIC_API_KEY"] = "sk-ant-" + "x" * 20
        _os.environ["GEMINI_API_KEY"] = "g" * 20
        self.assertEqual(ai_brain.configured_providers(), ["gemini", "claude"])
        set_setting("ai_openai_key", "o" * 20)
        self.assertEqual(ai_brain.configured_providers(), ["gemini", "openai", "claude"])
        set_setting("ai_provider", "claude")
        self.assertEqual(ai_brain.configured_providers()[0], "claude")

    def test_falls_through_to_next_provider_when_first_fails(self):
        _os.environ["GEMINI_API_KEY"] = "g" * 20
        set_setting("ai_openai_key", "o" * 20)
        gemini = AsyncMock(side_effect=RuntimeError("404 model not found"))
        openai = AsyncMock(return_value="দ্বিতীয় এআইয়ের উত্তর")
        with patch.object(ai_brain, "_gemini_generate", gemini), patch.object(ai_brain, "_openai_generate", openai):
            out = run(ai_brain.generate_text("s", [{"role": "user", "parts": [{"text": "hi"}]}]))
        self.assertEqual(out, "দ্বিতীয় এআইয়ের উত্তর")
        gemini.assert_awaited_once()
        openai.assert_awaited_once()

    def test_all_providers_failing_returns_empty_so_local_reply_is_used(self):
        _os.environ["GEMINI_API_KEY"] = "g" * 20
        with patch.object(ai_brain, "_gemini_generate", AsyncMock(side_effect=RuntimeError("quota"))):
            self.assertEqual(run(ai_brain.generate_text("s", [{"role": "user", "parts": [{"text": "hi"}]}])), "")
            answer = run(ai_brain.get_ai_reply_async(-1001, "আপনাদের প্রিসেট কেমন?", 5))
        self.assertTrue(answer)  # লোকাল উত্তর, চুপ নয়

    def test_history_is_converted_for_other_providers(self):
        contents = [{"role": "user", "parts": [{"text": "ক"}]}, {"role": "model", "parts": [{"text": "খ"}]},
                    {"role": "user", "parts": [{"text": "গ"}]}]
        self.assertEqual([m["role"] for m in ai_brain._split_history(contents)], ["user", "assistant", "user"])


class SecretSettingTests(unittest.TestCase):
    def setUp(self):
        reset()

    def test_keys_are_masked_in_menu(self):
        item = botset.BY_KEY["gemini_key"]
        set_setting("gemini_key", "AIzaSyABCDEFGHIJKLMNOP1234")
        shown = botset.display(item)
        self.assertNotIn("AIzaSy", shown)
        self.assertIn("1234", shown)

    def test_key_validation(self):
        item = botset.BY_KEY["ai_openai_key"]
        self.assertTrue(botset.parse(item, "gsk_" + "a" * 30)[0])
        self.assertFalse(botset.parse(item, "short")[0])
        self.assertFalse(botset.parse(item, "has space in it 1234567890")[0])
        self.assertEqual(botset.parse(item, "-")[1], "")
        base = botset.BY_KEY["ai_openai_base"]
        self.assertFalse(botset.parse(base, "http://insecure.example")[0])
        self.assertEqual(botset.parse(base, "https://api.groq.com/openai/v1/")[1], "https://api.groq.com/openai/v1")

    def test_secret_input_message_is_deleted_after_save(self):
        text = (ROOT / "menu_settings.py").read_text(encoding="utf-8")
        self.assertIn("if item.secret:", text)
        self.assertIn("await message.delete()", text)

    def test_menu_commands_reply_to_a_real_message(self):
        text = (ROOT / "menu_settings.py").read_text(encoding="utf-8")
        self.assertIn("reply_id=query.message.message_id", text)
        self.assertIn("reply_id=message.message_id", text)


if __name__ == "__main__":
    unittest.main()
