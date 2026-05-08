#!/usr/bin/env python3
"""
calculate_alimony.py — Deterministic alimony calculator under the Russian
Family Code (FC RF).

Purpose
-------
Independent recomputation of child alimony for procedural use:
  - claims to recover alimony,
  - objections / counter-claims to reduce alimony,
  - debt computation under FC Art. 113.

Legal basis
-----------
- FC RF Art. 81  — share-of-earnings (1/4, 1/3, 1/2 for 1, 2, 3+ children)
- FC RF Art. 83  — alimony in a fixed monetary sum (FMS)
- FC RF Art. 117 — FMS indexation proportional to subject-of-RF
                    children Living Wage growth
- FC RF Art. 113 — alimony debt calculation
- VS RF Plenum Resolution No. 56 (2017-12-26), para. 27 — FMS / indexation

Data source architecture (3 layers)
-----------------------------------
1. Embedded YAML (PRIMARY) — guarantees determinism / reproducibility
   in court. Default path: `<this_dir>/data/rosstat-ipc-history.yml`.
2. Live Rosstat / Mintrud API — for periodic resync (out of scope here).
3. Federal `_default` fallback — used when subject_rf is unknown.

IMPORTANT: NO LLM-BASED ARITHMETIC. Pure Python + Decimal with explicit
formulas — must be reproducible to the kopeck across runs.

Usage
-----
    python3 calculate_alimony.py \\
        --input case.json \\
        --output result.json \\
        [--ipc-history-yml /path/to/rosstat-ipc-history.yml]

Exit codes
----------
    0 — success
    1 — invalid input (format, types, ranges)
    2 — external data source unavailable (YAML missing/corrupt)
    3 — data error (negative values, contradictory dates)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, getcontext
from pathlib import Path
from typing import Any

import yaml

# ---------------------------------------------------------------------------
# Constants & configuration
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_IPC_YML = SCRIPT_DIR / "data" / "rosstat-ipc-history.yml"

ROSSTAT_SOURCE_URL = "https://rosstat.gov.ru/statistics/price"

# FC RF Art. 81 — shares of earnings
SHARE_BY_CHILDREN_COUNT: dict[int, Decimal] = {
    1: Decimal("25"),     # 1/4
    2: Decimal("33.33"),  # 1/3 (rounded to 2 decimals)
    3: Decimal("50"),     # 1/2
}

getcontext().prec = 28
TWOPLACES = Decimal("0.01")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger("calculate-alimony")


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------
class AlimonyError(Exception):
    """Base calculator exception."""


class InvalidInputError(AlimonyError):
    """Invalid input JSON."""


class DataSourceUnavailableError(AlimonyError):
    """Could not load YAML with Living Wage / CPI data."""


class DataError(AlimonyError):
    """Inconsistent case data."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def D(x: Any) -> Decimal:
    """Safe Decimal conversion via string."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, int):
        return Decimal(x)
    return Decimal(str(x))


def money(x: Decimal) -> Decimal:
    """Round to 2 decimals (kopecks/cents), banker's HALF_UP."""
    return x.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def parse_date(s: str) -> date:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError) as exc:
        raise InvalidInputError(f"Invalid date: {s!r}") from exc


def date_to_month(d: date) -> str:
    """date -> 'YYYY-MM' for indexing into the CPI history."""
    return f"{d.year:04d}-{d.month:02d}"


# ---------------------------------------------------------------------------
# YAML loading
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PMRecord:
    effective_from: date
    amount: Decimal


@dataclass(frozen=True)
class IPCRecord:
    month: str        # YYYY-MM
    ipc_mom: Decimal  # vs. previous month, %
    ipc_yoy: Decimal  # vs. December of previous year, %


def load_data_sources(
    yaml_path: Path | None = None,
) -> tuple[dict[str, list[PMRecord]], list[IPCRecord], dict[str, Any]]:
    """
    Load YAML with subject-of-RF Living Wage history + Rosstat CPI.

    Returns (pm_by_subject, ipc_records, metadata) where each
    `pm_by_subject[subject]` is sorted DESCENDING by effective_from.
    """
    path = yaml_path or DEFAULT_IPC_YML
    if not path.exists():
        raise DataSourceUnavailableError(
            f"YAML not found: {path}. "
            f"Provide --ipc-history-yml or restore the default snapshot."
        )
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise DataSourceUnavailableError(f"Invalid YAML {path}: {exc}") from exc

    pm_raw = data.get("pm_children_history") or {}
    pm_by_subject: dict[str, list[PMRecord]] = {}
    for subject, records in pm_raw.items():
        recs = [
            PMRecord(
                effective_from=parse_date(str(r["effective_from"])),
                amount=D(r["amount"]),
            )
            for r in records
        ]
        recs.sort(key=lambda r: r.effective_from, reverse=True)
        pm_by_subject[subject] = recs

    ipc_raw = data.get("ipc_history") or []
    ipc_records = [
        IPCRecord(
            month=str(r["month"]),
            ipc_mom=D(r["ipc_mom"]),
            ipc_yoy=D(r["ipc_yoy"]),
        )
        for r in ipc_raw
    ]
    ipc_records.sort(key=lambda r: r.month)

    metadata = {
        "source": data.get("source", "Rosstat"),
        "source_url": data.get("source_url", ROSSTAT_SOURCE_URL),
        "last_synced": data.get("last_synced", "unknown"),
    }
    return pm_by_subject, ipc_records, metadata


