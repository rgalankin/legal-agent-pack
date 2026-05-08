#!/usr/bin/env python3
"""
parse_credit_statement.py — Bank credit statement -> JSON for counter-calculation.

Purpose
-------
Parse a bank statement of a credit account (DOCX/PDF/XLSX/CSV) into a
structured JSON compatible with `calculate_credit_debt.py`. Useful when
counsel needs to reconstruct payment history from a statement attached
to a creditor's claim.

Supported formats
-----------------
    DOCX  via python-docx   — table-based statements
    PDF   via pdfplumber    — printed/screen statements
    XLSX  via openpyxl      — exports from online banking
    CSV   built-in          — direct exports

Bank auto-detection
-------------------
The parser tries to identify the bank from keywords in the first ~20 lines.
If `--bank` is supplied, it is used verbatim. If detection fails, a generic
parser with regex heuristics is applied.

This snapshot ships with signatures for several Russian retail banks
(`tbank`, `sber`, `vtb`). Extend `BANK_SIGNATURES` for your locale.

Operation fields extracted
--------------------------
    - date (YYYY-MM-DD)
    - amount (Decimal, RUB)
    - operation type (regular / late / penalty / principal / interest / other)
    - balance after operation (optional, for cross-validation)

Output JSON shape (compatible with calculate_credit_debt.py):
    {
      "case_id": "...",
      "principal": 0.00,         # filled in manually by counsel
      "rate_apr": 0.00,
      "currency": "RUB",
      "start_date": "YYYY-MM-DD",
      "end_date": "YYYY-MM-DD",
      "payments": [...],
      "_meta": {
        "source_file": "...",
        "bank": "tbank|sber|vtb|other",
        "rows_extracted": N,
        "rows_skipped": M,
        "warnings": [...]
      }
    }

Usage
-----
    python3 parse_credit_statement.py \\
        --input statement.docx \\
        --output case.json \\
        [--bank tbank|sber|vtb|other] \\
        [--case-id "case-1"]

Exit codes
----------
    0 — success
    1 — invalid input (file missing, unsupported extension)
    2 — required external library not installed
    3 — data error (no rows extracted)
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger("parse-credit-statement")


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------
class ParseError(Exception):
    """Base parser exception."""


class UnsupportedFormatError(ParseError):
    """Unsupported file extension."""


class DependencyMissingError(ParseError):
    """A required library is not installed (python-docx/pdfplumber/openpyxl)."""


class NoDataExtractedError(ParseError):
    """No operation rows could be extracted."""


# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------
OperationType = str  # "regular" | "late" | "penalty" | "principal" | "interest" | "other"


@dataclass
class StatementRow:
    """One operation extracted from the statement."""
    op_date: date
    amount: Decimal
    op_type: OperationType = "regular"
    balance_after: Decimal | None = None
    raw_description: str = ""


@dataclass
class ParseResult:
    """Result of parsing one statement file."""
    bank: str
    rows: list[StatementRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rows_skipped: int = 0
    detected_meta: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Helpers: dates, amounts, classification
# ---------------------------------------------------------------------------
DATE_PATTERNS: list[tuple[str, str]] = [
    (r"^\d{4}-\d{2}-\d{2}$", "%Y-%m-%d"),
    (r"^\d{2}\.\d{2}\.\d{4}$", "%d.%m.%Y"),
    (r"^\d{2}/\d{2}/\d{4}$", "%d/%m/%Y"),
    (r"^\d{2}-\d{2}-\d{4}$", "%d-%m-%Y"),
    (r"^\d{1,2}\s+[а-яА-Я]{3,9}\s+\d{4}$", "ru_month"),
]

# Russian month names (full and short forms) — common in Russian bank statements.
RU_MONTHS = {
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4,
    "мая": 5, "июня": 6, "июля": 7, "августа": 8,
    "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
    "янв": 1, "фев": 2, "мар": 3, "апр": 4,
    "май": 5, "июн": 6, "июл": 7, "авг": 8,
    "сен": 9, "окт": 10, "ноя": 11, "дек": 12,
}


def parse_flexible_date(s: str) -> date | None:
    """Try several formats. Return None if all fail."""
    if not s:
        return None
    s = s.strip()
    for pattern, fmt in DATE_PATTERNS:
        if re.match(pattern, s):
            if fmt == "ru_month":
                parts = s.split()
                day = int(parts[0])
                month = RU_MONTHS.get(parts[1].lower())
                if month is None:
                    return None
                year = int(parts[2])
                try:
                    return date(year, month, day)
                except ValueError:
                    return None
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
    return None


# Money token regex strategy:
#   1) match a "money token" — digits, spaces, dots and commas, optionally
#      preceded by a minus sign (with possible space: "- 1 200,50");
#   2) strip thousand separators (whitespace) and normalise the decimal mark.
# Examples handled:
#   "12 345,67", "12345.67", "12 345.67 рубл.", "-1 200,50", "12,345.67"
_WS = "    \t"  # regular, NBSP, narrow NBSP, thin space, tab
_WS_CLASS = "[" + _WS + "]"
MONEY_TOKEN_RE = re.compile(
    r"(?P<sign>-" + _WS_CLASS + r"*)?"
    r"(?P<num>\d(?:[\d.,]|" + _WS_CLASS + r")*\d|\d)"
)


def parse_money(s: str) -> Decimal | None:
    """
    Extract the first money amount from a string.

    Handles:
        "12345.67", "12345,67"           — plain numbers
        "12 345,67", "1 234 567.89"      — whitespace as thousands separator
        "12,345.67"                      — US-style (comma = thousands)
        "- 1 200,50 RUB", "25 000,00 руб." — with sign and currency suffix
        Non-breaking spaces U+00A0, U+202F, U+2009.
    """
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    m = MONEY_TOKEN_RE.search(s)
    if not m:
        return None
    sign = "-" if m.group("sign") else ""
    raw = m.group("num")
    cleaned = re.sub(_WS_CLASS, "", raw)
    if not cleaned or not any(ch.isdigit() for ch in cleaned):
        return None
    if "," in cleaned and "." in cleaned:
        # Both present -> the rightmost is the decimal mark
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        # Only comma. Heuristic: 3 digits to the right + (>=2 commas OR >=4
        # leading digits) => US thousands; otherwise decimal mark.
        last = cleaned.rfind(",")
        decimals = len(cleaned) - last - 1
        commas = cleaned.count(",")
        left = cleaned[:last].replace(",", "")
        if decimals == 3 and (commas >= 2 or len(left) >= 4):
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(",", ".")
    try:
        return Decimal(sign + cleaned)
    except InvalidOperation:
        return None


# Operation classification heuristics (Russian-language descriptions).
TYPE_KEYWORDS: list[tuple[str, OperationType]] = [
    (r"\bпен[яеи]\b|\bпеня\b|\bштраф\b|\bпени\b", "penalty"),
    (r"\bпросроч|\bпросрочен|\bовердью\b|\bпросрочка\b", "late"),
    (r"\bпроцент|\b%\s|\bначисленные проценты\b|\binterest\b", "interest"),
    (r"\bоснов(ной|ной долг|.* долг)|\bтело кредита\b|\bprincipal\b", "principal"),
    (r"\bплановый платёж|\bочередной платёж|\bпогашение по графику\b|\bregular\b", "regular"),
]


def classify_operation(description: str) -> OperationType:
    """Classify an operation by its description (heuristic)."""
    if not description:
        return "regular"
    text = description.lower()
    for pattern, op_type in TYPE_KEYWORDS:
        if re.search(pattern, text, re.IGNORECASE):
            return op_type
    return "regular"


# ---------------------------------------------------------------------------
# Bank detection
# ---------------------------------------------------------------------------
# Default signatures cover several Russian retail banks. Extend this dict
# locally for additional banks — the API stays the same.
BANK_SIGNATURES: dict[str, list[str]] = {
    "tbank": ["тбанк", "тинькофф", "tinkoff", "tbank"],
    "sber": ["сбербанк", "пао сбербанк", "sberbank", "сбер ", "сбербанк россии"],
    "vtb": ["втб", "пао втб", "банк втб", "vtb"],
}


def detect_bank(sample_text: str) -> str:
    """Detect the bank by scanning the first ~20 lines of the document."""
    text = sample_text.lower()
    for bank, signatures in BANK_SIGNATURES.items():
        for sig in signatures:
            if sig in text:
                return bank
    return "other"


# ---------------------------------------------------------------------------
# Generic table parser (shared across DOCX / XLSX / PDF after table extract)
# ---------------------------------------------------------------------------
DATE_COL_HINTS = ["дата", "date", "дата операции", "дата проводки"]
AMOUNT_COL_HINTS = ["сумма", "amount", "платёж", "платеж", "сумма операции",
                    "к оплате", "поступление", "списание"]
DESC_COL_HINTS = ["описание", "назначение", "комментарий", "описание операции",
                  "вид операции", "тип операции", "operation"]
BALANCE_COL_HINTS = ["остаток", "balance", "остаток после"]


def find_header_indices(header: list[str]) -> dict[str, int | None]:
    """Locate column indices (date / amount / description / balance) in the
    header. Return None for missing columns."""
    norm = [str(h or "").strip().lower() for h in header]
    result: dict[str, int | None] = {
        "date": None,
        "amount": None,
        "description": None,
        "balance": None,
    }
    for i, cell in enumerate(norm):
        if result["date"] is None and any(h in cell for h in DATE_COL_HINTS):
            result["date"] = i
        if result["amount"] is None and any(h in cell for h in AMOUNT_COL_HINTS):
            result["amount"] = i
        if result["description"] is None and any(h in cell for h in DESC_COL_HINTS):
            result["description"] = i
        if result["balance"] is None and any(h in cell for h in BALANCE_COL_HINTS):
            result["balance"] = i
    return result


def parse_table_rows(
    rows: list[list[str]],
    bank: str,
) -> ParseResult:
    """Parse a table (header + data rows). If no header is found, fall back
    to positional heuristics — locate a row containing a date-like value
    and treat the next cell as the amount column."""
    result = ParseResult(bank=bank)
    if not rows:
        result.warnings.append("Empty table")
        return result

    header_idx = -1
    col_map: dict[str, int | None] = {}
    for i, row in enumerate(rows[:10]):
        cm = find_header_indices(row)
        if cm["date"] is not None and cm["amount"] is not None:
            header_idx = i
            col_map = cm
            break

    if header_idx == -1:
        for i, row in enumerate(rows):
            for j, cell in enumerate(row):
                if parse_flexible_date(str(cell or "")) is not None:
                    col_map = {
                        "date": j,
                        "amount": j + 1 if j + 1 < len(row) else None,
                        "description": None,
                        "balance": None,
                    }
                    header_idx = i - 1
                    break
            if col_map.get("date") is not None:
                break

    if col_map.get("date") is None or col_map.get("amount") is None:
        result.warnings.append(
            "Could not identify 'date' and 'amount' columns; non-standard statement"
        )
        return result

    data_rows = rows[header_idx + 1:] if header_idx >= 0 else rows
    for ridx, row in enumerate(data_rows):
        if not row or all(not str(c or "").strip() for c in row):
            continue
        try:
            d_raw = str(row[col_map["date"]]) if col_map["date"] is not None and col_map["date"] < len(row) else ""
            d = parse_flexible_date(d_raw)
            if d is None:
                result.rows_skipped += 1
                continue
            a_idx = col_map["amount"]
            a_raw = str(row[a_idx]) if a_idx is not None and a_idx < len(row) else ""
            amount = parse_money(a_raw)
            if amount is None or amount == 0:
                result.rows_skipped += 1
                continue
            desc = ""
            if col_map["description"] is not None and col_map["description"] < len(row):
                desc = str(row[col_map["description"]] or "").strip()
            bal: Decimal | None = None
            if col_map["balance"] is not None and col_map["balance"] < len(row):
                bal = parse_money(str(row[col_map["balance"]] or ""))

            result.rows.append(StatementRow(
                op_date=d,
                amount=abs(amount),
                op_type=classify_operation(desc),
                balance_after=bal,
                raw_description=desc,
            ))
        except (IndexError, ValueError, InvalidOperation) as exc:
            result.warnings.append(f"row[{ridx}]: {exc}")
            result.rows_skipped += 1

    return result


# ---------------------------------------------------------------------------
# Parsers: DOCX
# ---------------------------------------------------------------------------
def parse_docx(file_path: Path, bank_hint: str | None = None) -> ParseResult:
    """Parse a DOCX statement (table-based)."""
    try:
        import docx  # python-docx
    except ImportError as exc:
        raise DependencyMissingError(
            "python-docx is not installed: pip install python-docx"
        ) from exc

    doc = docx.Document(str(file_path))

    sample = " ".join(p.text for p in doc.paragraphs[:30])
    bank = bank_hint or detect_bank(sample)

    all_rows: list[list[str]] = []
    for table in doc.tables:
        for row in table.rows:
            all_rows.append([cell.text for cell in row.cells])

    if not all_rows:
        return _parse_text_lines(
            [p.text for p in doc.paragraphs],
            bank,
        )

    return parse_table_rows(all_rows, bank)


# ---------------------------------------------------------------------------
# Parsers: XLSX
# ---------------------------------------------------------------------------
def parse_xlsx(file_path: Path, bank_hint: str | None = None) -> ParseResult:
    """Parse an XLSX statement via openpyxl."""
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise DependencyMissingError(
            "openpyxl is not installed: pip install openpyxl"
        ) from exc

    wb = load_workbook(str(file_path), read_only=True, data_only=True)
    ws = wb.active

    rows: list[list[str]] = []
    for row in ws.iter_rows(values_only=True):
        rows.append([str(c) if c is not None else "" for c in row])

    sample = " ".join(" ".join(r) for r in rows[:20])
    bank = bank_hint or detect_bank(sample)

    return parse_table_rows(rows, bank)


# ---------------------------------------------------------------------------
# Parsers: CSV
# ---------------------------------------------------------------------------
def _detect_csv_delimiter(text: str) -> str:
    """Detect the CSV delimiter. csv.Sniffer often misfires on multi-language
    rows with hyphens, so we additionally vote based on counts in the first
    ~10 rows."""
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;|\t")
        return dialect.delimiter
    except csv.Error:
        pass
    lines = [ln for ln in text.splitlines()[:10] if ln.strip()]
    if not lines:
        return ","
    candidates = [";", "\t", "|", ","]
    best_delim = ","
    best_score = 0
    for delim in candidates:
        counts = [ln.count(delim) for ln in lines]
        non_zero = [c for c in counts if c > 0]
        if len(non_zero) < max(1, len(counts) // 2):
            continue
        score = min(non_zero) if non_zero else 0
        if score > best_score:
            best_score = score
            best_delim = delim
    return best_delim


def parse_csv(file_path: Path, bank_hint: str | None = None) -> ParseResult:
    """Parse a CSV statement. Auto-detects delimiter (`;`, `,`, `|`, tab)."""
    text = _read_text_with_fallback(file_path)
    delimiter = _detect_csv_delimiter(text)

    rows: list[list[str]] = []
    reader = csv.reader(text.splitlines(), delimiter=delimiter)
    for row in reader:
        rows.append(row)

    bank_sample = " ".join(" ".join(r) for r in rows[:20])
    bank = bank_hint or detect_bank(bank_sample)

    return parse_table_rows(rows, bank)


def _read_text_with_fallback(file_path: Path) -> str:
    """Read a text file trying UTF-8, CP1251, KOI8-R; fall back to lossy UTF-8."""
    for encoding in ("utf-8", "utf-8-sig", "cp1251", "koi8-r"):
        try:
            return file_path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return file_path.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Parsers: PDF
# ---------------------------------------------------------------------------
def parse_pdf(file_path: Path, bank_hint: str | None = None) -> ParseResult:
    """Parse a PDF statement via pdfplumber: tables first, then text fallback."""
    try:
        import pdfplumber
    except ImportError as exc:
        raise DependencyMissingError(
            "pdfplumber is not installed: pip install pdfplumber"
        ) from exc

    all_rows: list[list[str]] = []
    sample_text_parts: list[str] = []
    text_lines: list[str] = []

    with pdfplumber.open(str(file_path)) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables() or []
            for tbl in tables:
                for row in tbl:
                    all_rows.append([str(c) if c is not None else "" for c in row])
            page_text = page.extract_text() or ""
            sample_text_parts.append(page_text)
            text_lines.extend(page_text.splitlines())

    sample = "\n".join(sample_text_parts)[:4000]
    bank = bank_hint or detect_bank(sample)

    if all_rows:
        return parse_table_rows(all_rows, bank)
    return _parse_text_lines(text_lines, bank)


# ---------------------------------------------------------------------------
# Fallback: line-by-line regex parsing (when no table is detected)
# ---------------------------------------------------------------------------
LINE_RE = re.compile(
    r"^(?P<date>\d{2}[./-]\d{2}[./-]\d{4}|\d{4}-\d{2}-\d{2})"
    r"\s+(?P<rest>.+)$"
)


def _parse_text_lines(lines: Iterable[str], bank: str) -> ParseResult:
    """Parse statement line-by-line via regex when no table is found.
    Extracts the first date and the first money amount per line."""
    result = ParseResult(bank=bank)
    for raw in lines:
        line = (raw or "").strip()
        if not line:
            continue
        m = LINE_RE.match(line)
        if not m:
            continue
        d = parse_flexible_date(m.group("date"))
        if d is None:
            continue
        amount = parse_money(m.group("rest"))
        if amount is None or amount == 0:
            continue
        op_type = classify_operation(m.group("rest"))
        result.rows.append(StatementRow(
            op_date=d,
            amount=abs(amount),
            op_type=op_type,
            raw_description=m.group("rest")[:200],
        ))
    return result


# ---------------------------------------------------------------------------
# Build calculate_credit_debt-compatible JSON
# ---------------------------------------------------------------------------
def build_case_json(
    parse_result: ParseResult,
    case_id: str,
    source_file: Path,
) -> dict[str, Any]:
    """Build a case.json compatible with `calculate_credit_debt.py`."""
    rows = sorted(parse_result.rows, key=lambda r: r.op_date)
    if rows:
        start_date = rows[0].op_date.isoformat()
        end_date = rows[-1].op_date.isoformat()
    else:
        start_date = "1970-01-01"
        end_date = "1970-01-01"

    payments = [
        {
            "date": r.op_date.isoformat(),
            "amount": float(r.amount),
            "type": r.op_type,
            **({"balance_after": float(r.balance_after)} if r.balance_after is not None else {}),
            **({"description": r.raw_description} if r.raw_description else {}),
        }
        for r in rows
    ]

    return {
        "case_id": case_id,
        # These fields are filled by counsel/operator; the parser does not
        # invent the credit-agreement parameters.
        "principal": 0.00,
        "rate_apr": 0.00,
        "currency": "RUB",
        "start_date": start_date,
        "end_date": end_date,
        "payments": payments,
        "_meta": {
            "source_file": str(source_file),
            "bank": parse_result.bank,
            "rows_extracted": len(rows),
            "rows_skipped": parse_result.rows_skipped,
            "warnings": parse_result.warnings,
            "note": (
                "Fields principal, rate_apr, start_date/end_date come from "
                "the credit agreement. The parser populates only `payments`."
            ),
        },
    }


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------
PARSERS = {
    ".docx": parse_docx,
    ".pdf": parse_pdf,
    ".xlsx": parse_xlsx,
    ".csv": parse_csv,
}


def parse_statement(
    input_path: Path,
    bank_hint: str | None = None,
) -> ParseResult:
    """Dispatch by file extension."""
    ext = input_path.suffix.lower()
    parser = PARSERS.get(ext)
    if parser is None:
        raise UnsupportedFormatError(
            f"Unsupported extension: {ext}. "
            f"Supported: {', '.join(PARSERS.keys())}"
        )
    return parser(input_path, bank_hint)


# ---------------------------------------------------------------------------
# Runner / CLI
# ---------------------------------------------------------------------------
def run(
    input_path: Path,
    output_path: Path,
    bank: str | None = None,
    case_id: str | None = None,
) -> int:
    """
    Programmatic entry-point.

    Exit codes:
        0 — success
        1 — invalid input (file missing, unsupported extension)
        2 — required library not installed
        3 — no rows extracted
    """
    if not input_path.exists():
        log.error("Input not found: %s", input_path)
        return 1

    bank_hint = bank if bank and bank != "other" else None
    if bank == "other":
        bank_hint = "other"

    try:
        result = parse_statement(input_path, bank_hint)
    except UnsupportedFormatError as exc:
        log.error("Unsupported format: %s", exc)
        return 1
    except DependencyMissingError as exc:
        log.error("Dependency missing: %s", exc)
        return 2
    except (NoDataExtractedError, ParseError) as exc:
        log.error("Parse error: %s", exc)
        return 3

    if not result.rows:
        log.error(
            "No operation rows extracted. bank=%s skipped=%d warnings=%s",
            result.bank, result.rows_skipped, result.warnings,
        )
        return 3

    case_json = build_case_json(
        result,
        case_id=case_id or input_path.stem,
        source_file=input_path,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(case_json, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info(
        "Done: bank=%s rows=%d skipped=%d -> %s",
        result.bank, len(result.rows), result.rows_skipped, output_path,
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Bank credit statement -> JSON for calculate_credit_debt.py "
            "(DOCX/PDF/XLSX/CSV)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--input", required=True, help="Path to the statement file")
    parser.add_argument("--output", required=True, help="Path to the output case.json")
    parser.add_argument(
        "--bank",
        default=None,
        choices=["tbank", "sber", "vtb", "other"],
        help="Bank tag (auto-detected if omitted)",
    )
    parser.add_argument("--case-id", default=None, help="Custom case_id for the output JSON")
    args = parser.parse_args()

    return run(
        input_path=Path(args.input).expanduser(),
        output_path=Path(args.output).expanduser(),
        bank=args.bank,
        case_id=args.case_id,
    )


if __name__ == "__main__":
    sys.exit(main())
