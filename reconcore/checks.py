"""Checks on the items themselves: duplicates and bad tax ids or IBANs."""

from collections import defaultdict

from .ids import valid_iban, valid_nif
from .model import fmt, norm


def duplicates(items, days=3):
    """Groups of items that look like the same invoice entered twice."""
    found = []
    seen = set()
    by_number = defaultdict(list)
    for i in items:
        who = norm(i.tax_id) or norm(i.counterparty)
        if i.ref and who:
            by_number[(who, norm(i.ref))].append(i)
    for (who, ref), group in by_number.items():
        if len(group) > 1:
            ids = tuple(sorted(i.id for i in group))
            seen.add(ids)
            found.append({"items": list(ids), "reason": f"same counterparty and number {group[0].ref}"})
    by_amount = defaultdict(list)
    for i in items:
        who = norm(i.tax_id) or norm(i.counterparty)
        if who:
            by_amount[(who, i.amount)].append(i)
    for (_, amount), group in by_amount.items():
        group.sort(key=lambda i: i.date)
        for a, b in zip(group, group[1:]):
            ids = tuple(sorted((a.id, b.id)))
            if (b.date - a.date).days <= days and ids not in seen and norm(a.ref) != norm(b.ref):
                seen.add(ids)
                found.append({"items": list(ids),
                              "reason": f"same counterparty and amount {fmt(amount)}, "
                                        + _apart((b.date - a.date).days)})
    return found


def bad_ids(items):
    out = []
    for i in items:
        if i.tax_id and not valid_nif(i.tax_id):
            out.append({"item": i.id, "field": "tax_id", "value": i.tax_id})
        iban = i.extra.get("iban")
        if iban and not valid_iban(iban):
            out.append({"item": i.id, "field": "iban", "value": iban})
    return out


def _apart(days):
    return "same day" if days == 0 else f"{days} day{'s' if days != 1 else ''} apart"