# ---------------------------------------------------------------------------
# Living Wage lookup
# ---------------------------------------------------------------------------
def get_pm_for_date(
    pm_by_subject: dict[str, list[PMRecord]],
    subject: str,
    target: date,
) -> tuple[Decimal, str]:
    """
    Return (Living Wage, used_subject) for a given date.

    If `subject` is missing from the YAML, fall back to `_default`
    (federal floor).
    """
    used = subject
    records = pm_by_subject.get(subject)
    if not records:
        records = pm_by_subject.get("_default")
        used = "_default"
        if not records:
            raise DataSourceUnavailableError(
                "Neither subject records nor '_default' present in YAML"
            )

    for rec in records:
        if rec.effective_from <= target:
            return rec.amount, used
    return records[-1].amount, used


# ---------------------------------------------------------------------------
# Share-of-earnings (FC RF Art. 81)
# ---------------------------------------------------------------------------
def calculate_share(
    children_count: int,
    income_history: list[dict[str, Any]],
    share_percent_override: Decimal | None = None,
) -> dict[str, Any]:
    """
    Compute share-of-earnings alimony under FC Art. 81.

    If `share_percent_override` is provided (e.g. court ordered 20% instead of
    the default 25%), use it; otherwise apply the standard share by children
    count.
    """
    if children_count < 1:
        raise DataError("children_count must be >= 1")

    if share_percent_override is not None:
        share = D(share_percent_override)
    elif children_count >= 3:
        share = SHARE_BY_CHILDREN_COUNT[3]
    else:
        share = SHARE_BY_CHILDREN_COUNT.get(children_count, SHARE_BY_CHILDREN_COUNT[3])

    monthly_records: list[dict[str, Any]] = []
    total = Decimal("0")
    for period in income_history:
        d_from = parse_date(period["date_from"])
        d_to = parse_date(period["date_to"])
        if d_from > d_to:
            raise DataError(f"date_from {d_from} > date_to {d_to}")
        # Whole months (court convention: round to month).
        months = (d_to.year - d_from.year) * 12 + (d_to.month - d_from.month) + 1
        income = D(period["monthly_income"])
        per_month = income * share / Decimal("100")
        period_total = per_month * Decimal(months)
        total += period_total
        monthly_records.append({
            "from": d_from.isoformat(),
            "to": d_to.isoformat(),
            "months": months,
            "monthly_income": str(money(income)),
            "share_percent": str(share),
            "monthly_alimony": str(money(per_month)),
            "period_total": str(money(period_total)),
        })

    return {
        "type": "share",
        "share_percent": str(share),
        "children_count": children_count,
        "periods": monthly_records,
        "total": str(money(total)),
        "legal_basis": "FC RF Art. 81",
    }


