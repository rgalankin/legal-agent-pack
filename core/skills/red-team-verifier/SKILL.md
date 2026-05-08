---
id: skill-red-team-verifier-20260509000000-01
name: red-team-verifier
description: "Pre-finalize critique of a procedural draft from the opposite party's perspective. 7 techniques (inversion, citation hardening, burden, counter-argument, internal contradiction, strawman, self-defeat) plus AI-style markers. Hard-block on CRITICAL."
title: "Red-Team Verifier"
summary: "Reproducible pre-finalize hook that replaces ad-hoc KILLCRITIC with a 7-technique critique plus an AI-style markers pass. Returns BLOCK / WARN / OK and a structured remediation list. Runs after citation-verifier and before final layout."
type: skill
status: stable
source: legal-agent-pack
ai_weight: P0
created: 2026-05-09T00:00:00Z
updated: 2026-05-09T00:00:00Z
tags: [legal, red-team, killcritic, pre-finalize, opposition-perspective]
applies_to_profiles: [_all]
version: 1.0.0
---

# Red-Team Verifier

Reproducible pre-finalize hook that critiques a procedural draft from the opposing party's perspective. Replaces ad-hoc red-team review with a 7-technique pass plus an AI-style markers screen. Runs **after** `citation-verifier` and **before** final layout / submission.

## 1. Trigger

The skill runs **automatically** at the end of `draft-legal-document` (after `citation-verifier`, before DOCX build).

It also runs:

1. Before submission via a court e-portal or a state-services portal.
2. On explicit "review the draft" requests from the user.
3. From `attachments-registry-check` when an annex contains legal argumentation.
4. Via CLI:

```bash
python3 ./core/scripts/red_team_verifier.py \
  <path/to/document.md> \
  --rigor strict \
  --doc-type <complaint|objection|petition|motion|appeal>
```

**Hard-block:** the agent must not proceed to DOCX build / submission while the report contains any `CRITICAL` issue. In `--rigor strict`, any `HIGH` issue also blocks.

## 2. Goal

Replace the manual KILLCRITIC pass with a deterministic algorithm that catches:

1. **Self-defeating arguments** - a relief norm whose precondition the client does not meet (e.g. requesting the lower-amount relief track while the actual debt overshoots the cap).
2. **Citation manipulation** - quotes pulled out of the original context.
3. **Burden-of-proof errors** - assigning to the opposing party a burden that the operative rule places on us.
4. **Unanticipated counter-arguments** - the top 3 lines the opposing counsel will pursue.
5. **Internal contradictions** - between the facts section and the prayer for relief.
6. **Strawman** - simplifying the opposing position into a caricature.
7. **AI-style markers** - lexical / structural fingerprints associated with model-generated text.

## 3. Workflow

**Step 0. Preconditions.** The document must have passed `citation-verifier` with status `OK` or `WARN`. Extract sections (facts, applicable law, arguments, prayer for relief) and the list of theses.

**Step 1. INVERSION TEST.** LLM prompt:

```
SYSTEM: Senior litigator representing the OPPOSING PARTY in this matter.
For every main argument of the document, invert it and check whether it
can be turned against the author.

Document: {{ full_text }}
Arguments: {{ arguments }}

For each argument return:
{argument, inversion, could_help_opponent, explanation, severity}
```

**Synthetic example.** A draft asks for a relief track that, by statute, applies only when the requested sum is below a defined cap. The actual debt in the matter overshoots that cap.

- Argument: "Apply the lower-amount relief track."
- Inversion: "The relief track is capped; with the actual debt above the cap the norm does not apply, and citing it concedes that the cap is the relevant frame."
- could_help_opponent: TRUE
- severity: CRITICAL

**Step 2. CITATION HARDENING.** For every Plenum / Review citation:

- Does the original context match how the document uses the quote?
- Is the quote pulled from a general part to address a specific case?
- Does the neighbouring item of the same Plenum contradict our position?

**Step 3. BURDEN TEST.** Map each contested fact to the operative burden rule.

```
Find errors:
1. A burden assigned to the OPPONENT that the rule places on US.
2. Our burden silently dropped.
3. A presumption mis-cited.
```

**Step 4. COUNTER-ARGUMENT ANTICIPATION.** Top 3 lines of the opposing counsel; for each one check whether the draft answers in advance.

**Step 5. INTERNAL CONTRADICTION.** Pair-wise consistency check across:

- Facts <-> prayer for relief.
- Facts <-> applicable law.
- Applicable law <-> arguments.
- Prayer for relief <-> quantum.

**Step 6. STRAWMAN TEST.**

