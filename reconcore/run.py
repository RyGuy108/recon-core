"""A run record holds everything needed to repeat a reconciliation exactly.

Inputs are stored by content hash, so `verify` can say whether a later run
differs because the files changed or because the result did.
"""

import hashlib
import json
import os
from dataclasses import asdict

from . import __version__, csvio, norma43
from .checks import bad_ids, duplicates
from .match import Rules, reconcile


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_bank(path, decimal=None):
    if path.lower().endswith((".n43", ".aeb", ".c43", ".txt")):
        lines = []
        for acct in norma43.read(path):
            lines.extend(acct.lines)
        return lines
    return csvio.read_bank(path, decimal=decimal)


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def build(bank_path, items_path, rules=None, decimal=None):
    rules = rules or Rules()
    bank = load_bank(bank_path, decimal)
    items = csvio.read_items(items_path, decimal=decimal)
    result = reconcile(bank, items, rules)
    record = {
        "tool": "recon-core", "version": __version__,
        "inputs": {"bank": {"path": os.path.basename(bank_path), "sha256": sha256(bank_path)},
                   "items": {"path": os.path.basename(items_path), "sha256": sha256(items_path)}},
        "rules": asdict(rules),
        "decimal": decimal,
        "summary": {
            "bank_lines": len(bank), "items": len(items),
            "matched_lines": sum(len(m.bank) for m in result.matches),
            "matched_items": sum(len(m.items) for m in result.matches),
            "ambiguous": len(result.ambiguous), "open_lines": len(result.open_bank),
            "open_items": len(result.open_items), "partly_paid": len(result.partial),
            "by_rule": _count(m.rule for m in result.matches)},
        "result": result.as_dict(),
        "duplicates": duplicates(items),
        "bad_ids": bad_ids(items),
    }
    record["seal"] = hashlib.sha256(_canon(record).encode()).hexdigest()
    return record


def _count(xs):
    out = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


def verify(record, bank_path, items_path):
    """Returns a list of problems; empty means the run repeats exactly."""
    problems = []
    body = {k: v for k, v in record.items() if k != "seal"}
    if hashlib.sha256(_canon(body).encode()).hexdigest() != record.get("seal"):
        problems.append("the record was edited after it was sealed")
    for kind, path in (("bank", bank_path), ("items", items_path)):
        if sha256(path) != record["inputs"][kind]["sha256"]:
            problems.append(f"the {kind} file is not the one this run used")
    if problems:
        return problems
    again = build(bank_path, items_path, Rules(**record["rules"]), record.get("decimal"))
    if _canon(again["result"]) != _canon(record["result"]):
        problems.append("same inputs and rules gave a different result "
                        f"(recorded with version {record['version']}, now {__version__})")
    return problems