# ---------------------------------------------------------------------------
# Fixed sum with indexation (FC RF Arts. 83, 117)
# ---------------------------------------------------------------------------
def calculate_fixed_with_indexation(
    fixed_amount_kratnoye_pmrk: Decimal,
    decision_date: date,
    current_date: date,
    subject_rf: str,
    pm_by_subject: dict[str, list[PMRecord]],
) -> dict[str, Any]:
    """
    Fixed-sum alimony with indexation proportional to the subject-of-RF
    Living Wage growth (FC Art. 117).

    For each Living Wage update we recompute monthly = kratnoye * pm_at_period.
    """
    if current_date < decision_date:
        raise DataError(f"current_date {current_date} < decision_date {decision_date}")

    subject_records = pm_by_subject.get(subject_rf) or pm_by_subject.get("_default")
    if not subject_records:
        raise DataSourceUnavailableError(
            f"No Living Wage data for subject {subject_rf!r} and no '_default'"
        )

    sorted_recs = sorted(subject_records, key=lambda r: r.effective_from)

    start_pm, used_subject = get_pm_for_date(pm_by_subject, subject_rf, decision_date)

    cursor = decision_date
    cursor_pm = start_pm

    pm_changes: list[tuple[date, Decimal]] = []
    for rec in sorted_recs:
        if decision_date < rec.effective_from <= current_date:
            pm_changes.append((rec.effective_from, rec.amount))

    boundaries = [(cursor, cursor_pm)] + pm_changes
    boundaries.append((current_date, cursor_pm))  # end-of-range placeholder

    periods: list[dict[str, Any]] = []
    total = Decimal("0")
    for i in range(len(boundaries) - 1):
        period_start, period_pm = boundaries[i]
        period_end = boundaries[i + 1][0]
        if period_end <= period_start:
            continue
        monthly = D(fixed_amount_kratnoye_pmrk) * period_pm
        months = (
            (period_end.year - period_start.year) * 12
            + (period_end.month - period_start.month)
        )
        if period_end.day >= period_start.day:
            months += 1
        if months < 1 and period_end > period_start:
            months = 1
        period_total = monthly * Decimal(months)
        total += period_total
        periods.append({
            "from": period_start.isoformat(),
            "to": period_end.isoformat(),
            "months": months,
            "pm_subject_amount": str(money(period_pm)),
            "kratnoye": str(D(fixed_amount_kratnoye_pmrk)),
            "monthly_alimony": str(money(monthly)),
            "period_total": str(money(period_total)),
        })

    return {
        "type": "fixed",
        "subject_rf": used_subject,
        "kratnoye_pmrk": str(D(fixed_amount_kratnoye_pmrk)),
        "decision_date": decision_date.isoformat(),
        "current_date": current_date.isoformat(),
        "periods": periods,
        "total": str(money(total)),
        "legal_basis": "FC RF Arts. 83, 117; VS RF Plenum No. 56 (2017-12-26), para. 27",
    }


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------
def validate_case(case: dict[str, Any]) -> None:
    required = ["case_id", "alimony_type", "children_count"]
    for f_ in required:
        if f_ not in case:
            raise InvalidInputError(f"Missing required field: {f_}")

    a_type = case["alimony_type"]
    if a_type not in ("share", "fixed"):
        raise InvalidInputError(
            f"alimony_type must be 'share' or 'fixed', got {a_type!r}"
        )

    if not isinstance(case["children_count"], int) or case["children_count"] < 1:
        raise DataError("children_count must be int >= 1")

    if a_type == "share":
        if "income_history" not in case:
            raise InvalidInputError("type=share requires income_history")
        if not isinstance(case["income_history"], list) or not case["income_history"]:
            raise DataError("income_history must be a non-empty list")
        for i, p in enumerate(case["income_history"]):
            for k in ("date_from", "date_to", "monthly_income"):
                if k not in p:
                    raise InvalidInputError(f"income_history[{i}]: missing field {k}")
            if D(p["monthly_income"]) < 0:
                raise DataError(f"income_history[{i}].monthly_income < 0")
            parse_date(p["date_from"])
            parse_date(p["date_to"])
    elif a_type == "fixed":
        for f_ in ("fixed_amount_kratnoye_pmrk", "subject_rf",
                   "decision_date", "current_date"):
            if f_ not in case:
                raise InvalidInputError(f"type=fixed requires field {f_}")
        if D(case["fixed_amount_kratnoye_pmrk"]) <= 0:
            raise DataError("fixed_amount_kratnoye_pmrk must be > 0")
        parse_date(case["decision_date"])
        parse_date(case["current_date"])


