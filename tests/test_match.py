import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta

from reconcore import cli
from reconcore.checks import duplicates
from reconcore.match import Rules, reconcile
from reconcore.model import BankLine, Item

EX = os.path.join(os.path.dirname(__file__), "..", "examples")
D0 = date(2026, 11, 1)


def item(i, day, cents, ref=None, who="", **extra):
    return Item(i, D0 + timedelta(days=day), cents, ref or i, who, extra=extra)


def line(i, day, cents, text="", who=""):
    return BankLine(i, D0 + timedelta(days=day), cents, text, who)


class Matching(unittest.TestCase):
    def rules_by_line(self, res):
        return {m.bank[0]: (m.rule, m.items) for m in res.matches}

    def test_reference_beats_amount(self):
        items = [item("INV-1", 0, 5000), item("INV-2", 0, 5000)]
        res = reconcile([line("b", 3, 5000, "pay inv 2")], items)
        self.assertEqual(self.rules_by_line(res)["b"], ("reference", ["INV-2"]))
        self.assertEqual(res.open_items, ["INV-1"])

    def test_same_amount_twice_is_not_guessed(self):
        items = [item("A1", 0, 5000), item("A2", 1, 5000)]
        res = reconcile([line("b", 3, 5000, "transfer")], items)
        self.assertEqual(res.matches, [])
        self.assertEqual(res.ambiguous[0]["candidates"], [["A1"], ["A2"]])

    def test_date_window(self):
        res = reconcile([line("b", 90, 5000)], [item("A1", 0, 5000)])
        self.assertEqual(res.open_bank, ["b"])
        res = reconcile([line("b", 90, 5000)], [item("A1", 0, 5000)], Rules(date_after=120))
        self.assertEqual(len(res.matches), 1)

    def test_partial_then_rest(self):
        items = [item("FRA-9", 0, 10000)]
        bank = [line("b1", 2, 4000, "a cuenta FRA-9"), line("b2", 9, 6000, "resto FRA-9")]
        res = reconcile(bank, items)
        self.assertEqual([m.rule for m in res.matches], ["partial", "reference"])
        self.assertEqual(res.partial, {})
        self.assertEqual(res.open_items, [])

    def test_partial_still_owed(self):
        res = reconcile([line("b1", 2, 4000, "FRA-9")], [item("FRA-9", 0, 10000)])
        self.assertEqual(res.partial, {"FRA-9": 6000})
        self.assertEqual(res.open_items, [])

    def test_known_fee_and_guessed_fee(self):
        items = [item("ch_1", 0, 10000, fee=320), item("INV-5", 0, 99000)]
        bank = [line("b1", 2, 9680, "payout"), line("b2", 3, 96100, "card settlement")]
        got = self.rules_by_line(reconcile(bank, items))
        self.assertEqual(got["b1"], ("amount_date", ["ch_1"]))
        self.assertEqual(got["b2"][0], "fee")

    def test_fee_too_large_is_not_a_fee(self):
        res = reconcile([line("b", 2, 80000)], [item("INV-5", 0, 99000)])
        self.assertEqual(res.matches, [])

    def test_combined_payout(self):
        items = [item("c1", 0, 12000), item("c2", 0, 4500), item("c3", 1, 31000), item("c4", 1, 999)]
        res = reconcile([line("p", 3, 47500, "payout")], items)
        self.assertEqual(self.rules_by_line(res)["p"], ("combined", ["c1", "c2", "c3"]))

    def test_combined_ambiguous(self):
        items = [item("x", 0, 100), item("y", 0, 100), item("z", 0, 100)]
        res = reconcile([line("p", 1, 200)], items)
        self.assertEqual(res.matches, [])
        self.assertEqual(res.ambiguous[0]["rule"], "combined")

    def test_counterparty_narrows_combined(self):
        items = [item("h1", 0, 100, who="Hostal Mar"), item("h2", 0, 100, who="Hostal Mar"),
                 item("o1", 0, 100, who="Other")]
        res = reconcile([line("p", 1, 200, "transf", who="HOSTAL MAR SL")], items)
        self.assertEqual(self.rules_by_line(res)["p"], ("combined", ["h1", "h2"]))

    def test_payable_sign(self):
        res = reconcile([line("b", 1, -9680, "recibo")], [item("R1", 0, -9680), item("I1", 0, 9680)])
        self.assertEqual(self.rules_by_line(res)["b"], ("amount_date", ["R1"]))

    def test_currency_must_match(self):
        it = item("I1", 0, 5000)
        it.currency = "USD"
        res = reconcile([line("b", 1, 5000)], [it])
        self.assertEqual(res.matches, [])

    def test_duplicates(self):
        items = [item("F1", 0, 7260, ref="F-10", who="Ana"), item("F2", 1, 7260, ref="F-10B", who="Ana"),
                 item("F3", 0, 100, ref="F-11", who="Bo"), item("F4", 20, 100, ref="F-11", who="Bo")]
        found = {tuple(d["items"]) for d in duplicates(items)}
        self.assertEqual(found, {("F1", "F2"), ("F3", "F4")})


class Examples(unittest.TestCase):
    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(list(args))
        return code, out.getvalue()

    def test_spain_example(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        bank, items = os.path.join(EX, "es", "extracto.n43"), os.path.join(EX, "es", "facturas.csv")
        rec_path = os.path.join(tmp, "run.json")
        code, out = self.run_cli("match", "--bank", bank, "--items", items, "--decimal", ",",
                                 "--out", rec_path, "--csv", os.path.join(tmp, "m.csv"))
        self.assertEqual(code, 0)
        with open(rec_path) as f:
            rec = json.load(f)
        self.assertEqual(rec["summary"]["by_rule"],
                         {"reference": 2, "partial": 1, "amount_date": 2, "combined": 1})
        self.assertEqual(len(rec["result"]["ambiguous"]), 1)
        self.assertEqual(len(rec["duplicates"]), 1)
        self.assertEqual([b["item"] for b in rec["bad_ids"]], ["FRA-2026-0111"])
        code, out = self.run_cli("verify", rec_path, "--bank", bank, "--items", items)
        self.assertEqual(code, 0)
        rec["result"]["matches"].pop()
        with open(rec_path, "w") as f:
            json.dump(rec, f)
        code, out = self.run_cli("verify", rec_path, "--bank", bank, "--items", items)
        self.assertEqual(code, 1)
        self.assertIn("edited after it was sealed", out)

    def test_verify_notices_changed_input(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        bank = os.path.join(tmp, "bank.csv")
        shutil.copy(os.path.join(EX, "us", "bank.csv"), bank)
        items = os.path.join(EX, "us", "ledger.csv")
        rec_path = os.path.join(tmp, "run.json")
        self.run_cli("match", "--bank", bank, "--items", items, "--out", rec_path)
        with open(bank, "a") as f:
            f.write("b7,2026-11-30,10.00,EXTRA,\n")
        code, out = self.run_cli("verify", rec_path, "--bank", bank, "--items", items)
        self.assertEqual(code, 1)
        self.assertIn("bank file is not the one", out)

    def test_us_example(self):
        code, out = self.run_cli("match", "--bank", os.path.join(EX, "us", "bank.csv"),
                                 "--items", os.path.join(EX, "us", "ledger.csv"))
        self.assertIn("5 of 6 bank lines", out)
        self.assertIn("combined", out)

    def test_check_command(self):
        code, out = self.run_cli("check", "--items", os.path.join(EX, "es", "facturas.csv"), "--strict")
        self.assertEqual(code, 1)
        self.assertIn("X1234567A", out)


if __name__ == "__main__":
    unittest.main()
