import unittest
from datetime import date

from reconcore import norma43
from reconcore.ids import valid_iban, valid_nif
from reconcore.match import subsets_summing
from reconcore.model import BankLine, fmt, norm, to_cents


class Money(unittest.TestCase):
    def test_to_cents(self):
        self.assertEqual(to_cents("1.234,56"), 123456)
        self.assertEqual(to_cents("1,234.56"), 123456)
        self.assertEqual(to_cents("-12.5"), -1250)
        self.assertEqual(to_cents("(3.10)"), -310)
        self.assertEqual(to_cents("12,5"), 1250)
        self.assertEqual(to_cents("1.234", decimal=","), 123400)
        self.assertEqual(to_cents("1.234", decimal="."), 123)
        with self.assertRaises(ValueError):
            to_cents("abc")

    def test_fmt_and_norm(self):
        self.assertEqual(fmt(-123456), "-1,234.56")
        self.assertEqual(fmt(5), "0.05")
        self.assertEqual(norm("fra-2026 / 0012"), "FRA20260012")


class Ids(unittest.TestCase):
    def test_nif(self):
        for good in ("12345678Z", "X1234567L", "Y1234567X", "B12345674", "ES 12345678-Z"):
            self.assertTrue(valid_nif(good), good)
        for bad in ("12345678A", "X1234567A", "B12345675", "", "123"):
            self.assertFalse(valid_nif(bad), bad)

    def test_iban(self):
        self.assertTrue(valid_iban("ES91 2100 0418 4502 0005 1332"))
        self.assertTrue(valid_iban("GB82WEST12345698765432"))
        self.assertFalse(valid_iban("ES91 2100 0418 4502 0005 1333"))
        self.assertFalse(valid_iban("ES91 2100"))


class Subsets(unittest.TestCase):
    def test_unique(self):
        self.assertEqual(subsets_summing([500, 300, 150, 700], 950, 3), [[0, 1, 2]])

    def test_ambiguous_returns_two(self):
        self.assertEqual(len(subsets_summing([100, 100, 100], 200, 3)), 2)

    def test_negative_and_limits(self):
        self.assertEqual(subsets_summing([-50, -25, -25], -100, 3), [[0, 1, 2]])
        self.assertEqual(subsets_summing([50, 25, 25], 100, 2), [])
        self.assertEqual(subsets_summing([100], 100, 3), [])

    def test_large_pool_is_fast(self):
        vals = [1000 + 7 * k for k in range(24)]
        self.assertEqual(subsets_summing(vals, 1, 6), [])


class Norma43(unittest.TestCase):
    def account(self):
        a = norma43.Account("2100", "0418", "0200051332", date(2026, 11, 1), date(2026, 11, 30),
                            -5000, "EUR", "ACME SL")
        a.lines = [BankLine("", date(2026, 11, 3), 12100, "TRANSF FRA-2026-0012 NOV", "CLIENTE SL"),
                   BankLine("", date(2026, 11, 5), -4500, "RECIBO LUZ")]
        return a

    def test_round_trip(self):
        text = norma43.write([self.account()])
        self.assertTrue(all(len(r) == 80 for r in text.splitlines()))
        acct = norma43.parse(text)[0]
        self.assertEqual(acct.opening, -5000)
        self.assertEqual(acct.closing, -5000 + 12100 - 4500)
        self.assertEqual([l.amount for l in acct.lines], [12100, -4500])
        self.assertIn("FRA20260012", norm(acct.lines[0].text))
        self.assertEqual(acct.lines[0].counterparty, "CLIENTE SL")
        self.assertEqual(acct.lines[0].date, date(2026, 11, 3))

    def test_footer_mismatch_is_caught(self):
        text = norma43.write([self.account()]).replace("00000000012100", "00000000012200", 1)
        with self.assertRaises(norma43.Norma43Error):
            norma43.parse(text)

    def test_bad_order(self):
        with self.assertRaises(norma43.Norma43Error):
            norma43.parse("22" + " " * 78)


if __name__ == "__main__":
    unittest.main()
