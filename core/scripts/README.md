# core/scripts — automation scripts

Python automation utilities bundled with `legal-agent-pack`. All scripts
are stand-alone and follow the **deterministic, no-LLM-arithmetic** rule —
court-grade output must be reproducible byte-for-byte.

## Layout

```
core/scripts/
  ├── build_legal_docs.py        # MD -> DOCX with canonical layout
  ├── build_attachments_pack.py  # YAML manifest -> attachments folder + page counts
  ├── patch_docx_inplace.py      # In-place DOCX patches (find/replace, versioning)
  ├── calculate_credit_debt.py   # Counter-calculation under CC RF Arts. 319/333/395
  ├── parse_credit_statement.py  # Bank statement (DOCX/PDF/XLSX/CSV) -> JSON
  ├── calculate_alimony.py       # Alimony under FC RF Arts. 81/83/117 + Plenum 56
  ├── pleenum_collector.py       # VS RF Plenum HTML -> JSON snapshot
  ├── data/                      # Embedded snapshots used by the scripts
  │   ├── cbr-keyrate-history.yml
  │   ├── rosstat-ipc-history.yml
  │   └── pleenum-snapshot__template.json
  └── tests/                     # pytest suite (84+ cases)
```

## DOCX builders

Documented in `docs/canonical-layout.md`. Common parameters:

- Times New Roman 10 pt, 1.5 line spacing,
- A4 (210x297 mm), margins 30/15/20/20 mm,
- left header indent 8.5 cm, bold block labels,
- short hyphen `-` (NOT em-dash) in body,
- no-PDF policy (counsel produces PDF manually before filing).

| Script | Purpose |
|---|---|
| `build_legal_docs.py`       | MD source between triple-backticks -> DOCX with canonical layout. |
| `build_attachments_pack.py` | YAML attachments manifest -> attachments folder, automatic page counts (PDF/DOCX/JPG/PNG/TXT/MD). |
| `patch_docx_inplace.py`     | YAML find/replace patches that preserve manual formatting; auto versions `_v1.0 -> _v1.1` and archives old versions. |

## Legal-domain calculators / parsers

All four scripts are deterministic (Python + Decimal, no LLM arithmetic) and
emit a `markdown_summary` block ready to be pasted into a procedural
document. Output is JSON; all field names are stable across versions.

### `calculate_credit_debt.py`

Counter-calculation of consumer-credit debt for Russian Civil Code disputes.

- Legal basis: CC RF Arts. 319 (allocation order), 333 (proportionality),
  395 (statutory interest at the Bank of Russia key rate); VS RF Plenum
  Resolution No. 7 (2016-03-24).
- Data architecture: 3 layers — embedded YAML (primary) ->
  live API for resync (out of scope here) -> failure exit code 2.
- Embedded YAML: `data/cbr-keyrate-history.yml` (Bank of Russia source URL,
  attribution metadata, sync method).
- CLI:
  ```bash
  python3 core/scripts/calculate_credit_debt.py \
      --input case.json \
      --output result.json \
      [--cbr-rates-yml /path/to/your.yml]
  ```
- Quickstart: `examples/calculate-credit-debt-quickstart.md`.
- Exit codes: `0` ok, `1` invalid input, `2` data source missing, `3`
  data error.

### `parse_credit_statement.py`

Parses a bank statement of a credit account into a structured JSON
compatible with `calculate_credit_debt.py`.

- Formats: DOCX (python-docx), PDF (pdfplumber), XLSX (openpyxl), CSV
  (built-in). Each external library is optional and only required for the
  format you use.
- Auto-detects bank by signature keywords (`tbank`, `sber`, `vtb`,
  generic). Extend `BANK_SIGNATURES` for your locale.
- Handles non-breaking spaces, CP1251/KOI8-R encodings, mixed thousand
  separators, Russian month names.
- CLI:
  ```bash
  python3 core/scripts/parse_credit_statement.py \
      --input statement.csv \
      --output case.json \
      [--bank tbank|sber|vtb|other] \
      [--case-id CASE-1]
  ```
- Quickstart: `examples/parse-credit-statement-quickstart.md`.

### `calculate_alimony.py`

Alimony calculator under the Russian Family Code.

- Two modes:
  1. `share` — share of earnings (FC Art. 81), 1/4, 1/3, 1/2 for 1, 2, 3+
     children, with optional `share_percent` override.
  2. `fixed` — fixed monetary sum (FC Art. 83) indexed proportionally to
     the subject-of-RF children Living Wage growth (FC Art. 117 + VS RF
     Plenum 56 / 2017-12-26 para. 27).
- Data architecture: 3 layers — embedded YAML (primary) -> live API ->
  `_default` federal floor fallback.
- Embedded YAML: `data/rosstat-ipc-history.yml` (CPI history + children
  Living Wage by subject; bundled subjects: `Москва`, `Курская область`,
  `_default`).
- CLI:
  ```bash
  python3 core/scripts/calculate_alimony.py \
      --input case.json \
      --output result.json \
      [--ipc-history-yml /path/to/your.yml]
  ```
- Quickstart: `examples/calculate-alimony-quickstart.md`.

### `pleenum_collector.py`

Semi-manual scraper for VS RF (Supreme Court of Russia) Plenum Resolutions.
Bootstraps a JSON snapshot from a saved HTML page; counsel later fills in
the editorial fields by hand (`common_misuses`, `applicable_when`, `tags`,
`domain`).

- Three modes: offline from local HTML (recommended), explicit URL fetch
  (with `requests`), heuristic URL search.
- Default template: `data/pleenum-snapshot__template.json` (schema-aligned
  with `citation_verifier.py` knowledge bases).
- CLI:
  ```bash
  python3 core/scripts/pleenum_collector.py \
      --pleenum-number 56 --year 2017 \
      --html-input ./saved.html \
      --output ./N56-2017.json
  ```
- Quickstart: `examples/pleenum-collector-quickstart.md`.

## Tests

```bash
cd core/scripts
python3 -m pytest tests/ -v
```

The bundled suite covers:

- 14+ cases — `calculate_credit_debt`
- 30+ cases — `parse_credit_statement` (incl. round-trip with calculator)
- 13+ cases — `calculate_alimony`
- 27+ cases — `pleenum_collector`

84+ tests pass on a clean checkout (Python 3.11+).

## Disclaimers

- These scripts do not replace legal counsel. Always verify the embedded
  data snapshots (`cbr-keyrate-history.yml`, `rosstat-ipc-history.yml`)
  against the primary sources before filing.
- Snapshots are dated (see `last_synced` in each YAML). Resync on your own
  schedule.
- `pleenum_collector.py` is a draft generator. Cross-check item texts
  against the official VS RF publication.
