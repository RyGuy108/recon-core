"""CSV readers for bank lines and items (invoices, ledger entries, payouts)."""

import csv
from datetime import date, datetime

from .model import BankLine, Item, to_cents

DEFAULT_ITEM_COLUMNS = {
    "id": "id", "date": "date", "amount": "amount", "ref": "ref",
    "counterparty": "counterparty", "tax_id": "tax_id", "kind": "kind",
    "fee": "fee", "currency": "currency",
}
DEFAULT_BANK_COLUMNS = {
    "id": "id", "date": "date", "amount": "amount", "text": "text",
    "counterparty": "counterparty", "currency": "currency",
}


def parse_date(text, fmt=None):
    text = text.strip()
    if fmt:
        return datetime.strptime(text, fmt).date()
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, f).date()
        except ValueError:
            continue
    return date.fromisoformat(text[:10])


def _rows(path, delimiter=None):
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        if delimiter is None:
            delimiter = ";" if sample.count(";") > sample.count(",") else ","
        yield from csv.DictReader(f, delimiter=delimiter)


def read_items(path, columns=None, decimal=None, date_format=None):
    cols = {**DEFAULT_ITEM_COLUMNS, **(columns or {})}
    items = []
    for n, row in enumerate(_rows(path), 1):
        get = lambda k: (row.get(cols[k]) or "").strip()
        amount = to_cents(get("amount"), decimal)
        if get("kind").lower() in ("payable", "bill", "expense", "gasto", "recibida"):
            amount = -abs(amount)
        extra = {}
        if get("fee"):
            extra["fee"] = abs(to_cents(get("fee"), decimal))
        items.append(Item(
            id=get("id") or f"row{n}", date=parse_date(get("date"), date_format), amount=amount,
            ref=get("ref") or get("id"), counterparty=get("counterparty"),
            tax_id=get("tax_id"), currency=get("currency") or "EUR", extra=extra))
    return items


def read_bank(path, columns=None, decimal=None, date_format=None):
    cols = {**DEFAULT_BANK_COLUMNS, **(columns or {})}
    lines = []
    for n, row in enumerate(_rows(path), 1):
        get = lambda k: (row.get(cols[k]) or "").strip()
        lines.append(BankLine(
            id=get("id") or f"line{n}", date=parse_date(get("date"), date_format),
            amount=to_cents(get("amount"), decimal), text=get("text"),
            counterparty=get("counterparty"), currency=get("currency") or "EUR"))
    return lines
