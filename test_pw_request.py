import os as _os; _os.environ.setdefault("DB_PATH", ":memory:")  # আসল bot.db ছোঁয়া চলবে না
"""পাসওয়ার্ড আবার চাওয়ার নিয়ম: চেনা, ২৪ ঘণ্টা/৩ বার সীমা, আইডি-যাচাই ও রেকর্ড।"""
import ast
import sqlite3
import unittest
from pathlib import Path

import db as dbmod
import pw_request as pr

ROOT = Path(__file__).parent
H = 3600


def fresh():
    conn = sqlite3.connect(":memory:")
    conn.executescript(dbmod.SCHEMA)
    conn.execute("INSERT INTO shop_products(id,category,name,price,zip_password,is_free,created) VALUES(1,'c','Pack',100,'enc',0,0)")
    conn.execute("INSERT INTO shop_products(id,category,name,price,is_free,created) VALUES(2,'c','Free',0,1,0)")
    return conn


def order(conn, oid, uid, pid=1, pay="Approved", pw_sent=1, first_at=None, delivered=1000.0):
    conn.execute("""INSERT INTO shop_orders(id,order_code,user_id,product_id,amount,payment_status,password_sent,
                    password_first_at,delivered_at,created,updated) VALUES(?,?,?,?,100,?,?,?,?,0,0)""",
                 (oid, f"MAX-250101-{oid:06X}", uid, pid, pay, pw_sent, first_at, delivered))


def grant(conn, uid, oid, now):
    """commerce._grant_password-এর হিসাবের অংশ: সিদ্ধান্ত নেয় ও রেকর্ড রাখে।"""
    o = next((x for x in pr.locked_orders(conn, uid) if x[0] == oid), None)
    if not o:
        return "missing"
    verdict = pr.decide(o[4], o[5], now)
    if verdict in ("expired", "limit"):
        pr.record(conn, uid, oid, False, verdict, now=now)
        return verdict
    pr.record(conn, uid, oid, True, "first" if verdict == "first" else "repeat", now=now)
    if verdict == "first":
        pr.mark_first(conn, oid, now)
    return "sent"


class RecognizeTests(unittest.TestCase):
    def test_many_ways_of_asking_are_recognized(self):
        for text in ("পাসওয়ার্ড", "পাসওয়ার্ড দিন", "পাসওয়ার্ডটা কী?", "পাস ওয়ার্ড", "পাসওর্ড দেন", "password",
                     "Password please", "PASSWORD", "pass", "pw", "zip er password den", "passward lagbe",
                     "pasword", "bhai password dao", "পাসওয়ার্ড হারিয়ে ফেলেছি", "/password", "/password MAX-250101-ABCDEF",
                     "পাসওয়ার্ড‌ দিন"):
            self.assertTrue(pr.looks_like_request(text), text)

    def test_unrelated_messages_are_not_requests(self):
        for text in ("হাই", "ধন্যবাদ", "দাম কত?", "compass", "bypass", "পাস করেছি", "", "   ",
                     "কম্বো প্যাক কিনতে চাই", "পাসওয়ার্ড " + "x" * 200):
            self.assertFalse(pr.looks_like_request(text), text)

    def test_command_and_order_code(self):
        self.assertTrue(pr.is_password_command("/password"))
        self.assertTrue(pr.is_password_command("/password@MyBot MAX-250101-ABCDEF"))
        self.assertFalse(pr.is_password_command("/preset_password 1 abc"))
        self.assertFalse(pr.is_password_command("/passwordx"))
        self.assertEqual(pr.extract_order_code("পাসওয়ার্ড max-250101-abcdef দিন"), "MAX-250101-ABCDEF")
        self.assertIsNone(pr.extract_order_code("পাসওয়ার্ড দিন"))


class WindowRuleTests(unittest.TestCase):
    def test_defaults_are_24_hours_and_3_times(self):
        self.assertEqual((pr.LIMIT, pr.WINDOW_HOURS), (3, 24))

    def test_decide(self):
        t = 1_000_000.0
        self.assertEqual(pr.decide(None, 0, t), "first")
        self.assertEqual(pr.decide(t, 0, t + 1), "ok")
        self.assertEqual(pr.decide(t, 2, t + 23 * H), "ok")
        self.assertEqual(pr.decide(t, 3, t + 23 * H), "limit")
        self.assertEqual(pr.decide(t, 0, t + 24 * H + 1), "expired")
        self.assertEqual(pr.decide(t, 3, t + 25 * H), "expired")

    def test_notice_tells_customer_the_rule_in_advance(self):
        text = pr.notice_text()
        self.assertIn("২৪ ঘণ্টা", text)
        self.assertIn("৩ বার", text)
        self.assertIn("আর পাবেন না", text)
        self.assertEqual(pr.time_left_text(23 * H + 5 * 60), "২৩ ঘণ্টা ৫ মিনিট")


