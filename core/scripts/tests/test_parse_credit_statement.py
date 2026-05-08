"""
test_parse_credit_statement.py — tests for parse_credit_statement.py.

Run:
    cd core/scripts
    python3 -m pytest tests/test_parse_credit_statement.py -v

Covers all 4 formats (DOCX, PDF, XLSX, CSV) plus edge cases:
    - mixed encodings (CP1251)
    - several date formats (DD.MM.YYYY, ISO, Russian month names)
    - amounts with whitespace as thousands separator
    - empty rows in tables
"""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "parse_credit_statement.py"
spec = importlib.util.spec_from_file_location("parse_credit_statement", SCRIPT_PATH)
pcs = importlib.util.module_from_spec(spec)
sys.modules["parse_credit_statement"] = pcs
spec.loader.exec_module(pcs)


# ---------------------------------------------------------------------------
# Unit: parse_money
# ---------------------------------------------------------------------------
def test_parse_money_simple():
    assert pcs.parse_money("12345.67") == Decimal("12345.67")
    assert pcs.parse_money("12345,67") == Decimal("12345.67")


def test_parse_money_thousands_with_spaces():
    assert pcs.parse_money("12 345,67") == Decimal("12345.67")
    assert pcs.parse_money("1 234 567.89") == Decimal("1234567.89")


def test_parse_money_with_currency_suffix():
    assert pcs.parse_money("25 000,00 руб.") == Decimal("25000.00")
    assert pcs.parse_money("- 1 200,50 RUB") == Decimal("-1200.50")


def test_parse_money_invalid():
    assert pcs.parse_money("") is None
    assert pcs.parse_money("---") is None
    assert pcs.parse_money("no digits here") is None


def test_parse_money_us_format_with_comma_thousands():
    """12,345.67 — dot decimal, comma thousands (US)."""
    assert pcs.parse_money("12,345.67") == Decimal("12345.67")


# ---------------------------------------------------------------------------
# Unit: parse_flexible_date
# ---------------------------------------------------------------------------
def test_parse_flexible_date_iso():
    assert pcs.parse_flexible_date("2024-03-15") == date(2024, 3, 15)


def test_parse_flexible_date_dot():
    assert pcs.parse_flexible_date("15.03.2024") == date(2024, 3, 15)


def test_parse_flexible_date_slash():
    assert pcs.parse_flexible_date("15/03/2024") == date(2024, 3, 15)


def test_parse_flexible_date_russian_month():
    assert pcs.parse_flexible_date("15 марта 2024") == date(2024, 3, 15)
    assert pcs.parse_flexible_date("1 фев 2025") == date(2025, 2, 1)


def test_parse_flexible_date_invalid():
    assert pcs.parse_flexible_date("not-a-date") is None
    assert pcs.parse_flexible_date("") is None
    assert pcs.parse_flexible_date("32.13.2024") is None


# ---------------------------------------------------------------------------
# Unit: classify_operation
# ---------------------------------------------------------------------------
def test_classify_penalty():
    assert pcs.classify_operation("Пени за просрочку") == "penalty"
    assert pcs.classify_operation("Штраф") == "penalty"


def test_classify_late():
    assert pcs.classify_operation("Просроченная задолженность") == "late"


def test_classify_interest():
    assert pcs.classify_operation("Начисленные проценты") == "interest"


def test_classify_principal():
    assert pcs.classify_operation("Тело кредита") == "principal"


def test_classify_regular_default():
    assert pcs.classify_operation("") == "regular"
    assert pcs.classify_operation("Перевод от Иванова") == "regular"


# ---------------------------------------------------------------------------
# Unit: detect_bank
# ---------------------------------------------------------------------------
def test_detect_bank_tbank():
    assert pcs.detect_bank("Statement from Tinkoff Bank") == "tbank"


def test_detect_bank_sber():
    assert pcs.detect_bank("ПАО Сбербанк России") == "sber"


def test_detect_bank_vtb():
    assert pcs.detect_bank("Банк ВТБ (ПАО)") == "vtb"


def test_detect_bank_unknown():
    assert pcs.detect_bank("Some unknown bank name") == "other"


# ---------------------------------------------------------------------------
# Integration: CSV parser
# ---------------------------------------------------------------------------
def _write_csv(path: Path, rows: list[list[str]], delimiter: str = ",", encoding: str = "utf-8") -> None:
    with path.open("w", encoding=encoding, newline="") as f:
        writer = csv.writer(f, delimiter=delimiter)
        for row in rows:
            writer.writerow(row)


