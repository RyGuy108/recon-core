"""Records and money. Amounts are integer cents so sums are exact."""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation


def to_cents(text, decimal=None):
    """Parse '1.234,56', '1,234.56', '-12.5' or '1234' into integer cents.

    Pass decimal="," or decimal="." when a file's convention is known, since
    '1.234' alone could mean either.
    """
    s = str(text).strip().replace(" ", "").replace("\u20ac", "").replace("$", "")
    if not s:
        raise ValueError("empty amount")
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("-()+")
    if decimal == ",":
        s = s.replace(".", "").replace(",", ".")
    elif decimal == ".":
        s = s.replace(",", "")
    elif "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = head.replace(",", "") + "." + tail if len(tail) != 3 else s.replace(",", "")
    try:
        cents = int((Decimal(s) * 100).quantize(Decimal(1)))
    except InvalidOperation:
        raise ValueError(f"not an amount: {text!r}") from None
    return -cents if neg else cents


def fmt(cents):
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    return f"{sign}{c // 100:,}.{c % 100:02d}"


def norm(text):
    """Uppercase letters and digits only, for comparing references."""
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


@dataclass
class BankLine:
    id: str
    date: date
    amount: int  # cents, money in is positive
    text: str = ""
    counterparty: str = ""
    currency: str = "EUR"


@dataclass
class Item:
    """An invoice or ledger entry that should show up in the bank."""

    id: str
    date: date
    amount: int  # cents, as the bank should see it (receivable +, payable -)
    ref: str = ""
    counterparty: str = ""
    tax_id: str = ""
    currency: str = "EUR"
    extra: dict = field(default_factory=dict)
