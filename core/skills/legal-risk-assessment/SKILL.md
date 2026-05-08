---
id: skill-legal-risk-assessment-20260509000000-01
name: legal-risk-assessment
description: "Structured five-category risk-matrix (procedural / financial / evidentiary / strategic / reputational) with BATNA / WATNA / ZOPA. Pre-filing assessment that gates downstream skills with proceed / proceed-with-mitigation / reconsider / reject."
title: "Legal Risk Assessment"
summary: "Reproducible matrix that replaces ad-hoc gut-feel case assessment with five risk categories and an explicit verdict. Gates the downstream chain (drafting, filing) and feeds mitigation actions back into the case plan."
type: skill
status: stable
source: legal-agent-pack
ai_weight: P0
created: 2026-05-09T00:00:00Z
updated: 2026-05-09T00:00:00Z
tags: [legal, risk-assessment, batna-watna, case-strategy, pre-filing]
applies_to_profiles: [_all]
version: 1.0.0
---

# Legal Risk Assessment

Reproducible pre-filing risk-matrix across five categories. Replaces gut-feel case assessment with a matrix-driven verdict (`proceed` / `proceed-with-mitigation` / `reconsider` / `reject`) that other skills can consume as a precondition.

The framework draws on the BATNA / WATNA / ZOPA literature; full attribution lives in `LICENSE-NOTES.md`.

## 1. Trigger

The skill runs in any of the following contexts:

1. From `client-intake` for every new matter (mandatory).
2. Before drafting a complaint / objection / petition (pre-filing gate).
3. Before a court hearing (pre-trial assessment).
4. As a periodic review (default cadence: 30 days) on every active matter.
5. From `bankruptcy-filing` as a viability check before drafting the petition.
6. Manually via CLI:

```bash
python3 ./core/scripts/risk_assessment.py \
  --case <case-id> \
  --domain <bankruptcy|family|credit|labor|tax|generic> \
  --output <risk_matrix.json>
```

The skill **does not block** by default; it is an analytical tool. Downstream skills decide whether to proceed based on the verdict.

## 2. Goal

Structure case assessment along five risk categories so the agent and the client see the same picture and the same mitigation plan. Closes problems such as:

1. Pre-filing fork: full denial vs partial reduction vs counter-claim.
2. Bankruptcy viability: discharge-of-debts risk evaluated **before** the petition.
3. Cession-validity assessment before objecting to an assigned claim.
4. Decision to take the matter at all: budget, resources, conflict-of-interest screen.
5. **Self-defeat** screening: e.g. an argument that helps the agent in one matter but undermines the client in a related one.

## 3. Workflow

**Step 1. Fact gathering (interview-style).** Reuse data from `client-intake` if present; otherwise collect:

1. Parties (claimant, respondent, third parties).
2. Timeline (contract date, default date, claim date, current stage).
3. Applicable law (which codes / federal acts).
4. Quantum (principal, interest, penalty, costs).
5. Best-case (full denial of the claim).
6. Compromise-case (reduction to a defensible target).
7. Worst-case (full grant + costs).

**Step 2. Legal qualification.** List the applicable norms. Pass them through `citation-verifier` and keep only `OK_VERIFIED` or `CHECK` (with explicit justification).

**Step 3. Five-category risk analysis (LLM-structured).**

```
SYSTEM: Senior litigator in the relevant jurisdiction.
For each category find risks, score severity (low / medium / high / critical)
and probability (low / medium / high). For high+ propose mitigation.

Case facts: {{ facts }}
Verified norms: {{ verified_norms }}
Client goals: {{ client_goals }}
Counter-party profile: {{ counter_party_profile }}

Categories:
1. PROCEDURAL  (limitation, jurisdiction, form / annexes, track of procedure)
2. FINANCIAL   (filing fees, representation, expert costs, costs reallocation)
3. EVIDENTIARY (burden of proof, admissibility, witness availability)
4. STRATEGIC   (BATNA, WATNA, ZOPA, counter-strategies, self-defeat warnings)
5. REPUTATIONAL/ETHICAL (conflict of interest, data protection, AI-style markers)

Return JSON: {
  "procedural_risks": [...],
  "financial_risks": [...],
  "evidentiary_risks": [...],
  "strategic_risks": {batna, watna, zopa, alternative_procedures, self_defeat_warnings},
  "reputational_risks": [...]
}
```

