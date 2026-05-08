# calculate_credit_debt — quickstart

Deterministic counter-calculation of consumer-credit debt under the Russian
Civil Code (Arts. 319, 333, 395 CC RF).

## Use case

Counsel wants an independent, reproducible calculation of principal balance,
interest, and statutory penalty for a credit-agreement dispute, suitable for
filing as an appendix to a court submission.

The script is **pure Python + Decimal** — no LLM arithmetic. The result is
byte-identical across machines and runs given the same input and the same
embedded YAML snapshot of the Bank of Russia key rate.

## Prerequisites

```bash
pip install pyyaml
```

## Step 1 — prepare a case JSON

Create `case.json`:

```json
{
  "case_id": "DEMO-1",
  "principal": 1500000.00,
  "rate_apr": 14.5,
  "currency": "RUB",
  "start_date": "2024-03-15",
  "end_date": "2026-05-31",
  "payments": [
    {"date": "2024-04-15", "amount": 25000.00, "type": "regular"},
    {"date": "2024-05-15", "amount": 25000.00, "type": "regular"},
    {"date": "2024-06-15", "amount": 25000.00, "type": "regular"}
  ],
  "creditor_calculation": {
    "principal_due": 1450000.00,
    "interest_due": 100000.00,
    "neustoyka_due": 50000.00
  }
}
```

The `creditor_calculation` block is optional — when present, the script will
include a delta against the creditor's claim in the output.

## Step 2 — run the calculator

```bash
python3 core/scripts/calculate_credit_debt.py \
    --input case.json \
    --output result.json
```

Optional: use a custom Bank of Russia key-rate YAML.

```bash
python3 core/scripts/calculate_credit_debt.py \
    --input case.json \
    --output result.json \
    --cbr-rates-yml /path/to/your-keyrate.yml
```

## Step 3 — inspect the output

`result.json` contains:

- `calculated.principal_remaining` — outstanding principal after all
  payments are applied per CC Art. 319.
- `calculated.interest_due` — accrued contract interest.
- `calculated.neustoyka_395` — statutory penalty per CC Art. 395 over the
  delinquency window, broken down by sub-periods of the key rate.
- `disproportionality` — proportionality assessment per CC Art. 333 plus
  Plenum No. 7 (2016-03-24).
- `comparison` — per-line delta vs. the creditor's calculation (only if
  `creditor_calculation` was provided).
- `attribution` — Bank of Russia source URL and last-synced date.
- `markdown_summary` — ready-to-paste summary block (Russian) for inclusion
  in a procedural document.

## Exit codes

```
0 — success
1 — invalid input (format, types, ranges)
2 — Bank of Russia key-rate snapshot unavailable
3 — data error (negative values, contradictory dates)
```

## Disclaimer

This script does not replace legal counsel. Always verify the embedded key
rate snapshot against the Bank of Russia primary source before filing.
