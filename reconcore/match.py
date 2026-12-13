"""The matcher. Rules run in passes, strongest evidence first, and never guess.

Pass 1  reference   the item's number appears in the bank text and the amount is equal
Pass 2  partial     the number appears but the bank paid less: a part payment
Pass 3  amount_date one open item with the same amount in the date window, and only one
Pass 4  fee         the bank received the item's amount minus a card or platform fee
Pass 5  combined    one bank line pays several items exactly (a payout or a batch transfer)

When two or more candidates fit equally well, nothing is matched and the line is
reported as ambiguous with its candidates. A person decides.
"""

from dataclasses import dataclass, field

from .model import fmt, norm


@dataclass
class Rules:
    date_before: int = 10       # an item can be paid up to this many days before its date
    date_after: int = 45        # or this many days after
    fee_pct: float = 0.035      # largest fee as a share of the amount, when no fee is given
    fee_fixed: int = 50         # plus this many cents
    max_combined: int = 6       # most items one bank line can pay
    max_candidates: int = 24    # most open items searched for a combined payment
    min_ref_len: int = 4        # shorter references are too easy to find by chance


@dataclass
class Match:
    rule: str
    bank: list
    items: list
    amount: int
    difference: int = 0
    reason: str = ""

    def as_dict(self):
        return {"rule": self.rule, "bank": self.bank, "items": self.items,
                "amount": self.amount, "difference": self.difference, "reason": self.reason}


@dataclass
class Result:
    matches: list = field(default_factory=list)
    ambiguous: list = field(default_factory=list)
    open_bank: list = field(default_factory=list)
    open_items: list = field(default_factory=list)
    partial: dict = field(default_factory=dict)  # item id -> cents still owed

    def as_dict(self):
        return {"matches": [m.as_dict() for m in self.matches], "ambiguous": self.ambiguous,
                "open_bank": self.open_bank, "open_items": self.open_items,
                "partial": self.partial}


def _in_window(item, line, rules):
    days = (line.date - item.date).days
    return -rules.date_before <= days <= rules.date_after


def _expected(item):
    """What the bank should show: the amount, less a known fee."""
    fee = item.extra.get("fee", 0)
    return item.amount - fee if item.amount > 0 else item.amount + fee