**Step 4. Aggregate score.**

```
SEVERITY:    low=1, medium=3, high=7, critical=15
PROBABILITY: low=0.2, medium=0.5, high=0.85
score = severity x probability
```

Verdict mapping:

| Total score | high+critical count | Verdict |
|---|---|---|
| < 20 | 0 | `proceed` |
| < 50 | <= 2 | `proceed-with-mitigation` |
| < 100 | <= 5 | `reconsider` |
| >= 100 | any | `reject` |

**Step 5. Mitigation plan.** For every `high` or `critical` risk, produce one concrete action with an owner and a deadline.

**Step 6. KILLCRITIC pass.** Re-read the matrix from the opposite party's perspective:

- Self-defeat screen (a norm with a precondition the client does not meet).
- AI-style markers in the produced text.
- Fabricated case-numbers (Schwartz pattern).
- Cloud-LLM data-leakage risk on personal data.
- Conflict-of-interest screen if the agent represents related parties.

**Step 7. Assemble the report.** Markdown for the client + JSON for downstream skills.

**Step 8. Final recommendation.** A short executive summary on top of the full report.

## 4. Dependencies

**Scripts (planned `core/scripts/` layout):**

- `core/scripts/risk_assessment.py`
- `core/scripts/citation_verifier.py` (already shipped in PR-2)

**Data:**

- `<snapshots-dir>/plenums__YYYYMMDD.json` for the relevant Plenum decisions.
- The matter's `AGENTS.md` (case context).
- Domain-specific risk libraries (e.g. credit-dispute typical risks, bankruptcy typical risks). The pack ships baseline lists; profiles extend them.

**MCP / API:**

- Russian-law MCP (or equivalent) for norm lookup.
- Claude Sonnet 4.5+ (or comparable) for the LLM-structured pass.
- HTTP fetch to the relevant case-tracking portals.

**Other skills (chain):**

- Called from: `client-intake`, `bankruptcy-filing`, `creditor-negotiation`.
- Calls: `citation-verifier` (step 2), `red-team-verifier` (step 6, when text is produced).

## 5. KILLCRITIC chain (5 markers)

Markers mirror `citation-verifier`. They apply to every norm cited in the risk-matrix:

| Marker | Meaning | Action |
|---|---|---|
| `OK_VERIFIED` | Norm exists and is on point. | Use in the matrix. |
| `CHECK` | Frequently miscited (wrong sub-item, wrong category, lost-force article). | Mark as "needs verbose justification". |
| `OUTDATED_REDACTION` | Redaction superseded for the operative date. | **HARD-BLOCK**; rewrite onto the current redaction. |
| `DO_NOT_USE` | Wrong-track norm; fabricated reference. | **HARD-BLOCK**; remove. |
| `UNRELATED` | Correct but not on point. | Drop or move to a separate reasoning section. |

**Domain extensions** (illustrative):

- `STRATEGIC.self_defeat_warnings`: every argument tested against "what if the opposing counsel turns it around?"
- `PROCEDURAL.limitation`: explicit start-date and tolling analysis.
- `FINANCIAL.fee-shifting`: realistic cost reallocation under the local rule.
- `EVIDENTIARY.burden`: who bears the burden under the operative rule (default vs reversed).
- `REPUTATIONAL.data_protection`: risk of leaking personal data through hosted LLMs.

## 6. Edge cases

| Situation | Resolution |
|---|---|
| Minimal information case | Run a baseline `client-intake` checklist first; mark sections `pending`. |
| Hearing in <= 7 days | Lite version: only `PROCEDURAL` + `FINANCIAL` + `EVIDENTIARY`. |
| Conflict of interest (related parties) | Mark `BLOCK - ethical-risk`; escalate to the supervising agent / human. |
| Pro-bono / pilot matter | `proceed` may be acceptable even at `reconsider` if the cost-base allows. |
| Asset-freezing motion expected | Add an `ASSET_FREEZING_RISKS` category. |
| Guarantor in scope | Add specific guarantor-release risks. |
| Mortgage | Add a `MORTGAGE_RISKS` category for the relevant act and exemptions. |
| Cession | Add an `ASSIGNMENT_RISKS` category (notice, transfer, licence). |
| Bankruptcy-discharge gate | Expand `EVIDENTIARY` with a good-faith-evidence sub-section. |
| Appeal / cassation | Run alongside `appeal-or-cassation-strategy`. |

