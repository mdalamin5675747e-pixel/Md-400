"""মেনু সম্পূর্ণ কি না: প্রতিটি অ্যাডমিন কমান্ড ও প্রতিটি পরিবর্তনযোগ্য সেটিং মেনুতে আছে কি।"""
import glob
import os
import re
import unittest
from pathlib import Path

# অন্য টেস্টগুলোর (test_promo.py) সঙ্গে একই মান, যাতে config একবারই ঠিকভাবে লোড হয়
os.environ.update(BOT_TOKEN="1:test", ADMIN_ID="111", CHANNEL_ID="@chan", GROUP_ID="-1001",
                  DB_PATH=":memory:", GEMINI_API_KEY="")

import botset  # noqa: E402
import menu_settings  # noqa: E402

ROOT = Path(__file__).parent
SRC = {p.name: p.read_text(encoding="utf-8") for p in ROOT.glob("*.py") if not p.name.startswith("test_")}

# মেনুর বাইরে থাকা কমান্ড (কারণসহ): মেনু নিজে, গ্রুপের ভেতরে চলা, বা অন্য বোতামে ঢাকা
NOT_NEEDED = {"settings", "menu_settings", "service", "files", "panel", "admin", "setgroup", "setfooter", "footer"}
# ডাটাবেসে থাকলেও যেগুলো ভেতরের অবস্থা, সেটিং নয়
INTERNAL_KEYS = {"promo_next", "promo_seeded", "last_backup"}


def _commands(admin_only):
    found = set()
    for text in SRC.values():
        for m in re.finditer(r"@router\.message\(([^\n]*)\)\n(?:async )?def", text):
            line = m.group(1)
            cmds = re.findall(r"Command\(([^)]*)\)", line)
            if cmds and (not admin_only or "ADMIN" in line or "admin" in line):
                found.update(re.findall(r'"(\w+)"', cmds[0]))
    return found


class MenuCompleteTests(unittest.TestCase):
    def test_every_admin_command_has_a_menu_button(self):
        in_menu = {a[3].lstrip("/") for a in menu_settings.ACTIONS if a[2] in ("cmd", "ask")}
        missing = sorted(c for c in _commands(True) if c not in in_menu and c not in NOT_NEEDED)
        self.assertEqual(missing, [])

    def test_every_menu_command_really_exists(self):
        all_cmds = _commands(False)
        bad = [a[3] for a in menu_settings.ACTIONS
               if a[2] in ("cmd", "ask") and a[3].lstrip("/") not in all_cmds]
        self.assertEqual(bad, [])

    def test_every_setting_is_in_a_real_section(self):
        sections = {k for k, _ in botset.SECTIONS}
        self.assertEqual([s.key for s in botset.SETTINGS if s.section not in sections], [])

    def test_every_section_has_something_to_press(self):
        for key, _ in botset.SECTIONS:
            has = any(s.section == key for s in botset.SETTINGS) or any(a[0] == key for a in menu_settings.ACTIONS)
            self.assertTrue(has, key)

    def test_every_setting_key_used_in_code_is_in_menu(self):
        pat = re.compile(r"\b(?:get_setting|set_setting|botset\.get|botset\.get_bool|botset\.get_int|botset\.save)"
                         r"\(\s*[\"'](\w+)[\"']")
        used = set()
        for name, text in SRC.items():
            if name in ("check_env.py", "db.py"):
                continue
            used.update(pat.findall(text))
        missing = sorted(k for k in used if k not in botset.BY_KEY and k not in INTERNAL_KEYS)
        self.assertEqual(missing, [])

    def test_new_settings_validate(self):
        item = botset.BY_KEY["telegram_group_link"]
        self.assertTrue(botset.parse(item, "https://t.me/abc123")[0])
        self.assertFalse(botset.parse(item, "http://x.com")[0])
        self.assertTrue(botset.parse(botset.BY_KEY["gemini_model"], "gemini-3.5-flash-lite")[0])
        self.assertFalse(botset.parse(botset.BY_KEY["gemini_model"], "bad model!")[0])
        self.assertEqual(botset.parse(botset.BY_KEY["ai_custom_instruction"], "-")[1], "")

    def test_every_section_renders_within_telegram_limits(self):
        for key, _ in botset.SECTIONS:
            text, markup = menu_settings.section_view(key)
            self.assertLess(len(text), 4096, key)
            buttons = [b for row in markup.inline_keyboard for b in row]
            self.assertLessEqual(len(buttons), 100, key)
            for b in buttons:
                self.assertLessEqual(len((b.callback_data or "").encode()), 64, b.text)


if __name__ == "__main__":
    unittest.main()