def test_csv_typical_sber(tmp_path: Path):
    csv_file = tmp_path / "sber_statement.csv"
    rows = [
        ["ПАО Сбербанк - Выписка по кредиту"],
        ["Дата операции", "Сумма", "Описание операции", "Остаток"],
        ["15.03.2024", "25 000,00", "Плановый платеж по графику", "1 475 000,00"],
        ["15.04.2024", "25 000,00", "Плановый платеж по графику", "1 450 000,00"],
        ["15.05.2024", "25 000,00", "Плановый платеж по графику", "1 425 000,00"],
        ["20.06.2024", "5 000,00", "Пени за просрочку", "1 425 000,00"],
    ]
    _write_csv(csv_file, rows, delimiter=";")

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=csv_file, output_path=out, bank=None, case_id="TEST-CSV-1")
    assert rc == 0

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["case_id"] == "TEST-CSV-1"
    assert data["_meta"]["bank"] == "sber"
    assert data["_meta"]["rows_extracted"] == 4
    assert data["start_date"] == "2024-03-15"
    assert data["end_date"] == "2024-06-20"
    types = [p["type"] for p in data["payments"]]
    assert "penalty" in types
    assert data["payments"][-1]["amount"] == 5000.0


def test_csv_iso_dates(tmp_path: Path):
    """ISO dates and comma delimiter."""
    csv_file = tmp_path / "tbank.csv"
    rows = [
        ["AO TBank - Credit statement"],
        ["Дата", "Сумма платежа", "Тип операции"],
        ["2024-03-15", "12345.67", "Регулярный платёж"],
        ["2024-04-15", "12345.67", "Регулярный платёж"],
    ]
    _write_csv(csv_file, rows, delimiter=",")

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=csv_file, output_path=out)
    assert rc == 0

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["_meta"]["bank"] == "tbank"
    assert data["_meta"]["rows_extracted"] == 2


def test_csv_cp1251(tmp_path: Path):
    """Edge case: CSV in CP1251 encoding."""
    csv_file = tmp_path / "sber_cp1251.csv"
    rows = [
        ["ПАО Сбербанк"],
        ["Дата", "Сумма", "Описание"],
        ["15.03.2024", "25000,00", "Плановый платеж"],
    ]
    _write_csv(csv_file, rows, delimiter=";", encoding="cp1251")

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=csv_file, output_path=out)
    assert rc == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["_meta"]["rows_extracted"] >= 1


def test_csv_with_empty_rows(tmp_path: Path):
    """Edge case: empty rows interleaved with data."""
    csv_file = tmp_path / "with_empty.csv"
    rows = [
        ["ВТБ Выписка"],
        ["Дата операции", "Сумма", "Описание"],
        ["15.03.2024", "25 000,00", "Плановый платёж"],
        ["", "", ""],
        ["15.04.2024", "25 000,00", "Плановый платёж"],
        ["", "", ""],
        ["ИТОГО:", "50 000,00", ""],
    ]
    _write_csv(csv_file, rows, delimiter=";")

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=csv_file, output_path=out)
    assert rc == 0

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["_meta"]["bank"] == "vtb"
    assert data["_meta"]["rows_extracted"] == 2
    assert data["_meta"]["rows_skipped"] >= 1


# ---------------------------------------------------------------------------
# Integration: DOCX parser
# ---------------------------------------------------------------------------
def test_docx_with_table(tmp_path: Path):
    pytest.importorskip("docx")
    import docx

    doc = docx.Document()
    doc.add_paragraph("Банк ВТБ (ПАО) — credit statement No. 12345")

    table = doc.add_table(rows=4, cols=3)
    table.rows[0].cells[0].text = "Дата операции"
    table.rows[0].cells[1].text = "Сумма"
    table.rows[0].cells[2].text = "Описание"
    table.rows[1].cells[0].text = "15.03.2024"
    table.rows[1].cells[1].text = "25 000,00"
    table.rows[1].cells[2].text = "Плановый платёж по графику"
    table.rows[2].cells[0].text = "15.04.2024"
    table.rows[2].cells[1].text = "25 000,00"
    table.rows[2].cells[2].text = "Плановый платёж по графику"
    table.rows[3].cells[0].text = "20.05.2024"
    table.rows[3].cells[1].text = "1 200,50"
    table.rows[3].cells[2].text = "Пени за просрочку"

    docx_file = tmp_path / "vtb.docx"
    doc.save(str(docx_file))

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=docx_file, output_path=out, case_id="TEST-DOCX")
    assert rc == 0

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["case_id"] == "TEST-DOCX"
    assert data["_meta"]["bank"] == "vtb"
    assert data["_meta"]["rows_extracted"] == 3
    assert data["payments"][-1]["type"] == "penalty"
    assert data["payments"][-1]["amount"] == 1200.5


