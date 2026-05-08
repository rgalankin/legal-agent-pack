<!-- tabular-credit-analysis skill README: GitHub example, no DocOps frontmatter -->

# tabular-credit-analysis (skill)

Pipeline that converts a credit contract plus an account statement into a structured counter-calculation. Two CLI steps (`parse_credit_statement.py`, `calculate_credit_debt.py`), one JSON, one Markdown report. Reduces analysis time from 16-24h to 3-4h.

This is the **skill specification** that an AI agent loads before running the pipeline. The runnable scripts live in `core/scripts/`; the end-user quickstart lives in `examples/`.

## Files

| Path | Purpose |
|---|---|
| `SKILL.md` | Skill spec - 9 sections: Trigger, Goal, Workflow, Dependencies, KILLCRITIC chain, Edge cases, Output template, Applicability, Cross-skill chain. |
| `README.md` | This file. |
| `examples/sample-output-tabular-credit-analysis.json` | Sample report (illustrative; not a test fixture). |

## How an agent uses this skill

1. Load `SKILL.md` after `legal-risk-assessment` flags `FINANCIAL` issues that need a hard counter-calculation.
2. Follow the workflow:
   - Step 1 - collect contract, statement, optional creditor calculation, cut-off date.
   - Step 2 - anonymize third parties if any.
   - Step 3 - parse the statement (`core/scripts/parse_credit_statement.py`).
   - Step 4 - extract contract parameters (regex + structural pass).
   - Step 5 - run the counter-calculation (`core/scripts/calculate_credit_debt.py`).
   - Step 6 - LLM-assisted unfair-clause review.
   - Step 7 - run `citation-verifier` (`--strict`) on every cited norm.
   - Step 8 - assemble the report.
   - Step 9 - run `red-team-verifier` on the report and the draft objection.
   - Step 10 - hand off to `draft-legal-document`.
3. Never finalize a draft while step 7 reports any `OUTDATED_REDACTION` / `DO_NOT_USE` / `UNRELATED`.

## CLI quickstart

```bash
# 1) parse the statement
python3 ./core/scripts/parse_credit_statement.py \
  --input statement.pdf \
  --output parsed_statement.json \
  --bank generic

# 2) counter-calculate the debt
python3 ./core/scripts/calculate_credit_debt.py \
  --contract contract.pdf \
  --statement parsed_statement.json \
  --as-of-date 2026-05-25 \
  --output debt_analysis.json

# 3) verify citations before finalizing
python3 ./core/scripts/citation_verifier.py \
  --doc debt_analysis_with_norms.md \
  --output citations.json \
  --snapshots-dir ./snapshots \
  --strict
```

The pipeline scripts ship in a follow-up PR (`core/scripts/` track). The skill spec is profile-agnostic: the same workflow applies to bankruptcy filings (claim-by-claim review) and to ordinary credit-dispute objections.

## Inputs and outputs

| Step | Input | Output |
|---|---|---|
| 3 | Statement (PDF / CSV / XLSX) | `parsed_statement.json` (normalized rows) |
| 4 | Contract (PDF / DOCX) | Extracted parameters (in-memory) |
| 5 | Parsed statement + contract | `debt_analysis.json` (counter-calculation) |
| 6 | Contract chunks + parameters | List of unfair-clause findings (JSON) |
| 7 | Markdown draft with citations | `citations.json` + verdict |
| 8 | All of the above | `credit_analysis_report__<case_id>.md` |

Sample output: see [`examples/sample-output-tabular-credit-analysis.json`](examples/sample-output-tabular-credit-analysis.json).

## Decision rule

The agent finalizes the report when:

- All cited norms are `OK_VERIFIED` or `CHECK` (with an explicit re-cite).
- `red-team-verifier` returns `OK` or `WARN` (no `CRITICAL`, no `HIGH` in `--strict`).
- The counter-calculation aligns with the parsed statement (no orphan rows, no negative balances at the close).

Otherwise, the agent fixes the report and re-runs the failing step.

## Cross-skill chain

```
client-intake -> legal-risk-assessment -> tabular-credit-analysis
                                            -> citation-verifier
                                            -> red-team-verifier
                                            -> draft-legal-document
                                            -> attachments-registry-check
                                            -> filing
```
