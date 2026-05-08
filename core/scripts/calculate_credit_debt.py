#!/usr/bin/env python3
"""
calculate_credit_debt.py — Deterministic counter-calculation of consumer-credit
debt under the Russian Civil Code (Arts. 319, 333, 395 CC RF).

Purpose
-------
Independent recomputation of principal balance, interest, and statutory penalty
for a credit-agreement dispute. Designed for use by counsel preparing:
  - objections to a creditor's claim,
  - a motion to reduce penalty under CC Art. 333,
  - an appeal calculation appendix.

Legal basis
-----------
- CC RF Art. 319 — payment-allocation order (costs -> interest -> principal -> penalty)
- CC RF Art. 333 — reduction of disproportionate penalty
- CC RF Art. 395 — statutory interest at the Bank of Russia key rate
- VS RF Plenum Resolution No. 7 (2016-03-24) — proportionality test

Key Rate data architecture (3 layers)
-------------------------------------
1. Embedded YAML (PRIMARY) — guarantees byte-for-byte determinism.
   Default path: `<this_dir>/data/cbr-keyrate-history.yml`.
2. Live API (Bank of Russia SOAP DailyInfo) — for periodic resync of YAML
   (out of scope of this script; provide your own sync tool).
3. Fallback failure — exit code 2.

IMPORTANT: NO LLM-BASED ARITHMETIC. Pure Python + Decimal with explicit
formulas. This is critical for court use — calculations must be reproducible
to the kopeck (cent) across machines and runs.

Usage
-----
    python3 calculate_credit_debt.py \\
        --input case.json \\
        --output result.json \\
        [--cbr-rates-yml /path/to/cbr-keyrate-history.yml]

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
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP, getcontext
from pathlib import Path
from typing import Any

import yaml

# ---------------------------------------------------------------------------
# Constants & configuration
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_KEYRATE_YML = SCRIPT_DIR / "data" / "cbr-keyrate-history.yml"

CBR_API_URL = "https://www.cbr.ru/scripts/XML_dynamic.asp"
CBR_SOURCE_URL = "https://www.cbr.ru/hd_base/KeyRate/"

# Decimal precision (kopecks, 2 digits after point)
getcontext().prec = 28
TWOPLACES = Decimal("0.01")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger("calculate-credit-debt")


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------
class CalcError(Exception):
    """Base exception for the calculator."""


class InvalidInputError(CalcError):
    """Invalid input JSON."""


class KeyRateUnavailableError(CalcError):
    """Could not load the key rate from any configured source."""


class DataError(CalcError):
    """Inconsistent case data."""


# ---------------------------------------------------------------------------
# Decimal helpers
# ---------------------------------------------------------------------------
def D(x: Any) -> Decimal:
    """Safe Decimal conversion via string (avoids float artifacts)."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, int):
        return Decimal(x)
    return Decimal(str(x))


def money(x: Decimal) -> Decimal:
    """Round to 2 decimals (kopecks/cents), banker's HALF_UP."""
    return x.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def parse_date(s: str) -> date:
    """Parse YYYY-MM-DD."""
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError) as exc:
        raise InvalidInputError(f"Invalid date: {s!r}") from exc


# ---------------------------------------------------------------------------
# Key Rate
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class KeyRateRecord:
    effective_from: date
    rate: Decimal


def load_keyrate_history(
    yaml_path: Path | None = None,
) -> tuple[list[KeyRateRecord], dict[str, Any]]:
    """
    Load embedded YAML with key-rate history.

    Returns (records, metadata) where records are sorted by effective_from
    DESCENDING (newest first).
    """
    path = yaml_path or DEFAULT_KEYRATE_YML
    if not path.exists():
        raise KeyRateUnavailableError(
            f"Embedded YAML not found: {path}. "
            f"Provide --cbr-rates-yml or restore the default snapshot."
        )

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise KeyRateUnavailableError(f"Invalid YAML {path}: {exc}") from exc

    raw = data.get("key_rate_history") or []
    if not raw:
        raise KeyRateUnavailableError(
            f"Empty key_rate_history in {path}"
        )

    records: list[KeyRateRecord] = []
    for r in raw:
        records.append(
            KeyRateRecord(
                effective_from=parse_date(str(r["effective_from"])),
                rate=D(r["rate"]),
            )
        )

    # Sort descending (newest first)
    records.sort(key=lambda x: x.effective_from, reverse=True)

    metadata = {
        "source": data.get("source", "Bank of Russia (cbr.ru)"),
        "source_url": data.get("source_url", CBR_SOURCE_URL),
        "last_synced": data.get("last_synced", "unknown"),
    }
    return records, metadata


