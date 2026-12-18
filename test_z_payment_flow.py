"""পেমেন্ট জমা → অ্যাডমিন যাচাই → Approve/Reject → সঠিক ZIP ডেলিভারি: শেষ থেকে শেষ পরীক্ষা।"""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

os.environ.setdefault("DB_PATH", ":memory:")
os.environ.setdefault("BOT_TOKEN", "123456:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
os.environ.setdefault("ADMIN_ID", "1")
import commerce
from config import config
from db import db

BUYER = 777
_n = [0]


def run(coro):
    return asyncio.run(coro)


def msg(text, uid=BUYER):
    return SimpleNamespace(text=text, from_user=SimpleNamespace(id=uid, full_name="Buyer", username="buyer"),
                           answer=AsyncMock())


def new_order(price=200, file_id="FILE-A", name="Premium Preset"):
    _n[0] += 1
    n = _n[0] + 5000
    db.execute("INSERT INTO shop_products(id,category,name,price,file_id,file_name,created) VALUES(?,?,?,?,?,?,0)",
               (n, "c", name, price, file_id, "a.xmp"))
    db.execute("INSERT INTO shop_orders(id,order_code,user_id,product_id,amount,created,updated) VALUES(?,?,?,?,?,0,0)",
               (n, f"MAX-T{n}", BUYER, n, price))
    db.execute("INSERT INTO shop_payments(id,order_id,user_id,method,created) VALUES(?,?,?,?,0)", (n, n, BUYER, "bkash"))
    db.execute("INSERT OR REPLACE INTO shop_payment_sessions(user_id,payment_id,stage,created) VALUES(?,?,?,0)",
               (BUYER, n, "phone"))
    return n


def submit(pay_id, phone, txn, amount, bot):
    for value in (phone, txn, amount):
        run(commerce.collect_payment_details(msg(value), bot))


def admin_cmd(args):
    return SimpleNamespace(from_user=SimpleNamespace(id=config.admin_id), answer=AsyncMock()), SimpleNamespace(args=args)


class PaymentFlowTest(unittest.TestCase):
    def test_form_sends_full_card_to_admin_and_nothing_to_buyer_yet(self):
        n = new_order()
        bot = AsyncMock()
        submit(n, "01712345678", "TX9A8B7C6D", "200", bot)
        bot.send_document.assert_not_awaited()  # যাচাইয়ের আগে ZIP নয়
        text = bot.send_message.await_args.args[1]
        for expected in (str(BUYER), f"MAX-T{n}", "Premium Preset", "৳200", "01712345678", "TX9A8B7C6D"):
            self.assertIn(expected, text)
        self.assertIsNotNone(bot.send_message.await_args.kwargs["reply_markup"])

    def test_approve_delivers_exact_zip_once(self):
        n = new_order(file_id="FILE-EXACT")
        bot = AsyncMock()
        submit(n, "01712345678", "TXONCE0001", "200", bot)
        m, c = admin_cmd(str(n))
        run(commerce.approve_payment(m, c, bot))
        run(commerce.approve_payment(m, c, bot))  # দ্বিতীয়বার
        self.assertEqual(bot.send_document.await_count, 1)
        self.assertEqual(bot.send_document.await_args.args[1], "FILE-EXACT")
        row = db.execute("SELECT status,payment_status,archive_sent,delivered_at FROM shop_orders WHERE id=?", (n,)).fetchone()
        self.assertEqual(row[:3], ("Completed", "Approved", 1))
        self.assertIsNotNone(row[3])

    def test_two_parallel_approvals_send_one_zip(self):
        n = new_order()
        bot = AsyncMock()
        submit(n, "01712345678", "TXPARA0001", "200", bot)
        m, c = admin_cmd(str(n))

        async def both():
            await asyncio.gather(commerce.approve_payment(m, c, bot), commerce.approve_payment(m, c, bot))
        run(both())
        self.assertEqual(bot.send_document.await_count, 1)

    def test_amount_mismatch_blocks_approve(self):
        n = new_order(price=200)
        bot = AsyncMock()
        submit(n, "01712345678", "TXLESS0001", "150", bot)
        self.assertIn("মিলছে না", bot.send_message.await_args.args[1])
        m, c = admin_cmd(str(n))
        run(commerce.approve_payment(m, c, bot))
        bot.send_document.assert_not_awaited()
        self.assertEqual(db.execute("SELECT status FROM shop_payments WHERE id=?", (n,)).fetchone()[0], "Pending")

    def test_duplicate_transaction_id_refused(self):
        bot = AsyncMock()
        first = new_order()
        submit(first, "01712345678", "TXDUP00001", "200", bot)
        second = new_order()
        db.execute("INSERT OR REPLACE INTO shop_payment_sessions(user_id,payment_id,stage,created) VALUES(?,?,?,0)",
                   (BUYER, second, "txid"))
        m = msg("txdup00001")
        run(commerce.collect_payment_details(m, bot))
        self.assertIn("দ্বিতীয়বার", m.answer.await_args.args[0])
        self.assertIsNone(db.execute("SELECT transaction_id FROM shop_payments WHERE id=?", (second,)).fetchone()[0])

    def test_reject_needs_reason_and_tells_buyer(self):
        n = new_order()
        bot = AsyncMock()
        submit(n, "01712345678", "TXREJ00001", "200", bot)
        m, c = admin_cmd(str(n))
        run(commerce.reject_payment(m, c, bot))  # কারণ ছাড়া
        self.assertEqual(db.execute("SELECT status FROM shop_payments WHERE id=?", (n,)).fetchone()[0], "Pending")
        m, c = admin_cmd(f"{n} Transaction ID মেলেনি")
        bot.send_message.reset_mock()
        run(commerce.reject_payment(m, c, bot))
        self.assertEqual(db.execute("SELECT status,note FROM shop_payments WHERE id=?", (n,)).fetchone(),
                         ("Rejected", "Transaction ID মেলেনি"))
        sent_to, sent_text = bot.send_message.await_args.args[:2]
        self.assertEqual(sent_to, BUYER)
        self.assertIn("Transaction ID মেলেনি", sent_text)
        run(commerce.approve_payment(*admin_cmd(str(n)), bot))  # Reject-এর পর Approve নয়
        bot.send_document.assert_not_awaited()

    def test_approve_blocked_if_buyer_details_incomplete(self):
        n = new_order()
        db.execute("UPDATE shop_payments SET transaction_id='TXPART0001' WHERE id=?", (n,))
        bot = AsyncMock()
        run(commerce.approve_payment(*admin_cmd(str(n)), bot))
        bot.send_document.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
