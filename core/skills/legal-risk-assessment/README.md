<!-- legal-risk-assessment skill README: GitHub example, no DocOps frontmatter -->

# legal-risk-assessment (skill)

Reproducible pre-filing risk-matrix across five categories (procedural, financial, evidentiary, strategic, reputational). Outputs a `proceed` / `proceed-with-mitigation` / `reconsider` / `reject` verdict that downstream skills consume as a precondition.

This is the **skill specification** that an AI agent loads before assessing a matter. The runnable script lives in `core/scripts/`; the end-user quickstart lives in `examples/`.

## Files

| Path | Purpose |
|---|---|
| `SKILL.md` | Skill spec - 9 sections: Trigger, Goal, Workflow, Dependencies, KILLCRITIC chain, Edge cases, Output template, Applicability, Cross-skill chain. |
| `README.md` | This file. |
| `examples/sample-output-legal-risk-assessment.json` | Sample matrix (illustrative; not a test fixture). |

## How an agent uses this skill

1. Load `SKILL.md` at intake (mandatory) and again before drafting / filing.
2. Follow the workflow:
   - Step 1 - gather facts (or reuse `client-intake`).
   - Step 2 - qualify the law and run `citation-verifier` on the cited norms.
   - Step 3 - LLM-structured five-category analysis.
   - Step 4 - aggregate score and assign a verdict.
   - Step 5 - mitigation plan for every `high` / `critical` risk.
   - Step 6 - KILLCRITIC pass (self-defeat, AI-style, fabricated cites, data-leak, conflict of interest).
   - Step 7 - assemble the report (Markdown for the client, JSON for skills).
   - Step 8 - executive recommendation.
3. Hand off based on the verdict:
   - `proceed` / `proceed-with-mitigation` -> next skill (`tabular-credit-analysis`, `draft-legal-document`, ...).
   - `reconsider` -> back to the client with alternatives.
   - `reject` -> decline with a memo.

## CLI quickstart

```bash
python3 ./core/scripts/risk_assessment.py \
  --case sample-2026-0001 \
  --domain credit \
  --output risk_matrix.json
```

## Verdict mapping

```
SEVERITY:    low=1, medium=3, high=7, critical=15
PROBABILITY: low=0.2, medium=0.5, high=0.85
score = severity x probability
```

| Total score | high+critical count | Verdict |
|---|---|---|
| < 20 | 0 | `proceed` |
| < 50 | <= 2 | `proceed-with-mitigation` |
| < 100 | <= 5 | `reconsider` |
| >= 100 | any | `reject` |

## BATNA / WATNA / ZOPA

The strategic category uses the standard negotiation framework:

- **BATNA** - best alternative to the negotiated agreement.
- **WATNA** - worst alternative.
- **ZOPA** - zone of possible agreement.

Attribution lives in the repository's `LICENSE-NOTES.md`.

## Cross-skill chain

```
client-intake -> legal-risk-assessment
                    -> citation-verifier (norms)
                    -> red-team-verifier (when text is produced)
                    -> tabular-credit-analysis | draft-legal-document | bankruptcy-filing
                    -> filing
```

Sample output: see [`examples/sample-output-legal-risk-assessment.json`](examples/sample-output-legal-risk-assessment.json).