# ---------------------------------------------------------------------------
# Main computation
# ---------------------------------------------------------------------------
def compute(
    case: dict[str, Any],
    pm_by_subject: dict[str, list[PMRecord]],
    ipc_records: list[IPCRecord],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Run the full calculation against the case."""
    a_type = case["alimony_type"]
    children = int(case["children_count"])

    if a_type == "share":
        share_override = case.get("share_percent")
        share_decimal = D(share_override) if share_override is not None else None
        calc = calculate_share(children, case["income_history"], share_decimal)
    else:
        calc = calculate_fixed_with_indexation(
            fixed_amount_kratnoye_pmrk=D(case["fixed_amount_kratnoye_pmrk"]),
            decision_date=parse_date(case["decision_date"]),
            current_date=parse_date(case["current_date"]),
            subject_rf=case["subject_rf"],
            pm_by_subject=pm_by_subject,
        )

    return {
        "case_id": case["case_id"],
        "input_summary": {
            "alimony_type": a_type,
            "children_count": children,
            "subject_rf": case.get("subject_rf"),
        },
        "calculated": calc,
        "attribution": {
            "source": metadata.get("source", "Rosstat"),
            "source_url": metadata.get("source_url", ROSSTAT_SOURCE_URL),
            "last_synced": metadata.get("last_synced", "unknown"),
            "legal_basis": [
                "FC RF Art. 81  — share of earnings",
                "FC RF Art. 83  — fixed monetary sum",
                "FC RF Art. 117 — FMS indexation proportional to subject Living Wage growth",
                "VS RF Plenum Resolution No. 56 (2017-12-26), para. 27",
            ],
        },
        "markdown_summary": _format_markdown(case, calc, metadata),
    }


def _format_markdown(
    case: dict[str, Any],
    calc: dict[str, Any],
    attribution: dict[str, Any],
) -> str:
    """Markdown summary suitable for pasting into a procedural document.

    Output is in Russian to match the typical court filing context where
    this script is used; logs and code remain in English.
    """
    lines = [
        f"## Расчёт алиментов по делу {case['case_id']}",
        "",
        f"**Тип:** {'Доля от заработка (ст. 81 СК РФ)' if calc['type'] == 'share' else 'ТДС с индексацией (ст. 83, 117 СК РФ)'}",
        f"**Детей:** {case['children_count']}",
        "",
    ]
    if calc["type"] == "share":
        lines.append(f"**Доля:** {calc['share_percent']}% от дохода")
        lines.append("")
        lines.append("| Период | Месяцев | Доход/мес | Алименты/мес | Итог за период |")
        lines.append("|---|---:|---:|---:|---:|")
        for p in calc["periods"]:
            lines.append(
                f"| {p['from']} - {p['to']} | {p['months']} | "
                f"{p['monthly_income']} | {p['monthly_alimony']} | {p['period_total']} |"
            )
    else:
        lines.append(f"**Кратность ПМ:** {calc['kratnoye_pmrk']}x ПМ детей субъекта {calc['subject_rf']}")
        lines.append(f"**Период:** {calc['decision_date']} - {calc['current_date']}")
        lines.append("")
        lines.append("| Период | Месяцев | ПМ | Алименты/мес | Итог |")
        lines.append("|---|---:|---:|---:|---:|")
        for p in calc["periods"]:
            lines.append(
                f"| {p['from']} - {p['to']} | {p['months']} | "
                f"{p['pm_subject_amount']} | {p['monthly_alimony']} | {p['period_total']} |"
            )
    lines.append("")
    lines.append(f"### **ИТОГО: {calc['total']} руб.**")
    lines.append("")
    lines.append("### Источник данных:")
    lines.append("")
    lines.append(
        f"{attribution.get('source', 'Rosstat')}, "
        f"{attribution.get('source_url', ROSSTAT_SOURCE_URL)}, "
        f"last synced: {attribution.get('last_synced', 'unknown')}."
    )
    lines.append("")
    lines.append(f"### Правовое основание: {calc['legal_basis']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Runner / CLI
# ---------------------------------------------------------------------------
def run(
    input_path: Path,
    output_path: Path,
    ipc_history_yml: Path | None = None,
) -> int:
    """Programmatic entry-point."""
    try:
        if not input_path.exists():
            log.error("Input not found: %s", input_path)
            return 1
        case = json.loads(input_path.read_text(encoding="utf-8"))
        validate_case(case)
    except (json.JSONDecodeError, InvalidInputError) as exc:
        log.error("Input error: %s", exc)
        return 1
    except DataError as exc:
        log.error("Data error: %s", exc)
        return 3

    try:
        pm_by_subject, ipc_records, meta = load_data_sources(ipc_history_yml)
    except DataSourceUnavailableError as exc:
        log.error("Data source unavailable: %s", exc)
        return 2

    try:
        result = compute(case, pm_by_subject, ipc_records, meta)
    except DataError as exc:
        log.error("Data error during compute: %s", exc)
        return 3
    except DataSourceUnavailableError as exc:
        log.error("Data source unavailable: %s", exc)
        return 2

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info("Done: %s", output_path)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Deterministic alimony calculator under FC RF "
            "(Arts. 81, 83, 117) with subject Living Wage indexation."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--input", required=True, help="Path to case.json")
    parser.add_argument("--output", required=True, help="Path to result.json")
    parser.add_argument(
        "--ipc-history-yml",
        default=None,
        help=(
            "Path to the embedded YAML with Rosstat CPI + Living Wage history "
            f"(default: {DEFAULT_IPC_YML})"
        ),
    )
    args = parser.parse_args()
    return run(
        input_path=Path(args.input).expanduser(),
        output_path=Path(args.output).expanduser(),
        ipc_history_yml=Path(args.ipc_history_yml).expanduser() if args.ipc_history_yml else None,
    )


if __name__ == "__main__":
    sys.exit(main())