# ---------------------------------------------------------------------------
# Integration: XLSX parser
# ---------------------------------------------------------------------------
def test_xlsx_with_table(tmp_path: Path):
    pytest.importorskip("openpyxl")
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["AO TBank - credit statement"])
    ws.append(["Дата операции", "Сумма платежа", "Описание", "Остаток"])
    ws.append(["15.03.2024", "25000.00", "Регулярный платёж", "1475000.00"])
    ws.append(["15.04.2024", "25000.00", "Регулярный платёж", "1450000.00"])

    xlsx_file = tmp_path / "tbank.xlsx"
    wb.save(str(xlsx_file))

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=xlsx_file, output_path=out)
    assert rc == 0

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["_meta"]["bank"] == "tbank"
    assert data["_meta"]["rows_extracted"] == 2
    assert data["payments"][0].get("balance_after") == 1475000.00


# ---------------------------------------------------------------------------
# Integration: PDF parser (synthetic via reportlab if available)
# ---------------------------------------------------------------------------
def test_pdf_text_fallback(tmp_path: Path):
    pytest.importorskip("reportlab")
    pytest.importorskip("pdfplumber")
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4

    pdf_file = tmp_path / "statement.pdf"
    c = canvas.Canvas(str(pdf_file), pagesize=A4)
    c.setFont("Helvetica", 11)
    c.drawString(50, 800, "PAO Sberbank - Statement")
    c.drawString(50, 780, "Date         Amount     Description")
    c.drawString(50, 760, "15.03.2024  25000.00   Regular payment")
    c.drawString(50, 740, "15.04.2024  25000.00   Regular payment")
    c.drawString(50, 720, "20.05.2024  1200.50    Penalty late fee")
    c.save()

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=pdf_file, output_path=out)
    assert rc == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["_meta"]["rows_extracted"] >= 2


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------
def test_unsupported_format(tmp_path: Path):
    bad = tmp_path / "statement.doc"
    bad.write_text("dummy")
    out = tmp_path / "case.json"
    rc = pcs.run(input_path=bad, output_path=out)
    assert rc == 1


def test_missing_input(tmp_path: Path):
    rc = pcs.run(
        input_path=tmp_path / "nonexistent.csv",
        output_path=tmp_path / "case.json",
    )
    assert rc == 1


def test_empty_csv_no_data(tmp_path: Path):
    f = tmp_path / "empty.csv"
    f.write_text("header\n\n", encoding="utf-8")
    out = tmp_path / "case.json"
    rc = pcs.run(input_path=f, output_path=out)
    assert rc == 3


# ---------------------------------------------------------------------------
# Round-trip: parser output is consumable by calculate_credit_debt.py
# ---------------------------------------------------------------------------
def test_round_trip_with_calculator(tmp_path: Path):
    """Parser output -> fill in CK params -> calculate_credit_debt."""
    csv_file = tmp_path / "stmt.csv"
    rows = [
        ["Bank ВТБ (ПАО)"],
        ["Дата", "Сумма", "Описание"],
        ["15.04.2024", "25000,00", "Плановый платёж"],
        ["15.05.2024", "25000,00", "Плановый платёж"],
        ["15.06.2024", "25000,00", "Плановый платёж"],
    ]
    _write_csv(csv_file, rows, delimiter=";")

    out = tmp_path / "case.json"
    rc = pcs.run(input_path=csv_file, output_path=out, case_id="ROUND-TRIP-1")
    assert rc == 0

    case = json.loads(out.read_text(encoding="utf-8"))
    case["principal"] = 1500000.00
    case["rate_apr"] = 14.5
    case["start_date"] = "2024-03-15"
    case["end_date"] = "2026-06-04"
    case_path = tmp_path / "case_filled.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")

    SCRIPT_DIR = Path(__file__).resolve().parent.parent
    spec_ccd = importlib.util.spec_from_file_location(
        "calculate_credit_debt",
        SCRIPT_DIR / "calculate_credit_debt.py",
    )
    ccd = importlib.util.module_from_spec(spec_ccd)
    sys.modules["calculate_credit_debt"] = ccd
    spec_ccd.loader.exec_module(ccd)

    result_path = tmp_path / "result.json"
    rc2 = ccd.run(input_path=case_path, output_path=result_path)
    assert rc2 == 0

    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["payments"]["count"] == 3
    assert Decimal(result["payments"]["total_paid"]) == Decimal("75000.00")