def get_keyrate_for_date(
    target: date,
    records: list[KeyRateRecord] | None = None,
    yaml_path: Path | None = None,
) -> Decimal:
    """
    Return the key rate of the Bank of Russia in effect on `target`.

    Resolution: take the latest record whose effective_from <= target.
    """
    if records is None:
        records, _ = load_keyrate_history(yaml_path)

    # records is sorted descending
    for rec in records:
        if rec.effective_from <= target:
            return rec.rate

    # Target predates all records — fall back to the oldest record
    if records:
        return records[-1].rate
    raise KeyRateUnavailableError("Empty key rate history")


# ---------------------------------------------------------------------------
# CC RF Art. 319 — payment allocation order
# ---------------------------------------------------------------------------
def apply_payment_priority_319(
    costs: Decimal,
    interest: Decimal,
    principal: Decimal,
    neustoyka: Decimal,
    payment: Decimal,
) -> dict[str, Decimal]:
    """
    Apply the payment allocation order under CC RF Art. 319:
        1. Creditor's costs
        2. Interest
        3. Principal
        4. Penalty (last)

    Returns the allocation breakdown plus the new balances.
    """
    remaining = D(payment)

    paid_costs = min(remaining, D(costs))
    remaining -= paid_costs

    paid_interest = min(remaining, D(interest))
    remaining -= paid_interest

    paid_principal = min(remaining, D(principal))
    remaining -= paid_principal

    paid_neustoyka = min(remaining, D(neustoyka))
    remaining -= paid_neustoyka

    return {
        "paid_costs": money(paid_costs),
        "paid_interest": money(paid_interest),
        "paid_principal": money(paid_principal),
        "paid_neustoyka": money(paid_neustoyka),
        "remaining_payment": money(remaining),
        "new_costs": money(D(costs) - paid_costs),
        "new_interest": money(D(interest) - paid_interest),
        "new_principal": money(D(principal) - paid_principal),
        "new_neustoyka": money(D(neustoyka) - paid_neustoyka),
    }


# ---------------------------------------------------------------------------
# CC RF Art. 395 — statutory interest at the key rate
# ---------------------------------------------------------------------------
def calculate_neustoyka_395(
    amount_due: Decimal,
    start: date,
    end: date,
    records: list[KeyRateRecord] | None = None,
    yaml_path: Path | None = None,
) -> dict[str, Any]:
    """
    Compute the statutory penalty under CC RF Art. 395 for [start, end).

    Formula:
        penalty = sum_over_subperiods( amount_due * (rate/100) / 365 * days )
    where each subperiod corresponds to one continuous key-rate value.

    `end` is exclusive (CC convention: "until the day of payment").
    """
    if start >= end:
        return {
            "total_neustoyka": "0.00",
            "periods": [],
            "days": 0,
            "amount_due": str(money(amount_due)),
        }

    if records is None:
        records, _ = load_keyrate_history(yaml_path)

    # records are sorted descending; iteration helper wants ascending
    sorted_recs = sorted(records, key=lambda r: r.effective_from)

    periods: list[dict[str, Any]] = []
    total = Decimal("0")
    cursor = start
    total_days = 0

    while cursor < end:
        current_rate = get_keyrate_for_date(cursor, records)

        # Find next change after `cursor`
        next_change: date | None = None
        for r in sorted_recs:
            if r.effective_from > cursor:
                next_change = r.effective_from
                break

        period_end = end if next_change is None else min(end, next_change)
        days = (period_end - cursor).days
        if days <= 0:
            break

        # penalty = amount * (rate/100) / 365 * days
        period_amount = (
            D(amount_due) * (current_rate / Decimal("100")) / Decimal("365") * Decimal(days)
        )
        total += period_amount
        total_days += days

        periods.append({
            "from": cursor.isoformat(),
            "to": period_end.isoformat(),
            "days": days,
            "rate": str(current_rate),
            "amount": str(money(period_amount)),
        })
        cursor = period_end

    return {
        "total_neustoyka": str(money(total)),
        "periods": periods,
        "days": total_days,
        "amount_due": str(money(D(amount_due))),
    }


