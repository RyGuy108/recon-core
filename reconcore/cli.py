"""recon-core command line."""

import argparse
import csv
import json
import sys

from . import __version__, csvio
from .checks import bad_ids, duplicates
from .match import Rules
from .model import fmt
from .run import build, verify


def render(rec):
    s = rec["summary"]
    r = rec["result"]
    out = [f"{s['matched_lines']} of {s['bank_lines']} bank lines matched to "
           f"{s['matched_items']} of {s['items']} items "
           + "(" + ", ".join(f"{k} {v}" for k, v in sorted(s["by_rule"].items())) + ")"]
    if r["matches"]:
        out.append("")
        out.append(f"{'rule':<12} {'bank line':<20} {'amount':>12}  items / reason")
        for m in r["matches"]:
            out.append(f"{m['rule']:<12} {m['bank'][0][:20]:<20} {fmt(m['amount']):>12}  "
                       f"{', '.join(m['items'])}: {m['reason']}")
    if r["ambiguous"]:
        out.append("\nNeeds a person (more than one answer fits):")
        for a in r["ambiguous"]:
            opts = " or ".join("+".join(c) for c in a["candidates"])
            out.append(f"  {a['bank']}: {opts}")
    if r["partial"]:
        out.append("\nPartly paid:")
        for item, left in r["partial"].items():
            out.append(f"  {item}: {fmt(left)} still owed")
    if r["open_bank"]:
        out.append("\nBank lines with no match: " + ", ".join(r["open_bank"]))
    if r["open_items"]:
        out.append("Items not seen in the bank: " + ", ".join(r["open_items"]))
    if rec["duplicates"]:
        out.append("\nPossible duplicate items:")
        for d in rec["duplicates"]:
            out.append(f"  {' and '.join(d['items'])}: {d['reason']}")
    if rec["bad_ids"]:
        out.append("\nInvalid ids:")
        for b in rec["bad_ids"]:
            out.append(f"  {b['item']}: {b['field']} {b['value']} fails its check digit")
    out.append(f"\nseal {rec['seal'][:16]}")
    return "\n".join(out)


def cmd_match(a):
    rules = Rules(date_before=a.days_before, date_after=a.days_after,
                  fee_pct=a.fee_pct, fee_fixed=a.fee_fixed, max_combined=a.max_combined)
    rec = build(a.bank, a.items, rules, a.decimal)
    print(render(rec))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=2, default=str)
        print(f"wrote {a.out}")
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["rule", "bank_line", "items", "amount", "difference", "reason"])
            for m in rec["result"]["matches"]:
                w.writerow([m["rule"], ";".join(m["bank"]), ";".join(m["items"]),
                            fmt(m["amount"]), fmt(m["difference"]), m["reason"]])
        print(f"wrote {a.csv}")
    return 0


def cmd_verify(a):
    with open(a.record, encoding="utf-8") as f:
        rec = json.load(f)
    problems = verify(rec, a.bank, a.items)
    if problems:
        for p in problems:
            print("FAIL:", p)
        return 1
    print("OK: same inputs, same rules, same result")
    return 0


def cmd_check(a):
    items = csvio.read_items(a.items, decimal=a.decimal)
    d, b = duplicates(items), bad_ids(items)
    for x in d:
        print(f"duplicate? {' and '.join(x['items'])}: {x['reason']}")
    for x in b:
        print(f"invalid {x['field']} on {x['item']}: {x['value']}")
    if not d and not b:
        print(f"{len(items)} items, no duplicates or invalid ids found")
    return 1 if (d or b) and a.strict else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="recon-core", description="Match bank lines to invoices and explain why.")
    p.add_argument("--version", action="version", version=f"recon-core {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("match", help="reconcile a bank file against items")
    m.add_argument("--bank", required=True, help="Norma 43 file (.n43/.aeb/.c43/.txt) or CSV")
    m.add_argument("--items", required=True, help="CSV of invoices or ledger entries")
    m.add_argument("--out", help="write the sealed run record here")
    m.add_argument("--csv", help="write matches as CSV")
    m.add_argument("--decimal", choices=[",", "."], help="decimal mark used in CSV amounts")
    m.add_argument("--days-before", type=int, default=10)
    m.add_argument("--days-after", type=int, default=45)
    m.add_argument("--fee-pct", type=float, default=0.035)
    m.add_argument("--fee-fixed", type=int, default=50, help="cents")
    m.add_argument("--max-combined", type=int, default=6)
    m.set_defaults(fn=cmd_match)

    v = sub.add_parser("verify", help="repeat a sealed run and confirm the result")
    v.add_argument("record")
    v.add_argument("--bank", required=True)
    v.add_argument("--items", required=True)
    v.set_defaults(fn=cmd_verify)

    c = sub.add_parser("check", help="find duplicate items and invalid tax ids or IBANs")
    c.add_argument("--items", required=True)
    c.add_argument("--decimal", choices=[",", "."])
    c.add_argument("--strict", action="store_true", help="exit 1 if anything is found")
    c.set_defaults(fn=cmd_check)

    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
