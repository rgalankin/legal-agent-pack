# calculate_alimony — quickstart

Deterministic alimony calculator under the Russian Family Code (FC RF
Arts. 81, 83, 113, 117).

## Use case

Counsel needs a reproducible, court-ready alimony computation for one of:

- claim to recover alimony,
- objection / counter-claim to reduce alimony,
- debt computation under FC Art. 113.

The script supports two alimony types:

1. **Share** of earnings (FC Art. 81) — 1/4, 1/3, 1/2 for 1, 2, 3+ children
   (or a court override percentage).
2. **Fixed monetary sum** (FMS) (FC Arts. 83, 117) — indexed proportionally
   to the subject-of-RF children Living Wage growth.

Pure Python + Decimal — no LLM arithmetic.

## Prerequisites

```bash
pip install pyyaml
```

## Mode 1 — share of earnings

`case.json`:

```json
{
  "case_id": "DEMO-SHARE",
  "alimony_type": "share",
  "children_count": 1,
  "income_history": [
    {
      "date_from": "2024-01-01",
      "date_to": "2024-12-31",
      "monthly_income": 50000.00,
      "type": "salary"
    }
  ]
}
```

Run:

```bash
python3 core/scripts/calculate_alimony.py \
    --input case.json \
    --output result.json
```

You may override the share with `share_percent` (e.g. court ordered 20%
instead of 25%):

```json
{
  "case_id": "DEMO-OVERRIDE",
  "alimony_type": "share",
  "children_count": 1,
  "share_percent": 20,
  "income_history": [ ... ]
}
```

## Mode 2 — fixed monetary sum with indexation

`case.json`:

```json
{
  "case_id": "DEMO-FIXED",
  "alimony_type": "fixed",
  "children_count": 1,
  "fixed_amount_kratnoye_pmrk": 1.0,
  "subject_rf": "Москва",
  "decision_date": "2024-03-15",
  "current_date": "2026-05-08"
}
```

`fixed_amount_kratnoye_pmrk` is the multiplier of the subject's children
Living Wage. The script splits the period at every Living Wage change and
recomputes monthly = `multiplier * pm_at_period`.

Run the same CLI as Mode 1.

## Subjects supported by the bundled snapshot

Out of the box the embedded YAML ships with:

- `"Москва"` — Moscow.
- `"Курская область"` — Kursk Oblast.
- `"_default"` — federal floor, used when `subject_rf` is unknown.

Extend `core/scripts/data/rosstat-ipc-history.yml` for additional subjects
(structure is documented in the file).

## Use a custom data source

```bash
python3 core/scripts/calculate_alimony.py \
    --input case.json \
    --output result.json \
    --ipc-history-yml /path/to/your-rosstat.yml
```

## Output

`result.json` contains:

- `calculated.type` — `share` or `fixed`.
- `calculated.periods` — per-period breakdown (with monthly amount and
  totals).
- `calculated.total` — grand total in rubles.
- `attribution` — Rosstat source URL and last-synced date.
- `markdown_summary` — ready-to-paste summary (Russian) for procedural docs.

## Exit codes

```
0 — success
1 — invalid input (format, types, ranges)
2 — embedded data source unavailable
3 — data error (negative values, contradictory dates)
```

## Disclaimer

This script does not replace legal counsel. Always verify the embedded
Living Wage values against Rosstat / regional decrees before filing.
