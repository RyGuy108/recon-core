# recon-core

Matches bank lines to invoices or ledger entries using fixed rules, with a reason for every match. When more than one answer fits, it stops and asks a person.

Matching bank lines to invoices takes up much of a month-end close. An auditor or a gestor needs to see why two records were paired, and a run has to come out the same when it is repeated. recon-core keeps the arithmetic deterministic: no model decides a match, and every run is sealed with the hashes of its inputs so it can be replayed exactly.

Standard library only. Python 3.9+.

## See it run

![Terminal: matching a Norma 43 bank statement against Spanish invoices, with a reason for each match](docs/images/es.png)

1. **Summary:** 6 of 8 bank lines matched to 8 of 13 invoices, counted by rule.
2. **Reference match:** the transfer text names the invoice number and the amount is equal.
3. **Partial payment:** 1,000.00 paid against FRA-2026-0103, with 1,420.00 still owed; a later transfer closes it.
4. **Combined:** one transfer pays three invoices that add up exactly.
5. **Needs a person:** two invoices fit this line equally well, so nothing is matched.
6. **Item checks:** a likely duplicate invoice and a tax id that fails its check letter.
7. **Seal:** the hash of the run record written to `run.json`.

![Terminal: matching a US bank CSV against a ledger, with a card fee and a Stripe payout](docs/images/us.png)

1. **Fee rule:** the bank got 990.00 less a 29.00 card fee, inside the 3.5% + 0.50 default.
2. **Stripe payout:** one payout matches three charges after their known fees.
3. **Unmatched:** a deposit with nothing to match stays open.

![Terminal: verify passes on the original run and fails when the record or an input file is changed](docs/images/verify.png)

1. **Replay:** the same files and rules give the same result.
2. **Edited record:** changing an amount inside `run.json` breaks the seal.
3. **Changed input:** a different invoices file no longer matches the hash stored in the run.

Reproduce with the Quick start commands below; the last image edits copies of `run.json` and `facturas.csv` with `sed` before running `verify`.

## What it reads

- **Spanish bank statements in Norma 43 (AEB Cuaderno 43).** Footer counts and totals are checked against the movements, so a cut or edited file is caught before matching.
- **Bank CSVs**, with any delimiter and either decimal mark.
- **Items CSV:** invoices, bills or ledger entries, with an optional known fee per item (Stripe charges, for example) and an optional `kind` of `payable` for money going out.

## Rules, strongest first

| Rule | When it matches |
|---|---|
| `reference` | The bank text names the item's number and the amount is equal. Several numbers that add up exactly also count. |
| `partial` | The text names the number but less was paid. The amount still owed is tracked, and a later payment closes it. |
| `amount_date` | Exactly one open item has this amount inside the date window. |
| `fee` | The bank got the item's amount less a plausible card or platform fee (default up to 3.5% + 0.50). |
| `combined` | One bank line pays several items exactly, such as a Stripe payout or a client paying three invoices at once. The search is bounded, and it prefers items from the same counterparty. |

If two items or two sets of items fit equally well, nothing is matched. The line goes under "Needs a person", listed with its candidates.

It also checks the items themselves:

- likely duplicates (same counterparty with the same number, or the same amount a few days apart)
- Spanish NIF, NIE and CIF check letters, and IBAN check digits

## Quick start

```bash
pip install .
recon-core match --bank examples/es/extracto.n43 --items examples/es/facturas.csv --decimal , --out run.json
recon-core verify run.json --bank examples/es/extracto.n43 --items examples/es/facturas.csv
recon-core match --bank examples/us/bank.csv --items examples/us/ledger.csv --csv matches.csv
recon-core check --items examples/es/facturas.csv
```

Output for the Spanish example:

```
6 of 8 bank lines matched to 8 of 13 items (amount_date 2, combined 1, partial 1, reference 2)

rule         bank line                  amount  items / reason
reference    0200051332-00001         1,210.00  FRA-2026-0101: text names FRA-2026-0101 and the amount is equal
partial      0200051332-00003         1,000.00  FRA-2026-0103: text names FRA-2026-0103; paid 1,000.00, 1,420.00 still owed
reference    0200051332-00007         1,420.00  FRA-2026-0103: text names FRA-2026-0103 and the amount is equal
amount_date  0200051332-00002           605.00  FRA-2026-0102: only open item for 605.00 within the date window
amount_date  0200051332-00005           -96.80  REC-ENDESA-11: only open item for -96.80 within the date window
combined     0200051332-00004         1,089.00  FRA-2026-0104, FRA-2026-0105, FRA-2026-0106: 3 open items add up exactly to 1,089.00

Needs a person (more than one answer fits):
  0200051332-00006: FRA-2026-0107 or FRA-2026-0108

Possible duplicate items:
  FRA-2026-0110 and FRA-2026-0110B: same counterparty and amount 726.00, 1 day apart

Invalid ids:
  FRA-2026-0111: tax_id X1234567A fails its check digit
```

## Sealed runs

`--out` writes a JSON record that holds:

- the SHA-256 of each input file
- the rule settings and the tool version
- every match, ambiguity and open line or item
- a seal: the hash of the whole record

`verify` re-runs from the files and reports whether the record was edited, the inputs changed, or the same inputs now give a different result.

## Settings

`--days-before`, `--days-after`, `--fee-pct`, `--fee-fixed` (cents) and `--max-combined` adjust the rules. CSV columns default to `id, date, amount, ref, counterparty, tax_id, kind, fee, currency` for items and `id, date, amount, text, counterparty, currency` for bank lines. Other names can be mapped from Python with `csvio.read_items(path, columns={...})`.

## Tests

```bash
python -m unittest discover -s tests -t . -v
python examples/make_examples.py   # rebuilds the example files
```
