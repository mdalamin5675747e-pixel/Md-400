import os
import sqlite3
import unittest

os.environ.setdefault("DB_PATH", ":memory:")
import db as dbmod
import order_rules


class OrderRulesTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.executescript(dbmod.SCHEMA)
        self.db.execute("INSERT INTO shop_profiles(user_id,points,joined) VALUES(1,10,0)")

    def order(self, oid, amount=100, coupon=None):
        self.db.execute("INSERT INTO shop_orders(id,order_code,user_id,product_id,amount,coupon_code,created,updated) "
                        "VALUES(?,?,1,1,?,?,0,0)", (oid, str(oid), amount, coupon))

    def points(self):
        return self.db.execute("SELECT points FROM shop_profiles").fetchone()[0]

    def test_points_spent_once_and_returned_on_expiry(self):
        self.order(1, coupon="X")
        self.assertEqual(order_rules.use_points(self.db, 1, 1), 10)
        self.assertEqual(order_rules.use_points(self.db, 1, 1), 0)
        self.assertEqual(order_rules.expire(self.db), 1)
        self.assertEqual(self.points(), 10)
        self.assertEqual(self.db.execute("SELECT code FROM shop_user_coupon").fetchone()[0], "X")

    def test_order_with_txn_not_expired(self):
        self.order(1)
        self.db.execute("INSERT INTO shop_payments(order_id,user_id,method,transaction_id,created) VALUES(1,1,'bkash','T123',0)")
        self.assertEqual(order_rules.expire(self.db), 0)

    def test_pending_limit(self):
        for i in range(1, order_rules.MAX_PENDING + 1):
            self.order(i)
        self.assertTrue(order_rules.too_many_pending(self.db, 1))


if __name__ == "__main__":
    unittest.main()


class ReportTest(OrderRulesTest):
    def test_vip_report_reminder(self):
        self.db.execute("UPDATE shop_profiles SET total_spending=1600")
        order_rules.upgrade_vip(self.db, 1)
        self.assertEqual(self.db.execute("SELECT vip_level FROM shop_profiles").fetchone()[0], "Gold")
        self.order(9)
        self.assertEqual(len(order_rules.to_remind(self.db, now=20000)), 1)
        self.assertIn("৳0", order_rules.report(self.db))