## 7. Output template

Markdown report `risk_assessment_<case_id>.md`:

```markdown
# Risk Assessment: <case_id>
**Date:** YYYY-MM-DD
**Skill:** legal-risk-assessment v1.0
**Domain:** {{ domain }}
**Verdict:** PROCEED-WITH-MITIGATION (score 42, high/critical: 2)

## 1. Procedural risks (3)
| Risk | Severity | Probability | Mitigation |
|---|---|---|---|
| Limitation period | medium | low | Verify start-date and tolling. |
| Jurisdiction | low | low | Confirmed by venue clause. |
| Notice of cession | medium | medium | File a motion to obtain it. |

## 2. Financial risks (2)
| Risk | Severity | Probability | Mitigation |
|---|---|---|---|
| Filing fee | low | high | Allocated in the budget. |
| Representation | medium | high | Approve scope with the client. |

## 3. Evidentiary risks (4)
| Risk | Severity | Probability | Mitigation |
|---|---|---|---|
| Statement missing | **HIGH** | high | File a motion at the first hearing. |
| Original contract missing | medium | medium | Request from the bank; expert review of the copy. |
| Income evidence | medium | medium | Tax filings and pension fund extracts. |
| Witness availability | low | low | Subpoena if needed. |

## 4. Strategic risks (LLM-structured)
**BATNA:** No-litigation outcome (e.g. account freeze + collection fee).
**WATNA:** Full grant + costs.
**ZOPA:** Reduction to statutory penalty + voiding of unfair fees.

**Counter-strategies of the opposing party:**
1. Appeal a partial reduction.
2. File for the debtor's bankruptcy (caution).
3. Request asset-freezing measures.

**Self-defeat warnings:**
- Avoid citing a relief norm whose cap the client overshoots.
- Avoid emphasizing prior credit history that highlights a pattern of default.

## 5. Reputational / ethical risks (3)
| Risk | Severity | Probability | Mitigation |
|---|---|---|---|
| Personal-data leak via hosted LLM | **HIGH** | high (without redaction) | Mandatory PII redaction before any LLM call. |
| AI-style markers in the draft | medium | medium | `red-team-verifier` before finalization. |
| Unverified citations | medium | low | `citation-verifier --strict` is mandatory. |

## 6. Summary
| Category | Total | High/Critical |
|---|---|---|
| Procedural | 3 | 0 |
| Financial | 2 | 0 |
| Evidentiary | 4 | 1 |
| Strategic | 5 | 1 |
| Reputational | 3 | 1 |
| **Total** | **17** | **3 high, 0 critical** |

**Total score:** 42 (medium-high)

## 7. Mitigation plan
- D-20: PII redaction (if applicable).
- D-20: Motion to obtain the statement.
- D-15: Income evidence collected.
- D-10: `tabular-credit-analysis` counter-calculation.
- D-10: Draft objection through `draft-legal-document` + `red-team-verifier`.
- D-5: `citation-verifier` final pass.

## 8. Recommendation
**PROCEED-WITH-MITIGATION** (manageable risk).

ROI: estimated economy 350-500 vs cost 80-150; net 200-350 plus credit-history protection.
```

JSON for machine processing (see `examples/sample-output-legal-risk-assessment.json`).

## 8. Applicability

**Use:** every new matter (mandatory at intake), pre-filing gate, pre-hearing review, periodic review, viability check before bankruptcy.

**Do not use:** routine motions (acquaintance with file, postponement), follow-up filings on an already-approved strategy, internal notes.

## 9. Cross-skill chain

```
client-intake
  -> legal-risk-assessment           <-- this skill
  -> tabular-credit-analysis         (if credit dispute)
  -> bankruptcy-filing               (if bankruptcy decided)
  -> draft-legal-document
  -> citation-verifier               (KILLCRITIC pass)
  -> red-team-verifier               (7-technique critique)
  -> draft-legal-document            (canonical layout)
  -> attachments-registry-check
  -> filing
```

**Called from:** `client-intake`, `bankruptcy-filing`, `creditor-negotiation`.

**Hands off based on the verdict:**
- `proceed` / `proceed-with-mitigation` -> `tabular-credit-analysis` or `draft-legal-document`.
- `reconsider` -> back to the client with alternatives (mediation, settlement, decline).
- `reject` -> decline the matter with a memo.