- Are we simplifying the opposing position into a caricature?
- Are we attributing arguments to the opposite party that they did not raise?
- Are we answering a more convenient version of the argument instead of the actual one?

**Step 7. SELF-DEFEAT TEST** (most consequential):

```
SYSTEM: Red-team analyst. Check the document for self-defeat:

1. A norm whose precondition we do not meet?
2. A Plenum citation supporting the opposite party in a neighbouring item?
3. Numerical data that work against us (e.g. low income arguments
   that reflect on parental capacity in a custody dispute)?
4. An admission that simplifies the opposite party's case?
5. A legal category that pulls us under a stricter rule?

Document: {{ full_text }}
Return JSON: [{self_defeat_type, where, consequence, fix_suggestion, severity}]
```

**Step 8. AI-STYLE MARKERS.** Screen for the markers documented in the pack's style stop-list. Lexical signals (illustrative): "important to note", "should be emphasized", "in light of the foregoing", "in this context", interjections such as "Of course!" / "Absolutely!", Latin abbreviations in a non-Latin draft. Structural signals: bullet points in the operative body of a procedural document where the local layout standard expects numbered or running text; em-dashes / en-dashes where the local layout standard expects a hyphen; markdown emphasis inside the document body.

Severity mapping:

| Marker | Severity |
|---|---|
| Em-dash, "should be noted", "in this context" | LOW / MEDIUM |
| Latin abbreviations in a non-Latin draft | HIGH |
| Interjections ("Absolutely!", "Of course!") | HIGH |

**Step 9. Assemble the report.** Markdown with one section per technique plus a summary table.

**Step 10. Decision: BLOCK / WARN / OK.**

```
if CRITICAL: BLOCK
if rigor=strict and HIGH > 0: BLOCK
if HIGH > 2: BLOCK
if HIGH > 0 or MEDIUM > 0: WARN
otherwise: OK
```

**Step 11. Logging.** Persist the report under `<workspace>/logs/red-team-runs/`.

**Step 12. Hand-off.** `OK` -> `draft-legal-document` (final layout). `WARN` -> the human / agent decides whether to proceed. `BLOCK` -> back to the author with a remediation list.

## 4. Dependencies

**Scripts (planned `core/scripts/` layout):**

- `core/scripts/red_team_verifier.py`
- `core/scripts/citation_verifier.py` (already shipped in PR-2; runs before this skill)

**Data:**

- `<snapshots-dir>/plenums__YYYYMMDD.json` for step 2 (Citation Hardening).
- The pack's AI-style stop-list (`docs/ai-style-stoplist.md` once it ships).
- The pack's verified-norms reference (per profile).

**MCP / API:**

- Claude Sonnet 4.5+ (or comparable) for steps 1, 3, 4, 5, 6, 7.
- Russian-law MCP (or equivalent) for step 3 (Burden test).
- HTTP fetch to authoritative sources for cross-checking neighbouring Plenum items.

**Other skills (chain):**

- Called from: `draft-legal-document` (pre-finalize step, **after** `citation-verifier`).
- Calls: `citation-verifier` (when it has not yet been run), `attachments-registry-check` (after `OK`).

## 5. KILLCRITIC chain (5 markers)

Bridge with `citation-verifier` (step 0 assumes a successful pass):

| `citation-verifier` marker | `red-team-verifier` behaviour |
|---|---|
| `OK_VERIFIED` | Run all 7 techniques. |
| `CHECK` | Extra focus on step 2 (Citation Hardening) for those references. |
| `OUTDATED_REDACTION` | Skip; the document is already blocked at `citation-verifier`. |
| `DO_NOT_USE` | Skip; the document is already blocked. |
| `UNRELATED` | Run, but verify that the removal does not leave a strawman. |

Severity mapping inside `red-team-verifier`:

| Severity | Triggers | Action |
|---|---|---|
| `CRITICAL` | Self-defeat (precondition the client does not meet); burden inverted; fabricated case reference. | **HARD-BLOCK** |
| `HIGH` | Citation distortion; missing response on the top counter-argument; internal contradiction; Latin in a non-Latin draft; repeated AI-style markers. | **BLOCK in strict**; otherwise WARN |
| `MEDIUM` | Em-dash; "should be noted"; strawman; counter-argument only partially answered. | WARN |
| `LOW` | "In this context"; "in light of the foregoing"; routine wording. | Informational |

## 6. Edge cases

