"""
test_calculate_credit_debt.py — tests for calculate_credit_debt.py.

Run:
    cd core/scripts
    python3 -m pytest tests/test_calculate_credit_debt.py -v
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "calculate_credit_debt.py"
spec = importlib.util.spec_from_file_location("calculate_credit_debt", SCRIPT_PATH)
ccd = importlib.util.module_from_spec(spec)
sys.modules["calculate_credit_debt"] = ccd
spec.loader.exec_module(ccd)


# ---------------------------------------------------------------------------
# Test 1 — full payment history
# ---------------------------------------------------------------------------
def test_typical_case_full_payments(tmp_path: Path):
    """1.5M loan, 14.5% APR, 12 regular payments of 25K each."""
    case = {
        "case_id": "TEST-CASE-1",
        "principal": 1500000.00,
        "rate_apr": 14.5,
        "currency": "RUB",
        "start_date": "2024-03-15",
        "end_date": "2026-05-31",
        "payments": [
            {"date": f"2024-{m:02d}-15", "amount": 25000.00, "type": "regular"}
            for m in range(4, 13)
        ] + [
            {"date": f"2025-{m:02d}-15", "amount": 25000.00, "type": "regular"}
            for m in range(1, 4)
        ],
        "creditor_calculation": {
            "principal_due": 1200000.00,
            "interest_due": 145000.00,
            "neustoyka_due": 580000.00,
            "total_due": 1925000.00,
        },
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")

    rc = ccd.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    assert out_path.exists()

    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["case_id"] == "TEST-CASE-1"
    assert "calculated" in result
    assert "comparison" in result
    assert "disproportionality" in result
    assert "attribution" in result
    assert Decimal(result["payments"]["total_paid"]) == Decimal("300000.00")
    pr_remain = Decimal(result["calculated"]["principal_remaining"])
    assert pr_remain > Decimal("1000000")
    assert pr_remain < Decimal("1500000")
    assert "cbr.ru" in result["attribution"]["source_url"]


# ---------------------------------------------------------------------------
# Test 2 — partial delinquency
# ---------------------------------------------------------------------------
def test_partial_delinquency(tmp_path: Path):
    """Out of 12 regular payments only 6 made; the rest are delinquent."""
    case = {
        "case_id": "TEST-CASE-2",
        "principal": 1500000.00,
        "rate_apr": 14.5,
        "currency": "RUB",
        "start_date": "2024-03-15",
        "end_date": "2025-12-31",
        "payments": [
            {"date": f"2024-{m:02d}-15", "amount": 25000.00, "type": "regular"}
            for m in range(4, 10)
        ],
        "creditor_calculation": {
            "principal_due": 1350000.00,
            "interest_due": 200000.00,
            "neustoyka_due": 100000.00,
            "total_due": 1650000.00,
        },
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")

    rc = ccd.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))

    neustoyka = Decimal(result["calculated"]["neustoyka_395"])
    assert neustoyka > Decimal("0")
    assert Decimal(result["payments"]["total_paid"]) == Decimal("150000.00")
    assert "delinquency_start" in result["calculated"]
    assert "delinquency_days" in result["calculated"]


# ---------------------------------------------------------------------------
# Test 3 — Art. 319 allocation order
# ---------------------------------------------------------------------------
def test_priority_319():
    """Verify allocation order: costs -> interest -> principal -> penalty."""
    result = ccd.apply_payment_priority_319(
        costs=Decimal("0"),
        interest=Decimal("30000"),
        principal=Decimal("100000"),
        neustoyka=Decimal("20000"),
        payment=Decimal("50000"),
    )
    assert result["paid_costs"] == Decimal("0")
    assert result["paid_interest"] == Decimal("30000")
    assert result["paid_principal"] == Decimal("20000")
    assert result["paid_neustoyka"] == Decimal("0")
    assert result["remaining_payment"] == Decimal("0")
    assert result["new_principal"] == Decimal("80000")
    assert result["new_interest"] == Decimal("0")
    assert result["new_neustoyka"] == Decimal("20000")

    result2 = ccd.apply_payment_priority_319(
        costs=Decimal("0"),
        interest=Decimal("30000"),
        principal=Decimal("100000"),
        neustoyka=Decimal("20000"),
        payment=Decimal("20000"),
    )
    assert result2["paid_interest"] == Decimal("20000")
    assert result2["paid_principal"] == Decimal("0")
    assert result2["paid_neustoyka"] == Decimal("0")
    assert result2["new_interest"] == Decimal("10000")

    result3 = ccd.apply_payment_priority_319(
        costs=Decimal("0"),
        interest=Decimal("30000"),
        principal=Decimal("100000"),
        neustoyka=Decimal("20000"),
        payment=Decimal("200000"),
    )
    assert result3["paid_interest"] == Decimal("30000")
    assert result3["paid_principal"] == Decimal("100000")
    assert result3["paid_neustoyka"] == Decimal("20000")
    assert result3["remaining_payment"] == Decimal("50000")


# ---------------------------------------------------------------------------
# Test 4 — Art. 333 disproportionality
# ---------------------------------------------------------------------------
def test_disproportionality_333():
    res1 = ccd.assess_disproportionality_333(
        neustoyka=Decimal("580000"),
        principal=Decimal("1200000"),
    )
    assert res1["disproportionate"] is False
    assert Decimal(res1["ratio_percent"]) < Decimal("100")

    res2 = ccd.assess_disproportionality_333(
        neustoyka=Decimal("1500000"),
        principal=Decimal("1000000"),
    )
    assert res2["disproportionate"] is True
    assert Decimal(res2["ratio_percent"]) > Decimal("100")

    res3 = ccd.assess_disproportionality_333(
        neustoyka=Decimal("1000000"),
        principal=Decimal("1000000"),
    )
    assert res3["disproportionate"] is False

    res4 = ccd.assess_disproportionality_333(
        neustoyka=Decimal("100000"),
        principal=Decimal("0"),
    )
    assert "ratio_percent" in res4


# ---------------------------------------------------------------------------
# Test 5 — Key Rate lookup
# ---------------------------------------------------------------------------
def test_keyrate_lookup_embedded():
    rate = ccd.get_keyrate_for_date(date(2026, 5, 1))
    assert rate == Decimal("14.50")
    rate2 = ccd.get_keyrate_for_date(date(2024, 8, 1))
    assert rate2 == Decimal("18.00")
    rate3 = ccd.get_keyrate_for_date(date(2025, 1, 15))
    assert rate3 == Decimal("21.00")


def test_keyrate_history_missing(tmp_path: Path):
    fake_yaml = tmp_path / "missing.yml"
    with pytest.raises(ccd.KeyRateUnavailableError):
        ccd.load_keyrate_history(fake_yaml)


def test_keyrate_invalid_yaml(tmp_path: Path):
    bad_yaml = tmp_path / "bad.yml"
    bad_yaml.write_text("key_rate_history: !!invalid\n", encoding="utf-8")
    with pytest.raises(ccd.KeyRateUnavailableError):
        ccd.load_keyrate_history(bad_yaml)


# ---------------------------------------------------------------------------
# Test 6 — Art. 395 calculation on synthetic data
# ---------------------------------------------------------------------------
def test_calculate_neustoyka_395_simple():
    """Single-rate window: 100K from 2026-04-27 to 2026-05-08 (11 days, rate 14.5)."""
    result = ccd.calculate_neustoyka_395(
        amount_due=Decimal("100000"),
        start=date(2026, 4, 27),
        end=date(2026, 5, 8),
    )
    assert "total_neustoyka" in result
    assert "periods" in result
    assert "days" in result

    expected = Decimal("100000") * (Decimal("14.5") / Decimal("100") / Decimal("365")) * Decimal("11")
    actual = Decimal(result["total_neustoyka"])
    assert abs(actual - expected) < Decimal("1.00")
    assert result["days"] == 11


def test_calculate_neustoyka_395_crosses_rate_change():
    """A period that crosses a rate change must produce >= 2 sub-periods."""
    result = ccd.calculate_neustoyka_395(
        amount_due=Decimal("100000"),
        start=date(2026, 3, 20),
        end=date(2026, 5, 1),
    )
    assert len(result["periods"]) >= 2
    for p in result["periods"]:
        assert "rate" in p
        assert "days" in p
        assert "amount" in p


# ---------------------------------------------------------------------------
# Validation paths
# ---------------------------------------------------------------------------
def test_invalid_input_missing_field(tmp_path: Path):
    case = {"case_id": "BAD"}
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ccd.run(input_path=case_path, output_path=out_path)
    assert rc == 1


def test_invalid_input_dates(tmp_path: Path):
    case = {
        "case_id": "BAD",
        "principal": 1000000.00,
        "rate_apr": 10,
        "start_date": "2025-01-01",
        "end_date": "2024-01-01",
        "payments": [],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ccd.run(input_path=case_path, output_path=out_path)
    assert rc == 3


def test_input_file_missing(tmp_path: Path):
    rc = ccd.run(
        input_path=tmp_path / "nope.json",
        output_path=tmp_path / "out.json",
    )
    assert rc == 1


# ---------------------------------------------------------------------------
# CLI flag --cbr-rates-yml uses a custom YAML
# ---------------------------------------------------------------------------
def test_custom_cbr_rates_yml(tmp_path: Path):
    """Run with a minimal custom YAML (single record) and check it is honoured."""
    custom = tmp_path / "custom.yml"
    custom.write_text(
        "source: 'Test'\n"
        "source_url: 'https://test'\n"
        "last_synced: '2026-01-01'\n"
        "key_rate_history:\n"
        "  - effective_from: '2024-01-01'\n"
        "    rate: 10.0\n",
        encoding="utf-8",
    )
    case = {
        "case_id": "CUSTOM-RATES",
        "principal": 100000.00,
        "rate_apr": 12.0,
        "currency": "RUB",
        "start_date": "2024-06-01",
        "end_date": "2024-12-31",
        "payments": [{"date": "2024-07-01", "amount": 5000.00, "type": "regular"}],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ccd.run(input_path=case_path, output_path=out_path, cbr_rates_yml=custom)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["attribution"]["source"] == "Test"


# ---------------------------------------------------------------------------
# Markdown summary smoke test
# ---------------------------------------------------------------------------
def test_markdown_summary_present(tmp_path: Path):
    case = {
        "case_id": "MD-CHECK",
        "principal": 500000.00,
        "rate_apr": 12.0,
        "currency": "RUB",
        "start_date": "2025-01-01",
        "end_date": "2025-06-30",
        "payments": [
            {"date": "2025-02-01", "amount": 10000.00, "type": "regular"},
        ],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ccd.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    md = result["markdown_summary"]
    assert "Контр-расчёт" in md
    assert "ИТОГО" in md
