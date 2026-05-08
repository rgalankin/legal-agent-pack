<!-- red-team-verifier skill README: GitHub example, no DocOps frontmatter -->

# red-team-verifier (skill)

Pre-finalize critique of a procedural draft from the opposing party's perspective. 7 techniques (inversion, citation hardening, burden, counter-argument, internal contradiction, strawman, self-defeat) plus an AI-style markers screen. Returns `BLOCK` / `WARN` / `OK`.

This is the **skill specification** that an AI agent loads at the pre-finalize step. The runnable script lives in `core/scripts/`; the end-user quickstart lives in `examples/`.

## Files

| Path | Purpose |
|---|---|
| `SKILL.md` | Skill spec - 9 sections: Trigger, Goal, Workflow, Dependencies, KILLCRITIC chain, Edge cases, Output template, Applicability, Cross-skill chain. |
| `README.md` | This file. |
| `examples/sample-output-red-team-verifier.json` | Sample report (illustrative; not a test fixture). |

## How an agent uses this skill

1. Load `SKILL.md` after `citation-verifier` and **before** the final DOCX build / submission.
2. Follow the workflow:
   - Step 0 - confirm `citation-verifier` has passed.
   - Step 1 - inversion test.
   - Step 2 - citation hardening.
   - Step 3 - burden test.
   - Step 4 - counter-argument anticipation.
   - Step 5 - internal contradiction check.
   - Step 6 - strawman test.
   - Step 7 - self-defeat test.
   - Step 8 - AI-style markers.
   - Step 9 - assemble the report.
   - Step 10 - decision: `BLOCK` / `WARN` / `OK`.
   - Step 11 - persist the report.
   - Step 12 - hand-off.
3. Never finalize a draft while the report contains a `CRITICAL` issue.

## CLI quickstart

```bash
python3 ./core/scripts/red_team_verifier.py \
  draft.md \
  --rigor strict \
  --doc-type complaint \
  --output red_team_report.json
```

`--rigor strict` blocks on any `HIGH` issue; otherwise only `CRITICAL` blocks.

## Decision rule

```
if CRITICAL: BLOCK
if rigor=strict and HIGH > 0: BLOCK
if HIGH > 2: BLOCK
if HIGH > 0 or MEDIUM > 0: WARN
otherwise: OK
```

## The 7 techniques at a glance

| # | Technique | Catches |
|---|---|---|
| 1 | Inversion | Arguments that flip against the author. |
| 2 | Citation hardening | Quotes pulled out of context. |
| 3 | Burden test | Burdens silently re-assigned to the opposing party. |
| 4 | Counter-argument anticipation | Top counter-argument left unanswered. |
| 5 | Internal contradiction | Mismatches across sections. |
| 6 | Strawman | Caricaturing the opposing position. |
| 7 | Self-defeat | A norm whose precondition the client does not meet. |

## Cross-skill chain

```
draft-legal-document
  -> citation-verifier
  -> red-team-verifier            <-- this skill
  -> legal-risk-assessment        (strategic documents)
  -> draft-legal-document         (final layout)
  -> attachments-registry-check
  -> filing
```

Sample output: see [`examples/sample-output-red-team-verifier.json`](examples/sample-output-red-team-verifier.json).
