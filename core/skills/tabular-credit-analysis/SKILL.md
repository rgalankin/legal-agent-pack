---
id: skill-tabular-credit-analysis-20260509000000-01
name: tabular-credit-analysis
description: "Pipeline for structural analysis of a credit contract plus account statement. Parses statement to JSON, runs deterministic counter-calculation, produces a per-claim debt report with KILLCRITIC-verified citations."
title: "Tabular Credit Analysis"
summary: "Two-step pipeline (parse-credit-statement → calculate-credit-debt) for credit-dispute drafts. Reduces analysis time from 16-24h to 3-4h. Outputs structured JSON plus a Markdown report consumed by draft-legal-document."
type: skill
status: stable
source: legal-agent-pack
ai_weight: P0
created: 2026-05-09T00:00:00Z
updated: 2026-05-09T00:00:00Z
tags: [legal, credit, banking, counter-calculation, debt-analysis]
applies_to_profiles: [bankruptcy, family-credit]
version: 1.0.0
---

# Tabular Credit Analysis

Deterministic pipeline that converts a credit contract plus an account statement into a structured counter-calculation of the alleged debt. Replaces ad-hoc spreadsheet work with a reproducible JSON + Markdown report that downstream skills can consume directly.

## 1. Trigger

The skill runs in any of the following contexts:

1. From `client-intake` when the case involves a credit/loan dispute.
2. From `legal-risk-assessment` when the strategic risk-matrix flags `FINANCIAL` issues that require a hard counter-calculation.
3. From `bankruptcy-filing` when the petition lists 3+ creditors and the agent must verify the alleged claims one by one.
4. From `creditor-negotiation` (pre-litigation) before drafting a settlement counter-offer.
5. Manually before drafting an objection / counter-claim.
6. Via CLI:

```bash
python3 ./core/scripts/parse_credit_statement.py \
  --input <statement.pdf|csv|xlsx> \
  --output <parsed_statement.json> \
  --bank <vtb|sber|alfa|tinkoff|generic>

python3 ./core/scripts/calculate_credit_debt.py \
  --contract <contract.pdf> \
  --statement <parsed_statement.json> \
  --as-of-date <YYYY-MM-DD> \
  --output <debt_analysis.json>
```

**Do not run** when the credit contract is missing (file a motion to obtain it first), the statement lacks per-operation detail (request a detailed extract), or the engagement letter has not been signed.

## 2. Goal

Replace a 16-24h manual analysis with a 3-4h pipeline:

| Task | Manual | With skill |
|---|---|---|
| Extract key contract parameters | 2-3h | 15-30 min |
| Parse statement into a tabular format | 4-6h | 30-60 min |
| Counter-calculate the statutory penalty | 2-3h | 10 min |
| Find unfair clauses (consumer-protection grounds) | 3-4h | 1h (LLM-assist) |
| Verify the order of repayment | 1-2h | 30 min |
| **Total** | **16-24h** | **3-4h** |

The pipeline produces a single source of truth (one JSON, one Markdown) that `draft-legal-document` and `red-team-verifier` consume without re-extraction.

## 3. Workflow

**Step 1. Inputs.** Collect from the client:

- Credit contract (PDF / DOCX).
- Account statement (PDF / CSV / XLSX).
- Creditor's own calculation if available (PDF) - useful for delta comparison.
- Cut-off date for the counter-calculation (default: drafting date).

**Step 2. Anonymization.** When the contract or statement contains third parties (co-borrowers, guarantors), run the pack's PII redaction skill before sending anything to a hosted LLM. Skip when the only data subject is the represented client.

**Step 3. Parse the statement.**

```bash
python3 ./core/scripts/parse_credit_statement.py \
  --input <statement.pdf> \
  --output <parsed_statement.json> \
  --bank <bank-id>
```

The parser:

- Extracts tables via `camelot` / `tabula` (PDF) or `pandas` (CSV / XLSX).
- Normalizes columns to `date, op_type, amount, balance, narration`.
- Parses dates as `DD.MM.YYYY`.
- Normalizes amounts (comma -> dot, removes spaces).
- Sorts rows chronologically.

**Step 4. Extract contract parameters.** Structural chunking of the contract:

