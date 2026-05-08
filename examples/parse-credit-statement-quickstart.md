# parse_credit_statement — quickstart

Parse a bank statement of a credit account (DOCX / PDF / XLSX / CSV) into a
structured JSON consumable by `calculate_credit_debt.py`.

## Use case

You have a bank statement attached to a creditor's claim. You want a
machine-readable list of payments to feed into the counter-calculation
pipeline.

## Prerequisites

```bash
# Always
pip install pyyaml

# Optional — only the format(s) you actually use:
pip install python-docx     # DOCX statements
pip install openpyxl        # XLSX exports
pip install pdfplumber      # PDF statements
```

## Step 1 — run the parser

```bash
python3 core/scripts/parse_credit_statement.py \
    --input statement.csv \
    --output case.json \
    --case-id "DEMO-1"
```

The bank is auto-detected. To force a specific bank tag:

```bash
python3 core/scripts/parse_credit_statement.py \
    --input statement.docx \
    --output case.json \
    --bank vtb \
    --case-id "DEMO-1"
```

Supported bank tags out of the box: `tbank`, `sber`, `vtb`, `other`. Extend
`BANK_SIGNATURES` in the script to add more.

## Step 2 — fill in the credit-agreement parameters

The parser only extracts payments. Open `case.json` and fill in:

```json
{
  "principal": 1500000.00,
  "rate_apr": 14.5,
  "start_date": "2024-03-15",
  "end_date": "2026-05-31"
}
```

These come from the credit agreement, not the statement.

## Step 3 — feed into the calculator

```bash
python3 core/scripts/calculate_credit_debt.py \
    --input case.json \
    --output result.json
```

## What the parser handles

- Date formats: ISO (`2024-03-15`), `DD.MM.YYYY`, `DD/MM/YYYY`,
  `15 марта 2024` (Russian month names).
- Amount formats: `12345.67`, `12345,67`, `12 345,67`, `1 234 567.89`,
  `12,345.67` (US style), with currency suffixes (`руб.`, `RUB`).
- Encodings: UTF-8, UTF-8-BOM, CP1251, KOI8-R for CSV.
- Empty rows in the middle of tables.
- Total/footer rows (skipped — non-date first column).

## Exit codes

```
0 — success
1 — invalid input (file missing, unsupported extension)
2 — required external library not installed (python-docx / openpyxl / pdfplumber)
3 — no rows extracted (statement format too non-standard)
```

## Round-trip self-test

The repository includes a CSV -> parser -> calculator round-trip test
(`tests/test_parse_credit_statement.py::test_round_trip_with_calculator`)
that you can use as a copy-paste reference for your own pipeline.
