import os as _os; _os.environ.setdefault("DB_PATH", ":memory:")  # আসল bot.db ছোঁয়া চলবে না
"""Static safeguards for manual payment and owner-only delivery."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).parent


class CommerceSafetyTests(unittest.TestCase):
    def test_customer_download_is_owner_scoped(self):
        source = (ROOT / "commerce.py").read_text(encoding="utf-8")
        self.assertIn("WHERE order_code=? AND user_id=?", source)

    def test_approval_requires_transaction_and_delivery_file(self):
        source = (ROOT / "commerce.py").read_text(encoding="utf-8")
        self.assertIn("if not txn:", source)
        self.assertIn("if not prod or not prod[0]:", source)
        self.assertIn("status='Approved'", source)

    def test_password_message_is_scheduled_for_deletion_and_customer_warned(self):
        source = (ROOT / "commerce.py").read_text(encoding="utf-8")
        self.assertIn("pw_cleanup.schedule(db, user.id, sent.message_id)", source)  # আবার চাওয়া পাসওয়ার্ড
        self.assertIn("ডিলিট হয়ে যাবে", source)
        self.assertIn("async def background(bot: Bot):", source)  # main.py নিজে থেকে চালু করে
        self.assertIn("pw_cleanup.due(db)", source)

    def test_commerce_module_registered(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('"commerce"', source)
        ast.parse(source)


if __name__ == "__main__":
    unittest.main()