- `subject` (subject of the contract)
- `principal` (loan amount)
- `term_months` (term)
- `rate_pct` (interest rate)
- `apr_pct` (effective annual rate, full cost)
- `penalty_rate` (default penalty)
- `priority_clause` (order of repayment)
- `commission_pct` (fees)
- `security` (collateral / guarantee)

Extraction uses `regex` plus a small structural pass; verify each field against the source page before relying on it.

**Step 5. Counter-calculation.**

```bash
python3 ./core/scripts/calculate_credit_debt.py \
  --contract <contract.pdf> \
  --statement <parsed_statement.json> \
  --as-of-date <YYYY-MM-DD> \
  --output <debt_analysis.json>
```

The script computes:

- Statutory penalty (central-bank key rate x amount x days / 365, segmented by rate-change windows).
- Delta vs the creditor's calculation.
- Reduction grounds for excessive penalty (penalty > 2x statutory rate is a baseline, > 50% of principal is a strong signal).
- Order of repayment (costs -> interest -> principal). Flags any contract clause that reorders this.
- Excluded periods (e.g. statutory moratoria).

**Step 6. LLM-assisted unfair-clause review.** Prompt:

```
SYSTEM: Russian consumer-protection lawyer for credit disputes.
Read the contract and flag clauses that conflict with:
1. Consumer Protection Act (federal).
2. Civil Code rules on void clauses.
3. Constitutional Court rulings on banking fees.
4. Central-bank guidance on bundled insurance.

Contract: {{ contract_chunks }}
Extracted parameters: {{ extracted_params }}

Return JSON: [{section, clause, problem, norm, remedy}]
```

**Step 7. Run `citation-verifier` on every legal reference.** Mandatory:

```bash
python3 ./core/scripts/citation_verifier.py \
  --doc <debt_analysis_with_norms.md> \
  --output <citations.json> \
  --strict
```

Stop on any `OUTDATED_REDACTION` / `DO_NOT_USE` blocker.

**Step 8. Assemble the report.** See the template in section 7.

**Step 9. Run `red-team-verifier` on the report and the draft objection.** Mandatory before handoff to the client.

**Step 10. Hand off to `draft-legal-document`** for final layout (canonical typography, attachments, signature block).

## 4. Dependencies

**Scripts (planned `core/scripts/` layout):**

- `core/scripts/parse_credit_statement.py`
- `core/scripts/calculate_credit_debt.py`
- `core/scripts/citation_verifier.py` (already shipped in PR-2)

**Data:**

- `<snapshots-dir>/cb-key-rate__YYYYMMDD.json` (central-bank key-rate history).
- `<snapshots-dir>/plenums__YYYYMMDD.json` (relevant Plenum decisions on damages and penalty).
- `<snapshots-dir>/moratorium__YYYYMMDD.json` (statutory moratorium periods, if applicable).

**Python libraries:** `pandas`, `pypdf`, `python-docx`, `openpyxl`, `camelot-py`, `tabula-py`, `pytesseract` (for scanned PDFs).

**MCP / API:**

- A Russian-law MCP server (or equivalent) to verify the cited norms.
- Claude Sonnet 4.5+ or equivalent for step 6.
- HTTP fetch to the central-bank rate page.

**Other skills (chain):**

- Called from: `creditor-negotiation`, `bankruptcy-filing`, `client-intake`, `legal-risk-assessment`.
- Calls: `citation-verifier` (step 7), `red-team-verifier` (step 9), `draft-legal-document` (step 10).

## 5. KILLCRITIC chain (5 markers)

Applied to every legal reference produced in step 6. The markers mirror the generic `citation-verifier`, with credit-dispute focus:

| Marker | Meaning | Action |
|---|---|---|
| `OK_VERIFIED` | The norm exists, applies to credit disputes, not superseded. | Use it in the objection. |
| `CHECK` | Likely wrong sub-item (e.g. a Plenum point cited for the wrong category of debtors); a procedural article that lost force. | Refine and re-cite with verbose justification. |
| `OUTDATED_REDACTION` | A redaction of a federal law that no longer applies on the cut-off date. | **HARD-BLOCK**; rewrite onto the current redaction. |
| `DO_NOT_USE` | An arbitrazh-only norm cited in a general-jurisdiction case; a fabricated case number (Schwartz pattern). | **HARD-BLOCK**; remove. |
| `UNRELATED` | A correct citation that does not bear on the operative fact. | Drop or move to a separate reasoning section. |

