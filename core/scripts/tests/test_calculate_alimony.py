"""
test_calculate_alimony.py — tests for calculate_alimony.py.

Run:
    cd core/scripts
    python3 -m pytest tests/test_calculate_alimony.py -v
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "calculate_alimony.py"
spec = importlib.util.spec_from_file_location("calculate_alimony", SCRIPT_PATH)
ca = importlib.util.module_from_spec(spec)
sys.modules["calculate_alimony"] = ca
spec.loader.exec_module(ca)


# ---------------------------------------------------------------------------
# 1. Share — 1 child, 25%
# ---------------------------------------------------------------------------
def test_share_one_child_25_percent(tmp_path: Path):
    case = {
        "case_id": "ALIM-1CHILD-SHARE",
        "alimony_type": "share",
        "children_count": 1,
        "income_history": [
            {
                "date_from": "2024-01-01",
                "date_to": "2024-12-31",
                "monthly_income": 50000.00,
                "type": "salary",
            }
        ],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")

    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 0

    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["case_id"] == "ALIM-1CHILD-SHARE"
    assert result["calculated"]["type"] == "share"
    assert result["calculated"]["share_percent"] == "25"
    # 50000 * 0.25 = 12500/mo * 12 mo = 150000
    assert Decimal(result["calculated"]["total"]) == Decimal("150000.00")


# ---------------------------------------------------------------------------
# 2. Share — 2 children, 33.33%
# ---------------------------------------------------------------------------
def test_share_two_children(tmp_path: Path):
    case = {
        "case_id": "ALIM-2CHILDREN",
        "alimony_type": "share",
        "children_count": 2,
        "income_history": [
            {
                "date_from": "2025-01-01",
                "date_to": "2025-06-30",
                "monthly_income": 100000.00,
                "type": "salary",
            }
        ],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["calculated"]["share_percent"] == "33.33"
    # 100000 * 0.3333 = 33330/mo * 6 mo = 199980
    assert Decimal(result["calculated"]["total"]) == Decimal("199980.00")


# ---------------------------------------------------------------------------
# 3. Share — 3+ children, 50%
# ---------------------------------------------------------------------------
def test_share_three_children(tmp_path: Path):
    case = {
        "case_id": "ALIM-3CHILDREN",
        "alimony_type": "share",
        "children_count": 3,
        "income_history": [
            {
                "date_from": "2025-01-01",
                "date_to": "2025-01-31",
                "monthly_income": 60000.00,
                "type": "salary",
            }
        ],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["calculated"]["share_percent"] == "50"
    assert Decimal(result["calculated"]["total"]) == Decimal("30000.00")


# ---------------------------------------------------------------------------
# 4. Fixed sum — Kursk Oblast, indexation
# ---------------------------------------------------------------------------
def test_fixed_with_indexation(tmp_path: Path):
    """Fixed sum 1x children Living Wage in Kursk Oblast, decision 2024-03-15,
    current 2026-05-08."""
    case = {
        "case_id": "ALIM-TDS-KURSK",
        "alimony_type": "fixed",
        "children_count": 1,
        "fixed_amount_kratnoye_pmrk": 1.0,
        "subject_rf": "Курская область",
        "decision_date": "2024-03-15",
        "current_date": "2026-05-08",
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))

    calc = result["calculated"]
    assert calc["type"] == "fixed"
    # 3 periods: 2024-03-15 -> 2025-01-01 -> 2026-01-01 -> 2026-05-08
    assert len(calc["periods"]) == 3
    pms = [p["pm_subject_amount"] for p in calc["periods"]]
    assert "14310.00" in pms
    assert "15660.00" in pms
    assert "16780.00" in pms
    total = Decimal(calc["total"])
    # Sane bounds
    assert total > Decimal("350000")
    assert total < Decimal("500000")


# ---------------------------------------------------------------------------
# 5. Share with override (court ordered 20% instead of 25%)
# ---------------------------------------------------------------------------
def test_share_with_override(tmp_path: Path):
    case = {
        "case_id": "ALIM-OVERRIDE",
        "alimony_type": "share",
        "children_count": 1,
        "share_percent": 20,
        "income_history": [
            {
                "date_from": "2025-01-01",
                "date_to": "2025-12-31",
                "monthly_income": 50000.00,
                "type": "salary",
            }
        ],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["calculated"]["share_percent"] == "20"
    # 50000 * 0.20 = 10000/mo * 12 = 120000
    assert Decimal(result["calculated"]["total"]) == Decimal("120000.00")


# ---------------------------------------------------------------------------
# 6. Edge: fixed sum with a very short period
# ---------------------------------------------------------------------------
def test_fixed_short_period(tmp_path: Path):
    case = {
        "case_id": "ALIM-TDS-SHORT",
        "alimony_type": "fixed",
        "children_count": 1,
        "fixed_amount_kratnoye_pmrk": 0.5,
        "subject_rf": "Курская область",
        "decision_date": "2026-04-01",
        "current_date": "2026-05-08",
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    calc = result["calculated"]
    assert len(calc["periods"]) == 1
    total = Decimal(calc["total"])
    assert total > Decimal("8000")
    assert total < Decimal("20000")


# ---------------------------------------------------------------------------
# 7. Fixed sum: unknown subject -> _default fallback
# ---------------------------------------------------------------------------
def test_fixed_unknown_subject_fallback(tmp_path: Path):
    case = {
        "case_id": "ALIM-TDS-UNKNOWN",
        "alimony_type": "fixed",
        "children_count": 1,
        "fixed_amount_kratnoye_pmrk": 1.0,
        "subject_rf": "Unknown region",
        "decision_date": "2025-01-01",
        "current_date": "2025-12-31",
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["calculated"]["subject_rf"] == "_default"


# ---------------------------------------------------------------------------
# 8-10. Validation paths
# ---------------------------------------------------------------------------
def test_invalid_missing_field(tmp_path: Path):
    case = {"case_id": "BAD", "alimony_type": "share"}
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 1


def test_invalid_children_count(tmp_path: Path):
    case = {
        "case_id": "BAD",
        "alimony_type": "share",
        "children_count": 0,
        "income_history": [],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 3


def test_invalid_dates(tmp_path: Path):
    case = {
        "case_id": "BAD",
        "alimony_type": "fixed",
        "children_count": 1,
        "fixed_amount_kratnoye_pmrk": 1.0,
        "subject_rf": "Курская область",
        "decision_date": "2026-05-01",
        "current_date": "2024-03-15",  # earlier than decision
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path)
    assert rc == 3


# ---------------------------------------------------------------------------
# 11. Markdown summary smoke
# ---------------------------------------------------------------------------
def test_markdown_summary_present(tmp_path: Path):
    case = {
        "case_id": "MD-CHECK",
        "alimony_type": "share",
        "children_count": 1,
        "income_history": [
            {
                "date_from": "2025-01-01",
                "date_to": "2025-01-31",
                "monthly_income": 60000.00,
            }
        ],
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    ca.run(input_path=case_path, output_path=out_path)
    result = json.loads(out_path.read_text(encoding="utf-8"))
    md = result["markdown_summary"]
    assert "Расчёт алиментов" in md
    assert "ст. 81 СК РФ" in md
    assert "ИТОГО" in md


# ---------------------------------------------------------------------------
# 12. Attribution
# ---------------------------------------------------------------------------
def test_attribution_present(tmp_path: Path):
    case = {
        "case_id": "ATTR",
        "alimony_type": "fixed",
        "children_count": 1,
        "fixed_amount_kratnoye_pmrk": 1.0,
        "subject_rf": "Курская область",
        "decision_date": "2025-01-01",
        "current_date": "2025-12-31",
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    ca.run(input_path=case_path, output_path=out_path)
    result = json.loads(out_path.read_text(encoding="utf-8"))
    attr = result["attribution"]
    assert "Rosstat" in attr["source"]
    assert "rosstat.gov.ru" in attr["source_url"]
    assert any("Art. 117" in s for s in attr["legal_basis"])


# ---------------------------------------------------------------------------
# 13. CLI flag --ipc-history-yml uses a custom YAML
# ---------------------------------------------------------------------------
def test_custom_ipc_yml(tmp_path: Path):
    custom = tmp_path / "custom.yml"
    custom.write_text(
        "source: 'TestRosstat'\n"
        "source_url: 'https://test'\n"
        "last_synced: '2026-01-01'\n"
        "ipc_history: []\n"
        "pm_children_history:\n"
        "  '_default':\n"
        "    - {effective_from: '2024-01-01', amount: 10000}\n"
        "    - {effective_from: '2025-01-01', amount: 11000}\n",
        encoding="utf-8",
    )
    case = {
        "case_id": "CUSTOM-IPC",
        "alimony_type": "fixed",
        "children_count": 1,
        "fixed_amount_kratnoye_pmrk": 1.0,
        "subject_rf": "_default",
        "decision_date": "2024-06-01",
        "current_date": "2025-06-01",
    }
    case_path = tmp_path / "case.json"
    out_path = tmp_path / "result.json"
    case_path.write_text(json.dumps(case), encoding="utf-8")
    rc = ca.run(input_path=case_path, output_path=out_path, ipc_history_yml=custom)
    assert rc == 0
    result = json.loads(out_path.read_text(encoding="utf-8"))
    assert result["attribution"]["source"] == "TestRosstat"
