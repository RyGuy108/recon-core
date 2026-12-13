"""Reader for Spanish bank statements in AEB Norma 43 (Cuaderno 43) format.

Record types used:
  11  account header: bank, branch, account, dates, opening balance, currency
  22  movement: dates, concept, debit/credit, amount, document, two references
  23  extra concept lines for the movement before it (up to 5)
  33  account footer: counts and totals of debits and credits, closing balance
  88  end of file

The footer is checked against the movements, so a truncated or edited file is
caught before matching starts.
"""

from dataclasses import dataclass, field
from datetime import date

from .model import BankLine

CURRENCIES = {"978": "EUR", "840": "USD", "826": "GBP"}


class Norma43Error(ValueError):
    pass


def _date(yymmdd):
    return date(2000 + int(yymmdd[0:2]), int(yymmdd[2:4]), int(yymmdd[4:6]))


def _amount(sign_key, digits):
    cents = int(digits)
    return -cents if sign_key == "1" else cents  # 1 = debe (money out), 2 = haber (money in)


@dataclass
class Account:
    bank: str
    branch: str
    number: str
    start: date
    end: date
    opening: int
    currency: str
    holder: str
    lines: list = field(default_factory=list)
    closing: int = 0


def parse(text):
    accounts = []
    acct = None
    last = None
    seq = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        rec = raw.rstrip("\r\n")
        if not rec.strip():
            continue
        if len(rec) < 80:
            rec = rec.ljust(80)
        kind = rec[0:2]
        if kind == "11":
            acct = Account(
                bank=rec[2:6], branch=rec[6:10], number=rec[10:20],
                start=_date(rec[20:26]), end=_date(rec[26:32]),
                opening=_amount(rec[32], rec[33:47]),
                currency=CURRENCIES.get(rec[47:50], rec[47:50]),
                holder=rec[51:77].strip())
            accounts.append(acct)
        elif kind == "22":
            if acct is None:
                raise Norma43Error(f"line {lineno}: movement before any account header")
            seq += 1
            doc, ref1, ref2 = rec[42:52].strip(), rec[52:64].strip(), rec[64:80].strip()
            last = BankLine(
                id=f"{acct.number}-{seq:05d}",
                date=_date(rec[10:16]),
                amount=_amount(rec[27], rec[28:42]),
                text=" ".join(x for x in (ref1, ref2, doc) if x),
                currency=acct.currency)
            last.value_date = _date(rec[16:22])
            last.concept = rec[22:24]
            acct.lines.append(last)
        elif kind == "23":
            if last is None:
                raise Norma43Error(f"line {lineno}: concept line with no movement before it")
            extra = (rec[4:42].strip() + " " + rec[42:80].strip()).strip()
            last.text = (last.text + " " + extra).strip()
            # Banks differ in where they put the other party. This reader takes the
            # second half of the first concept line, which is where `write` puts it.
            if rec[2:4] == "01" and not last.counterparty:
                last.counterparty = rec[42:80].strip()
        elif kind == "33":
            if acct is None:
                raise Norma43Error(f"line {lineno}: footer with no account")
            _check_footer(acct, rec, lineno)
            acct.closing = _amount(rec[58], rec[59:73])
            last = None
        elif kind == "88":
            break
        else:
            raise Norma43Error(f"line {lineno}: unknown record type {kind!r}")
    return accounts


def _check_footer(acct, rec, lineno):
    n_debit, total_debit = int(rec[20:25]), int(rec[25:39])
    n_credit, total_credit = int(rec[39:44]), int(rec[44:58])
    debits = [-l.amount for l in acct.lines if l.amount < 0]
    credits = [l.amount for l in acct.lines if l.amount > 0]
    problems = []
    if n_debit != len(debits) or total_debit != sum(debits):
        problems.append(f"debits: footer says {n_debit} totalling {total_debit}, "
                        f"file has {len(debits)} totalling {sum(debits)}")
    if n_credit != len(credits) or total_credit != sum(credits):
        problems.append(f"credits: footer says {n_credit} totalling {total_credit}, "
                        f"file has {len(credits)} totalling {sum(credits)}")
    closing = _amount(rec[58], rec[59:73])
    if acct.opening + sum(credits) - sum(debits) != closing:
        problems.append("opening balance plus movements does not equal the closing balance")
    if problems:
        raise Norma43Error(f"line {lineno}: footer does not match movements ({'; '.join(problems)})")


def read(path):
    with open(path, encoding="latin-1") as f:
        return parse(f.read())


def write(accounts):
    """Write accounts back out. Used to build test and demo files."""
    out = []

    def amt(cents):
        return ("1" if cents < 0 else "2"), f"{abs(cents):014d}"

    for a in accounts:
        cur = {v: k for k, v in CURRENCIES.items()}.get(a.currency, "978")
        k, v = amt(a.opening)
        out.append(f"11{a.bank:4}{a.branch:4}{a.number:10}{a.start:%y%m%d}{a.end:%y%m%d}"
                   f"{k}{v}{cur}3{a.holder[:26]:26}{'':3}")
        for l in a.lines:
            k, v = amt(l.amount)
            text = l.text or ""
            out.append(f"22{'':4}{a.branch:4}{l.date:%y%m%d}{l.date:%y%m%d}02000{k}{v}"
                       f"{'':10}{'':12}{text[:16]:16}")
            if text[16:] or l.counterparty:
                out.append(f"2301{text[16:54]:38}{l.counterparty[:38]:38}")
        debits = [-l.amount for l in a.lines if l.amount < 0]
        credits = [l.amount for l in a.lines if l.amount > 0]
        closing = a.opening + sum(credits) - sum(debits)
        k, v = amt(closing)
        out.append(f"33{a.bank:4}{a.branch:4}{a.number:10}{len(debits):05d}{sum(debits):014d}"
                   f"{len(credits):05d}{sum(credits):014d}{k}{v}{cur}{'':4}")
    out.append("88" + "9" * 18 + f"{len(out):06d}" + " " * 54)
    return "\n".join(r.ljust(80)[:80] for r in out) + "\n"