| Situation | Resolution |
|---|---|
| Routine motion (acquaintance with the file, postponement) | Lite version: only steps 2 (citation), 7 (self-defeat), 8 (style). |
| Strategic document (cassation appeal) | `--rigor strict`; double-LLM cross-validation (two model families). |
| Document targeted at a state body (anti-bouncing complaint, supervisory request) | Add a check for anti-bouncing wording (cross-link to the `complaint-anti-bouncing` skill). |
| Family matter with children in scope | Extra self-defeat warnings on materials that the opposing counsel could turn into a parental-rights argument. |
| Annexes containing legal argumentation | Apply step 2 (Citation Hardening) to citations inside the annexes. |
| Very long document (>30k words) | Chunk per section; reassemble. |
| Document drafted by an external lawyer | Treat as peer review (flagging only); do not block. |
| Retrospective document (period before the operative redaction) | Honour `retrospective_ok=true` from `citation-verifier`. |

## 7. Output template

Markdown report `red_team_report__<doc-id>.md`:

```markdown
# Red-Team Verification Report

**Document:** <path/to/draft.md>
**Type:** <complaint|objection|petition|motion|appeal>
**Domain:** <profile>
**Rigor:** strict
**Date:** YYYY-MM-DD HH:MM:SS
**Decision:** BLOCK (1 CRITICAL, 2 HIGH)

## Step 1: Inversion Test (3 arguments, 1 issue)

### CRITICAL: relief-track precondition

**Argument:** "Apply the lower-amount relief track."

**Inversion:** "The relief track is capped; the debt overshoots the cap, so the norm does not apply and citing it concedes the cap as the relevant frame."

**could_help_opponent:** TRUE
**severity:** CRITICAL
**fix:** Remove the citation; pivot to the relief track that fits the actual quantum.

## Step 2: Citation Hardening (8 citations, 0 issues)

(all citations match the original context)

## Step 3: Burden Test (1 issue)

### HIGH: burden inverted

**Quote:** "The respondent must prove that the relocation does not serve the child's interests."

**Issue:** Under the operative rule both parents bear the burden equally; the proof of "best interest" lies on the moving party, not on the respondent.

**fix:** Rephrase as "the moving party respectfully submits that the proposed arrangement serves the child's best interests because ...".

## Step 4: Counter-Argument Anticipation (top-3)
1. International-law line: NOT ANSWERED.
2. Stability-of-residence line: PARTIALLY ANSWERED.
3. Age-of-child line: PARTIALLY ANSWERED.

## Step 5: Internal Contradictions (0 issues)

## Step 6: Strawman Test (0 issues)

## Step 7: Self-Defeat Test (1 issue)

### MEDIUM: admitted limited overlap

**Quote:** "Over the past year there were 18 days of joint residence ..."

**Self-defeat type:** acknowledged-limited-relationship.

**Consequence:** Opposing counsel can frame "18 days per year" as evidence that the child is more attached to the other parent.

**fix:** Reframe around the quality of contact (sustained presence, emotional attachment, active parenting role) rather than the day-count.

## Step 8: AI-Style Markers (3 findings)

| Marker | Context | Severity |
|---|---|---|
| Em-dash | "...the amount - 50 000..." (8 occurrences) | MEDIUM |
| "should be noted" | "It should be noted that..." | MEDIUM |
| "in light of the foregoing" | "In light of the foregoing..." | LOW |

**fix:** Run the canonical-layout post-processor to enforce hyphens and to remove the listed phrases.

## Summary

| Severity | Count |
|---|---|
| CRITICAL | 1 |
| HIGH | 2 |
| MEDIUM | 3 |
| LOW | 1 |
| **Total** | **7 issues** |

## Decision
**BLOCK** - one CRITICAL issue. Fix and re-run.
```

JSON for machine processing (see `examples/sample-output-red-team-verifier.json`).

## 8. Applicability

**Use:** every procedural document before submission - complaints, objections, petitions, motions, appeals, supervisory complaints. Especially when the document is strategic (cassation, jurisdictional motion).

**Do not use:** internal notes (logs, memory files), short notifications and cover letters where the lite version is sufficient.

## 9. Cross-skill chain

```
draft-legal-document (drafting)
  -> citation-verifier (Pass 1 + Pass 2 KILLCRITIC)
  -> red-team-verifier              <-- this skill
  -> legal-risk-assessment          (if a strategic document)
  -> draft-legal-document           (final layout)
  -> attachments-registry-check
  -> filing
```

**Called from:** `draft-legal-document` (pre-finalize step, **after** `citation-verifier`); occasionally from `attachments-registry-check` when an annex contains legal argumentation.

**Hand-off:**
- `OK` -> `draft-legal-document` (final layout).
- `WARN` -> human / agent decides whether to proceed.
- `BLOCK` -> back to the author with the remediation list and a re-run reminder.