def reconcile(bank_lines, items, rules=None):
    rules = rules or Rules()
    res = Result()
    bank = sorted(bank_lines, key=lambda l: (l.date, l.id))
    open_items = {i.id: i for i in sorted(items, key=lambda i: (i.date, i.id))}
    owed = {i.id: _expected(i) for i in items}
    used = set()

    def take(rule, line, its, reason, diff=0):
        res.matches.append(Match(rule, [line.id], [i.id for i in its], line.amount, diff, reason))
        used.add(line.id)

    # Pass 1 and 2: references.
    for line in bank:
        text = norm(line.text)
        hits = [i for i in open_items.values()
                if len(norm(i.ref)) >= rules.min_ref_len and norm(i.ref) in text
                and (i.amount > 0) == (line.amount > 0) and i.currency == line.currency]
        if not hits:
            continue
        if len(hits) == 1:
            item = hits[0]
            if line.amount == owed[item.id]:
                take("reference", line, [item], f"text names {item.ref} and the amount is equal")
                del open_items[item.id]
                res.partial.pop(item.id, None)
            elif abs(line.amount) < abs(owed[item.id]):
                owed[item.id] -= line.amount
                res.partial[item.id] = owed[item.id]
                take("partial", line, [item],
                     f"text names {item.ref}; paid {fmt(line.amount)}, "
                     f"{fmt(owed[item.id])} still owed", diff=owed[item.id])
            # Overpayment with a reference is left for a person to look at.
            continue
        total = sum(owed[i.id] for i in hits)
        if total == line.amount:
            take("reference", line, hits,
                 "text names " + ", ".join(i.ref for i in hits) + " and they add up exactly")
            for i in hits:
                del open_items[i.id]

    # Pass 3: unique amount and date.
    for line in bank:
        if line.id in used:
            continue
        cands = [i for i in open_items.values()
                 if owed[i.id] == line.amount and _in_window(i, line, rules)
                 and i.currency == line.currency]
        if len(cands) == 1:
            item = cands[0]
            take("amount_date", line, [item],
                 f"only open item for {fmt(line.amount)} within the date window")
            del open_items[item.id]
        elif len(cands) > 1:
            res.ambiguous.append({"bank": line.id, "rule": "amount_date",
                                  "candidates": [[i.id] for i in cands]})
            used.add(line.id)

    # Pass 4: amount less a fee, for items with no known fee.
    for line in bank:
        if line.id in used or line.amount <= 0:
            continue
        cands = []
        for i in open_items.values():
            if "fee" in i.extra or i.amount <= 0 or i.currency != line.currency:
                continue
            fee = i.amount - line.amount
            if 0 < fee <= i.amount * rules.fee_pct + rules.fee_fixed and _in_window(i, line, rules):
                cands.append((i, fee))
        if len(cands) == 1:
            item, fee = cands[0]
            take("fee", line, [item],
                 f"{fmt(item.amount)} less a fee of {fmt(fee)} "
                 f"({100 * fee / item.amount:.2f}%)", diff=fee)
            del open_items[item.id]
        elif len(cands) > 1:
            res.ambiguous.append({"bank": line.id, "rule": "fee",
                                  "candidates": [[i.id] for i, _ in cands]})
            used.add(line.id)

    # Pass 5: one line pays several items exactly.
    for line in bank:
        if line.id in used:
            continue
        pool = [i for i in open_items.values()
                if (owed[i.id] > 0) == (line.amount > 0) and _in_window(i, line, rules)
                and i.currency == line.currency and abs(owed[i.id]) <= abs(line.amount)]
        if line.counterparty:
            same = [i for i in pool if i.counterparty and
                    norm(i.counterparty) in norm(line.counterparty + line.text)]
            pool = same or pool
        pool = sorted(pool, key=lambda i: (abs((line.date - i.date).days), i.id))[: rules.max_candidates]
        found = subsets_summing([owed[i.id] for i in pool], line.amount, rules.max_combined, limit=2)
        if len(found) == 1:
            its = sorted((pool[k] for k in found[0]), key=lambda i: (i.date, i.id))
            take("combined", line, its,
                 f"{len(its)} open items add up exactly to {fmt(line.amount)}")
            for i in its:
                del open_items[i.id]
        elif len(found) > 1:
            res.ambiguous.append({"bank": line.id, "rule": "combined",
                                  "candidates": [[pool[k].id for k in s] for s in found]})
            used.add(line.id)

    res.open_bank = [l.id for l in bank if l.id not in used]
    res.open_items = [i for i in open_items if i not in res.partial]
    return res


def subsets_summing(values, target, max_size, limit=2):
    """Index sets of 2..max_size values that sum to target. Stops after `limit`.

    Values all share target's sign. Depth-first with pruning on the running sum,
    which is fast for the tens of candidates a date window leaves.
    """
    sign = 1 if target >= 0 else -1
    vals = [sign * v for v in values]
    target = sign * target
    order = sorted(range(len(vals)), key=lambda k: -vals[k])
    suffix = [0] * (len(order) + 1)
    for pos in range(len(order) - 1, -1, -1):
        suffix[pos] = suffix[pos + 1] + vals[order[pos]]
    out = []

    def dfs(pos, chosen, total):
        if len(out) >= limit:
            return
        if total == target and len(chosen) >= 2:
            out.append(sorted(chosen))
            return
        if len(chosen) == max_size or pos == len(order) or total + suffix[pos] < target:
            return
        for nxt in range(pos, len(order)):
            v = vals[order[nxt]]
            if total + v > target:
                continue
            chosen.append(order[nxt])
            dfs(nxt + 1, chosen, total + v)
            chosen.pop()
            if len(out) >= limit:
                return

    dfs(0, [], 0)
    return out