# ---------------------------------------------------------------------------
# CC RF Art. 333 — proportionality
# ---------------------------------------------------------------------------
def assess_disproportionality_333(
    neustoyka: Decimal,
    principal: Decimal,
) -> dict[str, Any]:
    """
    Assess penalty proportionality under CC RF Art. 333 + VS RF Plenum
    Resolution No. 7 (2016-03-24).

    Heuristic (NOT a hard rule): a penalty exceeding 100% of the principal
    has a high probability of being deemed disproportionate.

    The function returns the assessment plus a recommendation to file a
    motion to reduce. It deliberately does NOT propose a specific reduction
    coefficient — that decision belongs exclusively to the court (Plenum
    No. 7, paras. 71-77).
    """
    if D(principal) <= 0:
        return {
            "neustoyka": str(money(D(neustoyka))),
            "principal": str(money(D(principal))),
            "ratio_percent": None,
            "disproportionate": None,
            "recommendation": (
                "Cannot assess proportionality: principal is zero. "
                "Manual review required."
            ),
            "legal_basis": "CC RF Art. 333; VS RF Plenum No. 7 (2016-03-24)",
        }

    ratio = (D(neustoyka) / D(principal) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    disproportionate = ratio > Decimal("100")

    if disproportionate:
        recommendation = (
            "File a motion to reduce the penalty under CC RF Art. 333. "
            "The penalty exceeds 100% of the principal, a common indicator "
            "of disproportionality (VS RF Plenum No. 7 of 2016-03-24)."
        )
    else:
        recommendation = (
            "The penalty does not exceed 100% of the principal. "
            "Reduction under CC RF Art. 333 is possible but less likely. "
            "The court decides on a case-by-case basis."
        )

    return {
        "neustoyka": str(money(D(neustoyka))),
        "principal": str(money(D(principal))),
        "ratio_percent": str(ratio),
        "disproportionate": disproportionate,
        "recommendation": recommendation,
        "legal_basis": "CC RF Art. 333; VS RF Plenum No. 7 (2016-03-24)",
    }


# ---------------------------------------------------------------------------
# Contract interest (simple)
# ---------------------------------------------------------------------------
def calculate_contract_interest(
    principal_balance: Decimal,
    rate_apr: Decimal,
    days: int,
) -> Decimal:
    """
    Simple contract interest for the simplified counter-calculation:
        I = balance * (rate/100) / 365 * days
    """
    if days <= 0 or D(principal_balance) <= 0:
        return Decimal("0")
    return (
        D(principal_balance) * (D(rate_apr) / Decimal("100")) / Decimal("365") * Decimal(days)
    )


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------
def validate_case(case: dict[str, Any]) -> None:
    """Validate the input JSON case."""
    required = ["case_id", "principal", "rate_apr", "start_date", "end_date", "payments"]
    for field_ in required:
        if field_ not in case:
            raise InvalidInputError(f"Missing required field: {field_}")

    if D(case["principal"]) <= 0:
        raise DataError("principal must be > 0")
    if D(case["rate_apr"]) < 0:
        raise DataError("rate_apr must not be negative")

    start = parse_date(case["start_date"])
    end = parse_date(case["end_date"])
    if start >= end:
        raise DataError(f"start_date {start} >= end_date {end}")

    payments = case.get("payments", [])
    if not isinstance(payments, list):
        raise InvalidInputError("payments must be a list")

    for i, p in enumerate(payments):
        if "date" not in p or "amount" not in p:
            raise InvalidInputError(f"payment[{i}]: requires fields 'date' and 'amount'")
        if D(p["amount"]) < 0:
            raise DataError(f"payment[{i}].amount < 0")
        parse_date(p["date"])  # format check


# ---------------------------------------------------------------------------
# Main computation
# ---------------------------------------------------------------------------
def compute(
    case: dict[str, Any],
    keyrate_records: list[KeyRateRecord],
    keyrate_meta: dict[str, Any],
) -> dict[str, Any]:
    """
    Run a full counter-calculation against the case.

    Strategy (simplified counter-calculation):
      1. Replay all payments in CC Art. 319 order (costs are taken as 0;
         interest is accrued up to the payment date from the running balance).
      2. After the final payment, accrue interest on the remaining principal
         until end_date.
      3. Apply CC Art. 395 penalty on the overdue principal.
      4. Compare with the creditor's calculation if provided; flag deltas.
    """
    principal0 = D(case["principal"])
    rate_apr = D(case["rate_apr"])
    start = parse_date(case["start_date"])
    end = parse_date(case["end_date"])
    payments = sorted(case.get("payments", []), key=lambda p: p["date"])

    balance_principal = principal0
    accrued_interest = Decimal("0")
    accrued_neustoyka = Decimal("0")
    paid_total = Decimal("0")

    cursor = start
    last_regular_payment: date | None = None
    delinquency_start: date | None = None

    payment_log: list[dict[str, Any]] = []

    for p in payments:
        p_date = parse_date(p["date"])
        p_amount = D(p["amount"])
        paid_total += p_amount

        days = (p_date - cursor).days
        if days > 0:
            accrued_interest += calculate_contract_interest(
                balance_principal, rate_apr, days
            )

        result = apply_payment_priority_319(
            costs=Decimal("0"),
            interest=accrued_interest,
            principal=balance_principal,
            neustoyka=accrued_neustoyka,
            payment=p_amount,
        )
        accrued_interest = result["new_interest"]
        balance_principal = result["new_principal"]
        accrued_neustoyka = result["new_neustoyka"]

        payment_log.append({
            "date": p_date.isoformat(),
            "amount": str(money(p_amount)),
            "applied": {
                "interest": str(result["paid_interest"]),
                "principal": str(result["paid_principal"]),
                "neustoyka": str(result["paid_neustoyka"]),
            },
            "balance_after": {
                "principal": str(balance_principal),
                "interest": str(accrued_interest),
                "neustoyka": str(accrued_neustoyka),
            },
        })

        cursor = p_date
        if p.get("type", "regular") == "regular":
            last_regular_payment = p_date

    # Delinquency: 30 days after the last regular payment
    if last_regular_payment and last_regular_payment < end:
        delinquency_start = last_regular_payment + timedelta(days=30)
        if delinquency_start >= end:
            delinquency_start = None

    # Accrue interest until end_date
    days_to_end = (end - cursor).days
    if days_to_end > 0:
        accrued_interest += calculate_contract_interest(
            balance_principal, rate_apr, days_to_end
        )

    # CC Art. 395 penalty on the overdue balance
    neustoyka_395_data: dict[str, Any]
    if delinquency_start and delinquency_start < end and balance_principal > 0:
        neustoyka_395_data = calculate_neustoyka_395(
            amount_due=balance_principal,
            start=delinquency_start,
            end=end,
            records=keyrate_records,
        )
    else:
        neustoyka_395_data = {
            "total_neustoyka": "0.00",
            "periods": [],
            "days": 0,
            "amount_due": str(money(balance_principal)),
        }

    neustoyka_total = D(neustoyka_395_data["total_neustoyka"])

    disprop = assess_disproportionality_333(neustoyka_total, balance_principal)

    creditor = case.get("creditor_calculation", {})
    comparison: dict[str, Any] = {}
    if creditor:
        for field_, our_val in [
            ("principal_due", balance_principal),
            ("interest_due", accrued_interest),
            ("neustoyka_due", neustoyka_total),
        ]:
            if field_ in creditor:
                cred_val = D(creditor[field_])
                delta = cred_val - our_val
                comparison[field_] = {
                    "creditor": str(money(cred_val)),
                    "calculated": str(money(our_val)),
                    "delta": str(money(delta)),
                    "needs_clarification": abs(delta) > Decimal("1.00"),
                }

    return {
        "case_id": case["case_id"],
        "input_summary": {
            "principal": str(money(principal0)),
            "rate_apr": str(rate_apr),
            "currency": case.get("currency", "RUB"),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "payments_count": len(payments),
        },
        "payments": {
            "count": len(payments),
            "total_paid": str(money(paid_total)),
            "log": payment_log,
        },
        "calculated": {
            "principal_remaining": str(money(balance_principal)),
            "interest_due": str(money(accrued_interest)),
            "neustoyka_395": str(money(neustoyka_total)),
            "neustoyka_periods": neustoyka_395_data["periods"],
            "delinquency_start": (
                delinquency_start.isoformat() if delinquency_start else None
            ),
            "delinquency_days": neustoyka_395_data["days"],
            "total_due": str(money(
                balance_principal + accrued_interest + neustoyka_total
            )),
        },
        "disproportionality": disprop,
        "comparison": comparison,
        "attribution": {
            "source": keyrate_meta.get("source", "Bank of Russia (cbr.ru)"),
            "source_url": keyrate_meta.get("source_url", CBR_SOURCE_URL),
            "last_synced": keyrate_meta.get("last_synced", "unknown"),
            "legal_basis": [
                "CC RF Art. 319 — payment allocation order",
                "CC RF Art. 333 — penalty proportionality",
                "CC RF Art. 395 — statutory interest at the Bank of Russia key rate",
                "VS RF Plenum Resolution No. 7 (2016-03-24)",
            ],
        },
        "markdown_summary": _format_markdown(
            case_id=case["case_id"],
            principal=balance_principal,
            interest=accrued_interest,
            neustoyka=neustoyka_total,
            disprop=disprop,
            comparison=comparison,
            attribution=keyrate_meta,
        ),
    }


def _format_markdown(
    case_id: str,
    principal: Decimal,
    interest: Decimal,
    neustoyka: Decimal,
    disprop: dict[str, Any],
    comparison: dict[str, Any],
    attribution: dict[str, Any],
) -> str:
    """Markdown summary suitable for pasting into a procedural document.

    Output is in Russian to match the typical court filing context where
    this script is used; logs and code remain in English.
    """
    total = principal + interest + neustoyka
    lines = [
        f"## Контр-расчёт задолженности по делу {case_id}",
        "",
        "### Расчёт ответчика (детерминистический, ст. 319, 395 ГК РФ):",
        "",
        f"- Основной долг: **{money(principal)} руб.**",
        f"- Проценты по договору: **{money(interest)} руб.**",
        f"- Неустойка по ст. 395 ГК РФ: **{money(neustoyka)} руб.**",
        f"- **ИТОГО: {money(total)} руб.**",
        "",
    ]

    if comparison:
        lines.append("### Сравнение с расчётом истца:")
        lines.append("")
        lines.append("| Статья | Расчёт истца | Расчёт ответчика | Расхождение |")
        lines.append("|---|---:|---:|---:|")
        for field_, vals in comparison.items():
            mark = " !" if vals["needs_clarification"] else ""
            lines.append(
                f"| {field_} | {vals['creditor']} | {vals['calculated']} | "
                f"{vals['delta']}{mark} |"
            )
        lines.append("")

    if disprop.get("disproportionate"):
        lines.append("### Соразмерность неустойки (ст. 333 ГК РФ):")
        lines.append("")
        lines.append(
            f"Неустойка ({disprop['ratio_percent']}% от основного долга) "
            f"явно несоразмерна последствиям нарушения. "
            f"Заявляется ходатайство о её уменьшении на основании ст. 333 ГК РФ."
        )
        lines.append("")

    lines.append("### Источник ключевой ставки:")
    lines.append("")
    lines.append(
        f"{attribution.get('source', 'Bank of Russia (cbr.ru)')}, "
        f"{attribution.get('source_url', CBR_SOURCE_URL)}, "
        f"last synced: {attribution.get('last_synced', 'unknown')}."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Runner / CLI
# ---------------------------------------------------------------------------
def run(
    input_path: Path,
    output_path: Path,
    cbr_rates_yml: Path | None = None,
) -> int:
    """
    Programmatic entry-point.

    Returns exit code:
        0 — success
        1 — invalid input
        2 — key rate unavailable
        3 — data error
    """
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
        records, meta = load_keyrate_history(cbr_rates_yml)
    except KeyRateUnavailableError as exc:
        log.error("Key rate unavailable: %s", exc)
        return 2

    try:
        result = compute(case, records, meta)
    except DataError as exc:
        log.error("Data error during compute: %s", exc)
        return 3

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
            "Deterministic counter-calculation of credit debt under "
            "CC RF Arts. 319, 333, 395."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--input", required=True, help="Path to case.json")
    parser.add_argument("--output", required=True, help="Path to result.json")
    parser.add_argument(
        "--cbr-rates-yml",
        default=None,
        help=(
            "Path to the embedded YAML with Bank of Russia key-rate history "
            f"(default: {DEFAULT_KEYRATE_YML})"
        ),
    )
    args = parser.parse_args()

    return run(
        input_path=Path(args.input).expanduser(),
        output_path=Path(args.output).expanduser(),
        cbr_rates_yml=Path(args.cbr_rates_yml).expanduser() if args.cbr_rates_yml else None,
    )


if __name__ == "__main__":
    sys.exit(main())