class FlowTests(unittest.TestCase):
    def test_first_delivery_not_counted_then_three_more_within_24h(self):
        conn = fresh()
        order(conn, 1, 11, pw_sent=0)  # approve হয়েছে, পাসওয়ার্ড এখনো যায়নি
        t0 = 5_000_000.0
        self.assertEqual(grant(conn, 11, 1, t0), "sent")  # প্রথমবার (গণনায় নয়)
        results = [grant(conn, 11, 1, t0 + (i + 1) * H) for i in range(5)]
        self.assertEqual(results, ["sent", "sent", "sent", "limit", "limit"])  # প্রথমবার বাদে ঠিক ৩ বার
        sent = conn.execute("SELECT COUNT(*) FROM shop_pw_requests WHERE granted=1").fetchone()[0]
        self.assertEqual(sent, 4)  # মোট ৪: প্রথম ১ + আবার ৩

    def test_after_24_hours_nothing_even_if_unused(self):
        conn = fresh()
        order(conn, 1, 11, first_at=5_000_000.0)
        self.assertEqual(grant(conn, 11, 1, 5_000_000.0 + 24 * H + 60), "expired")
        self.assertEqual(grant(conn, 11, 1, 5_000_000.0 + 23 * H), "sent")  # ২৪ ঘণ্টার ভেতরে পায়

    def test_only_the_buyer_id_gets_password(self):
        conn = fresh()
        order(conn, 1, 11, first_at=5_000_000.0)
        self.assertEqual(grant(conn, 99, 1, 5_000_100.0), "missing")  # অন্য আইডি
        self.assertEqual(pr.locked_orders(conn, 99), [])
        self.assertEqual(len(pr.locked_orders(conn, 11)), 1)

    def test_pending_rejected_and_free_orders_never_qualify(self):
        conn = fresh()
        order(conn, 1, 11, pay="Pending")
        order(conn, 2, 11, pay="Rejected")
        order(conn, 3, 11, pid=2)  # ফ্রি প্রোডাক্ট: পাসওয়ার্ড নেই
        self.assertEqual(pr.locked_orders(conn, 11), [])
        self.assertTrue(pr.has_any_order(conn, 11))
        self.assertTrue(pr.has_approved_order(conn, 11))
        self.assertFalse(pr.has_any_order(conn, 12))

    def test_each_order_has_its_own_counter(self):
        conn = fresh()
        order(conn, 1, 11, first_at=5_000_000.0)
        order(conn, 2, 11, first_at=5_000_000.0)
        for i in range(3):
            self.assertEqual(grant(conn, 11, 1, 5_000_100.0 + i), "sent")
        self.assertEqual(grant(conn, 11, 1, 5_000_200.0), "limit")
        self.assertEqual(grant(conn, 11, 2, 5_000_200.0), "sent")  # অন্য অর্ডার আলাদা

    def test_failed_send_is_refunded_so_customer_keeps_the_try(self):
        conn = fresh()
        order(conn, 1, 11, first_at=5_000_000.0)
        for i in range(3):
            self.assertEqual(grant(conn, 11, 1, 5_000_100.0 + i), "sent")
        last = conn.execute("SELECT MAX(id) FROM shop_pw_requests").fetchone()[0]
        pr.refund(conn, last, "blocked")
        self.assertEqual(grant(conn, 11, 1, 5_000_300.0), "sent")  # বার ফেরত পেয়েছে
        self.assertEqual(grant(conn, 11, 1, 5_000_400.0), "limit")

    def test_old_orders_without_first_time_use_delivery_time(self):
        conn = fresh()
        order(conn, 1, 11, pw_sent=1, first_at=None, delivered=5_000_000.0)  # আগের সংস্করণের অর্ডার
        o = pr.locked_orders(conn, 11)[0]
        self.assertEqual(o[4], 5_000_000.0)
        self.assertEqual(grant(conn, 11, 1, 5_000_000.0 + 25 * H), "expired")

    def test_requests_are_recorded_and_listed(self):
        conn = fresh()
        order(conn, 1, 11, first_at=5_000_000.0)
        pr.record(conn, 99, None, False, "no_order", "stranger", "group", now=5_000_050.0)
        grant(conn, 11, 1, 5_000_100.0)
        rows = pr.recent(conn, 10)
        self.assertEqual([(r[1], r[4], r[5]) for r in rows], [(11, 1, "repeat"), (99, 0, "no_order")])

    def test_schema_upgrade_adds_first_time_column(self):
        cols = {r[1] for r in dbmod.db.execute("PRAGMA table_info(shop_orders)")}
        self.assertIn("password_first_at", cols)
        tables = {r[0] for r in dbmod.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("shop_pw_requests", tables)


class WiringTests(unittest.TestCase):
    src = (ROOT / "commerce.py").read_text(encoding="utf-8")

    def test_commerce_parses_and_has_handlers(self):
        ast.parse(self.src)
        for needle in ("async def password_request", "async def password_pick", "async def pw_log",
                       "_pw_filter", "pw_request.decide", "pw_request.refund", "with_password"):
            self.assertIn(needle, self.src, needle)

    def test_download_does_not_resend_password_by_default(self):
        self.assertIn("with_password=not pw_done", self.src)

    def test_group_requests_get_password_in_inbox_only(self):
        self.assertIn("bot.send_message(\n            user.id,", self.src)  # সবসময় ব্যক্তির ইনবক্সে
        self.assertIn("গ্রুপে পাসওয়ার্ড দেওয়া হয় না", self.src)

    def test_password_command_registered_in_menu(self):
        self.assertIn('("password"', (ROOT / "main.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
