import unittest

from archive_pilot import cap_value


class MarketCapTest(unittest.TestCase):
    def test_display_units(self):
        self.assertEqual(cap_value("2,248억원"), 2248)
        self.assertEqual(cap_value("1조 25억원"), 10025)
        self.assertEqual(cap_value("2조원"), 20000)
        self.assertIsNone(cap_value("N/A"))
        self.assertIsNone(cap_value("123원"))
