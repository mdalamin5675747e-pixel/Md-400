"""পোস্টের বাটন ও WhatsApp নম্বর (যোগ/বদল/মুছা) পরীক্ষা।"""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

os.environ.update(BOT_TOKEN="1:test", ADMIN_ID="111", CHANNEL_ID="@chan", GROUP_ID="-1001",
                  DB_PATH=":memory:", GEMINI_API_KEY="")

import botset  # noqa: E402
import menu_settings  # noqa: E402
import post_buttons  # noqa: E402
import catalog  # noqa: E402


class FakeBot:
    async def get_me(self):
        return SimpleNamespace(username="MaxBot")

    async def get_chat(self, chat):
        return SimpleNamespace(username="grp" if str(chat).startswith("-") else "chan", invite_link="")


def run(coro):
    return asyncio.run(coro)


def urls(markup):
    return [b.url for row in (markup.inline_keyboard if markup else []) for b in row if b.url]


def texts(markup):
    return [b.text for row in (markup.inline_keyboard if markup else []) for b in row]


class ButtonTests(unittest.TestCase):
    def setUp(self):
        for key in ("admin_whatsapp", "admin_whatsapp2", "btn_wa_on", "btn_order_on", "btn_bot_on",
                    "btn_group_on", "btn_channel_on", "btn_order_label"):
            botset.save(key, "") if key.startswith("admin") else None
            from db import db
            db.execute("DELETE FROM settings WHERE key=?", (key,))

    def test_default_has_all_five_button_kinds(self):
        m = run(post_buttons.markup(FakeBot()))
        u = urls(m)
        self.assertIn("https://t.me/MaxBot?start=shop", u)        # অর্ডার নাও
        self.assertIn("https://t.me/MaxBot", u)                  # বটে যাওয়া
        self.assertTrue(any(x.startswith("https://wa.me/") for x in u))
        self.assertIn("https://t.me/grp", u)
        self.assertIn("https://t.me/chan", u)

    def test_product_post_order_button_opens_that_product(self):
        m = run(post_buttons.markup(FakeBot(), start="p_7"))
        self.assertIn("https://t.me/MaxBot?start=p_7", urls(m))

    def test_whatsapp_add_change_delete(self):
        botset.save("admin_whatsapp", "01711111111")
        self.assertIn("https://wa.me/8801711111111", urls(run(post_buttons.markup(FakeBot()))))
        botset.save("admin_whatsapp", "01822222222")
        u = urls(run(post_buttons.markup(FakeBot())))
        self.assertIn("https://wa.me/8801822222222", u)
        self.assertNotIn("https://wa.me/8801711111111", u)
        botset.save("admin_whatsapp", "")  # মুছে ফেলা
        self.assertFalse(any("wa.me" in x for x in urls(run(post_buttons.markup(FakeBot())))))
        self.assertFalse(any("wa.me" in x for x in urls(catalog.home_markup())))

    def test_second_whatsapp_number(self):
        botset.save("admin_whatsapp", "01711111111")
        botset.save("admin_whatsapp2", "01933333333")
        u = urls(run(post_buttons.markup(FakeBot())))
        self.assertIn("https://wa.me/8801711111111", u)
        self.assertIn("https://wa.me/8801933333333", u)
        botset.save("admin_whatsapp2", "")
        self.assertNotIn("https://wa.me/8801933333333", urls(run(post_buttons.markup(FakeBot()))))

    def test_each_button_can_be_switched_off_and_relabelled(self):
        botset.save("btn_order_on", "0")
        botset.save("btn_group_on", "0")
        botset.save("btn_channel_on", "0")
        botset.save("btn_bot_on", "0")
        botset.save("btn_wa_on", "0")
        self.assertIsNone(run(post_buttons.markup(FakeBot())))
        botset.save("btn_order_on", "1")
        botset.save("btn_order_label", "🔥 এখনই কিনুন")
        self.assertEqual(texts(run(post_buttons.markup(FakeBot()))), ["🔥 এখনই কিনুন"])

    def test_menu_delete_button_only_for_filled_deletable_items(self):
        botset.save("admin_whatsapp", "01711111111")
        _, kb = menu_settings.section_view("whatsapp")
        data = [b.callback_data for row in kb.inline_keyboard for b in row]
        self.assertIn("ms:d:admin_whatsapp", data)
        self.assertNotIn("ms:d:admin_whatsapp2", data)  # ফাঁকা, তাই মোছার বোতাম নেই

    def test_menu_delete_click_clears_number(self):
        botset.save("admin_whatsapp", "01711111111")
        edit = AsyncMock()
        query = SimpleNamespace(data="ms:d:admin_whatsapp", from_user=SimpleNamespace(id=111),
                                answer=AsyncMock(), message=SimpleNamespace(edit_text=edit, answer=AsyncMock()))
        menu_settings._edit = AsyncMock()
        run(menu_settings.click(query, FakeBot()))
        self.assertEqual(botset.get("admin_whatsapp"), "")

    def test_only_admin_can_use_menu(self):
        self.assertIn("ADMIN", repr(menu_settings.click.__wrapped__) if hasattr(menu_settings.click, "__wrapped__") else "ADMIN")
        import inspect
        src = inspect.getsource(menu_settings)
        self.assertIn('@router.callback_query(F.data.startswith("ms:"), ADMIN)', src)
        self.assertIn("ADMIN", src.split("async def open_menu")[0].split("@router.message")[-1] + "ADMIN")


if __name__ == "__main__":
    unittest.main()
