import os as _os; _os.environ.setdefault("DB_PATH", ":memory:")  # আসল bot.db ছোঁয়া চলবে না
"""Offline smoke tests for the added Max commerce database schema."""
import unittest
from db import db


class ShopSchemaTests(unittest.TestCase):
    def test_shop_tables_exist(self):
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {
            "shop_products", "shop_orders", "shop_payments", "shop_profiles",
            "shop_coupon", "shop_coupon_uses", "shop_referrals", "shop_reviews",
            "shop_tickets", "shop_audit", "shop_order_events",
        }
        self.assertTrue(required.issubset(names), required - names)

    def test_order_table_has_coupon_and_delivery_tracking(self):
        cols = {r[1] for r in db.execute("PRAGMA table_info(shop_orders)")}
        self.assertTrue({"order_code", "user_id", "product_id", "payment_status",
                         "coupon_code", "delivered_at"}.issubset(cols))

    def test_payment_is_not_auto_approved_by_default(self):
        cols = {r[1]: r for r in db.execute("PRAGMA table_info(shop_payments)")}
        self.assertIn("status", cols)
        self.assertIn("Pending", str(cols["status"]))

    def test_default_combos_seeded_once_with_correct_prices(self):
        import sqlite3
        import db as dbmod
        conn = sqlite3.connect(":memory:")
        conn.executescript(dbmod.SCHEMA)
        self.assertEqual(dbmod.seed_default_products(conn), 3)
        self.assertEqual(dbmod.seed_default_products(conn), 0)  # দ্বিতীয়বার ডুপ্লিকেট নয়
        rows = conn.execute("SELECT name,price FROM shop_products ORDER BY id").fetchall()
        self.assertEqual([r[1] for r in rows], [0.0, 0.0, 0.0])
        conn2 = sqlite3.connect(":memory:")
        conn2.executescript(dbmod.SCHEMA)
        conn2.execute("INSERT INTO shop_products(category,name,price,created) VALUES('x','mine',5,0)")
        self.assertEqual(dbmod.seed_default_products(conn2), 0)  # নিজের পণ্য থাকলে যোগ হয় না

    def test_password_key_derived_from_bot_token_and_roundtrips(self):
        import os
        from unittest.mock import patch
        from cryptography.fernet import Fernet
        import secret_key
        with patch.dict(os.environ, {"BOT_TOKEN": "123456:ABC", "PRESET_PASSWORD_KEY": ""}):
            k1 = secret_key.password_key()
            self.assertEqual(k1, secret_key.password_key())  # প্রতিবার একই key
            self.assertEqual(Fernet(k1).decrypt(Fernet(k1).encrypt(b"pass")), b"pass")
        with patch.dict(os.environ, {"BOT_TOKEN": "999999:XYZ", "PRESET_PASSWORD_KEY": ""}):
            self.assertNotEqual(k1, secret_key.password_key())  # টোকেন বদলালে key বদলায়
        explicit = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"BOT_TOKEN": "123456:ABC", "PRESET_PASSWORD_KEY": explicit}):
            self.assertEqual(secret_key.password_key(), explicit.encode())  # দিলে সেটাই

    def test_password_message_cleanup_schedule(self):
        import sqlite3
        import db as dbmod
        import pw_cleanup
        conn = sqlite3.connect(":memory:")
        conn.executescript(dbmod.SCHEMA)
        pw_cleanup.schedule(conn, 11, 22, ttl=120, now=1000)
        self.assertEqual(pw_cleanup.due(conn, now=1119), [])  # মেয়াদ শেষ হয়নি
        rows = pw_cleanup.due(conn, now=1120)
        self.assertEqual([(r[1], r[2]) for r in rows], [(11, 22)])
        pw_cleanup.done(conn, rows[0][0])
        self.assertEqual(pw_cleanup.due(conn, now=9999), [])
        self.assertEqual(pw_cleanup.ttl_text(120), "2 মিনিট")


if __name__ == "__main__":
    unittest.main()
