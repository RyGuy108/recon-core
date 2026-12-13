"""Writes the example files. Run from the repo root: python examples/make_examples.py"""

import csv
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reconcore import norma43  # noqa: E402
from reconcore.ids import CIF_LETTERS  # noqa: E402
from reconcore.model import BankLine  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
D = date


def cif(first, seven):
    """A valid CIF for a company type letter and seven digits."""
    even = sum(int(d) for d in seven[1::2])
    odd = sum(sum(divmod(int(d) * 2, 10)) for d in seven[0::2])
    check = (10 - (even + odd) % 10) % 10
    return first + seven + (str(check) if first in "ABEH" else CIF_LETTERS[check])


def spain():
    out = os.path.join(HERE, "es")
    os.makedirs(out, exist_ok=True)
    invoices = [
        # id, date, amount, kind, counterparty, tax_id
        ("FRA-2026-0101", D(2026, 11, 2), "1.210,00", "receivable", "Talleres Ruiz SL", "B12345674"),
        ("FRA-2026-0102", D(2026, 11, 4), "605,00", "receivable", "Ana Martin Lopez", "12345678Z"),
        ("FRA-2026-0103", D(2026, 11, 6), "2.420,00", "receivable", "Panaderia Sol SL", cif("B", "8765432")),
        ("FRA-2026-0104", D(2026, 11, 7), "363,00", "receivable", "Hostal Mar SL", cif("B", "1111111")),
        ("FRA-2026-0105", D(2026, 11, 7), "484,00", "receivable", "Hostal Mar SL", cif("B", "1111111")),
        ("FRA-2026-0106", D(2026, 11, 8), "242,00", "receivable", "Hostal Mar SL", cif("B", "1111111")),
        ("FRA-2026-0107", D(2026, 11, 10), "300,00", "receivable", "Clinica Vet Norte SL", cif("B", "2222222")),
        ("FRA-2026-0108", D(2026, 11, 11), "300,00", "receivable", "Estudio Lima SL", cif("B", "3333333")),
        ("FRA-2026-0109", D(2026, 11, 14), "1.815,00", "receivable", "Talleres Ruiz SL", "B12345674"),
        ("REC-ENDESA-11", D(2026, 11, 15), "96,80", "payable", "Endesa Energia SAU", cif("A", "8194807")),
        ("FRA-2026-0110", D(2026, 11, 20), "726,00", "receivable", "Ana Martin Lopez", "12345678Z"),
        ("FRA-2026-0110B", D(2026, 11, 21), "726,00", "receivable", "Ana Martin Lopez", "12345678Z"),
        ("FRA-2026-0111", D(2026, 11, 25), "150,00", "receivable", "Bar Puerto", "X1234567A"),
    ]
    with open(os.path.join(out, "facturas.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "date", "amount", "kind", "counterparty", "tax_id"])
        for i, d, a, k, c, t in invoices:
            w.writerow([i, d.strftime("%d/%m/%Y"), a, k, c, t])
    lines = [
        BankLine("", D(2026, 11, 5), 121000, "TRANSF FRA-2026-0101", "TALLERES RUIZ SL"),
        BankLine("", D(2026, 11, 9), 60500, "TRANSFERENCIA", "ANA MARTIN LOPEZ"),
        BankLine("", D(2026, 11, 12), 100000, "PAGO A CUENTA FRA-2026-0103", "PANADERIA SOL SL"),
        BankLine("", D(2026, 11, 13), 108900, "TRANSF FACTURAS NOV", "HOSTAL MAR SL"),
        BankLine("", D(2026, 11, 16), -9680, "RECIBO ENDESA", "ENDESA ENERGIA SAU"),
        BankLine("", D(2026, 11, 18), 30000, "TRANSFERENCIA", ""),
        BankLine("", D(2026, 11, 26), 142000, "RESTO FRA-2026-0103", "PANADERIA SOL SL"),
        BankLine("", D(2026, 11, 28), -1250, "COMISION MANTENIMIENTO", ""),
    ]
    acct = norma43.Account("2100", "0418", "0200051332", D(2026, 11, 1), D(2026, 11, 30),
                           850000, "EUR", "EJEMPLO SERVICIOS SL", lines)
    with open(os.path.join(out, "extracto.n43"), "w", encoding="latin-1") as f:
        f.write(norma43.write([acct]))


def us():
    out = os.path.join(HERE, "us")
    os.makedirs(out, exist_ok=True)
    ledger = [
        # id, date, amount, fee, ref, counterparty
        ("ch_001", D(2026, 11, 3), "120.00", "3.78", "ch_001", "stripe"),
        ("ch_002", D(2026, 11, 3), "45.00", "1.61", "ch_002", "stripe"),
        ("ch_003", D(2026, 11, 4), "310.00", "9.29", "ch_003", "stripe"),
        ("INV-1042", D(2026, 11, 1), "4,800.00", "", "INV-1042", "Northwind Inc"),
        ("INV-1043", D(2026, 11, 6), "2,150.00", "", "INV-1043", "Contoso LLC"),
        ("INV-1044", D(2026, 11, 9), "990.00", "", "INV-1044", "Fabrikam"),
        ("BILL-77", D(2026, 11, 10), "1,200.00", "", "BILL-77", "AWS"),
        ("INV-1045", D(2026, 11, 20), "640.00", "", "INV-1045", "Litware"),
    ]
    with open(os.path.join(out, "ledger.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "date", "amount", "fee", "ref", "counterparty", "kind"])
        for i, d, a, fee, ref, c in ledger:
            w.writerow([i, d.isoformat(), a, fee, ref, c, "payable" if i.startswith("BILL") else "receivable"])
    bank = [
        ("b1", D(2026, 11, 6), "460.32", "STRIPE PAYOUT po_7731", "Stripe"),
        ("b2", D(2026, 11, 7), "4,800.00", "WIRE NORTHWIND INC REF INV-1042", "Northwind Inc"),
        ("b3", D(2026, 11, 12), "2,150.00", "ACH CONTOSO", "Contoso LLC"),
        ("b4", D(2026, 11, 14), "961.00", "CARD SETTLEMENT FABRIKAM", "Fabrikam"),
        ("b5", D(2026, 11, 15), "-1,200.00", "AWS EMEA", "AWS"),
        ("b6", D(2026, 11, 22), "75.00", "UNKNOWN DEPOSIT", ""),
    ]
    with open(os.path.join(out, "bank.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "date", "amount", "text", "counterparty"])
        for row in bank:
            w.writerow([row[0], row[1].isoformat(), *row[2:]])


if __name__ == "__main__":
    spain()
    us()
    print("wrote examples/es and examples/us")
