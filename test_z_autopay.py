import asyncio
import os
import unittest
from unittest.mock import AsyncMock

os.environ.setdefault("DB_PATH", ":memory:")
os.environ.setdefault("BOT_TOKEN", "123456:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
os.environ.setdefault("ADMIN_ID", "1")
import autopay
from db import db

SMS = "You have received Tk 100.00 from 01700000000. Fee Tk 0.00. Balance Tk 500.00. TrxID ABC123XYZ9 at 17/12/2026 10:00"


class AutoPayTest(unittest.TestCase):
    def test_parse_rejects_wrong_sender_and_outgoing(self):
        self.assertEqual(autopay.parse_sms("bKash", SMS), ("bkash", 100.0, "ABC123XYZ9"))
        self.assertIsNone(autopay.parse_sms("01700000000", SMS))
        self.assertIsNone(autopay.parse_sms("bKash", "Send Money Tk 100.00 successful. TrxID ABC123XYZ9"))

    def test_matching_sms_delivers_once(self):
        db.execute("INSERT INTO shop_products(id,category,name,price,file_id,file_name,created) VALUES(901,'c','n',100,'F','a.xmp',0)")
        db.execute("INSERT INTO shop_orders(id,order_code,user_id,product_id,amount,created,updated) VALUES(901,'T901',55,901,100,0,0)")
        db.execute("INSERT INTO shop_payments(id,order_id,user_id,method,transaction_id,created) VALUES(901,901,55,'bkash','ABC123XYZ9',0)")
        bot = AsyncMock()
        asyncio.run(autopay.handle_sms(bot, "bKash", SMS))
        asyncio.run(autopay.handle_sms(bot, "bKash", SMS))
        self.assertEqual(db.execute("SELECT status FROM shop_orders WHERE id=901").fetchone()[0], "Completed")
        self.assertEqual(bot.send_document.await_count, 1)


if __name__ == "__main__":
    unittest.main()
