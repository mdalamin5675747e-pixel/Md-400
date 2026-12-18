import os as _os; _os.environ.setdefault("DB_PATH", ":memory:")  # আসল bot.db ছোঁয়া চলবে না
import unittest

from filters import (add_footer, contains_word, duration_label, escalate, is_allowed_url,
                     is_flood, parse_chat, search_rank)


class FilterTests(unittest.TestCase):
    def test_words(self):
        self.assertTrue(contains_word("এটা স্ক্যাম।", ["স্ক্যাম"]))
        self.assertTrue(contains_word("CASI\u200bNO now", ["casino"]))
        self.assertFalse(contains_word("দামি", ["দাম"]))

    def test_urls(self):
        self.assertTrue(is_allowed_url("www.youtube.com/x", ["youtube.com"]))
        self.assertFalse(is_allowed_url("https://youtube.com.evil.io", ["youtube.com"]))

    def test_flood(self):
        results = [is_flood("u", now=i) for i in range(6)]
        self.assertEqual(results, [False] * 5 + [True])

    def test_escalate(self):
        self.assertEqual(escalate(1, 3, 5, 60), ("warn", 0))
        self.assertEqual(escalate(2, 3, 5, 60), ("warn", 0))
        self.assertEqual(escalate(3, 3, 6, 60), ("mute", 60))
        self.assertEqual(escalate(4, 3, 6, 60), ("mute", 120))
        self.assertEqual(escalate(5, 3, 6, 60), ("mute", 240))
        self.assertEqual(escalate(5, 3, 5, 60), ("ban", 0))
        self.assertEqual(escalate(30, 3, 99, 60), ("mute", 7 * 24 * 60))  # সর্বোচ্চ ৭ দিন

    def test_footer(self):
        self.assertEqual(add_footer("পোস্ট", "", 100), "পোস্ট")
        self.assertEqual(add_footer("পোস্ট", "ফুটার", 100), "পোস্ট\n\nফুটার")
        self.assertEqual(add_footer("", "ফুটার", 100), "ফুটার")
        self.assertIsNone(add_footer("a" * 10, "b" * 10, 15))

    def test_search(self):
        items = [(1, "Python guide", "basics", "Tutorial"),
                 (2, "Cooking", "python recipes", "Food"),
                 (3, "বাংলা গাইড", "নতুনদের জন্য", "শিক্ষা")]
        self.assertEqual(search_rank(items, "python"), [1, 2])  # শিরোনামে মিল আগে
        self.assertEqual(search_rank(items, "python food"), [2])
        self.assertEqual(search_rank(items, "গাইড"), [3])
        self.assertEqual(search_rank(items, "zzz"), [])
        self.assertEqual(search_rank(items, "  "), [])

    def test_parse_chat(self):
        self.assertEqual(parse_chat(""), 0)
        self.assertEqual(parse_chat(None), 0)
        self.assertEqual(parse_chat(" -1001234567890 "), -1001234567890)
        self.assertEqual(parse_chat("mychannel"), "@mychannel")
        self.assertEqual(parse_chat("@mychannel"), "@mychannel")
        self.assertEqual(parse_chat("https://t.me/mychannel"), "@mychannel")

    def test_duration(self):
        self.assertEqual(duration_label(60), "১ ঘণ্টা")
        self.assertEqual(duration_label(1440), "১ দিন")
        self.assertEqual(duration_label(90), "৯০ মিনিট")


if __name__ == "__main__":
    unittest.main()