**Counter-calculation KILLCRITIC (specific):**

- Statutory-penalty article: correct redaction for the operative period?
- Statutory moratorium days excluded?
- Correct rate type (key rate vs the older refinancing rate, depending on period)?
- Plenum point matched to the right class of debtor (commercial vs consumer)?
- Fault-of-the-debtor presumption considered?

## 6. Edge cases

| Situation | Resolution |
|---|---|
| Assignment of debt (cession) | Add a cession-validity check (notice to debtor, transfer of right, licence of the assignee where required). |
| Foreign-currency loans | Convert at the central-bank rate as of each operation date; respect the currency clause. |
| Restructuring | Analyze every supplementary agreement; recompute from the latest restructuring date. |
| Scanned PDF (low quality) | OCR via tesseract + manual validation of key parameters. |
| Statement missing | File a motion to obtain it; mark the report `incomplete`. |
| Insurance bundled with the loan | Separate analysis of voluntary vs imposed insurance per the consumer-protection guidance. |
| Guarantor in scope | Check the guarantor-release rules (e.g. one-year window without suit). |
| Mortgage | Add the relevant mortgage-act references and property-protection rules. |
| Annuity schedule | Recompute with the same formula and check the effective rate. |
| Moratorium period | Exclude moratorium days from the penalty calculation. |
| Capitalization of interest | Apply only when the contract explicitly allows it. |

## 7. Output template

Markdown report `credit_analysis_report__<case_id>.md`:

```markdown
# Credit-contract analysis and counter-calculation
**Case:** {{ case_id }}
**Report date:** YYYY-MM-DD
**Skill:** tabular-credit-analysis v1.0

## 1. Contract parameters

| Parameter | Value |
|---|---|
| Principal | 1 500 000 |
| Term | 60 months |
| Interest rate | 14.5% p.a. |
| APR | 16.83% |
| Default penalty | 0.1% per day (~36.5% p.a.) |
| Order of repayment | Non-statutory (challengeable) |

## 2. Creditor's claim

- Principal: 875 432
- Interest: 234 567
- Penalty: 312 890
- Total claimed: 1 422 889

## 3. Counter-calculation (statutory penalty)

| Period | Days | Key rate | Amount |
|---|---|---|---|
| 01.06.2024 - 28.07.2024 | 57 | 16% | 21 859 |
| 29.07.2024 - 15.09.2024 | 48 | 18% | 20 770 |
| Total (statutory) |  |  | 78 234 |

## 4. Excessive-penalty grounds

- Contractual penalty exceeds the statutory rate by ~4x: ground for reduction.
- Reduction target: 78 234 (== statutory).

## 5. Order-of-repayment violations

[describe with section references and recompute]

## 6. Unfair-clause findings (consumer protection)

[bulleted list with norm + remedy]

## 7. Verified citations

[12 references; all `OK_VERIFIED`]

## 8. Draft objection (handoff)

[passed to draft-legal-document]
```

JSON for machine processing (see `examples/sample-output-tabular-credit-analysis.json`).

## 8. Applicability

**Use:** credit-dispute objections, bankruptcy-filing claim-by-claim review, pre-suit creditor negotiations, motions to reduce penalty.

**Do not use:** internal notes (case-status, client-intake summaries), drafts produced before the engagement letter is signed, corporate credit disputes (different jurisdictional track).

## 9. Cross-skill chain

```
client-intake
  -> legal-risk-assessment
  -> tabular-credit-analysis        <-- this skill
  -> citation-verifier              (step 7, KILLCRITIC pass)
  -> red-team-verifier              (step 9, 7-technique critique)
  -> draft-legal-document           (step 10, canonical layout)
  -> attachments-registry-check
  -> filing portal / mail
```

**Called from:** `creditor-negotiation`, `bankruptcy-filing`, `client-intake`, `legal-risk-assessment`.

**Calls:** `citation-verifier` (step 7), `red-team-verifier` (step 9), `draft-legal-document` (step 10).
