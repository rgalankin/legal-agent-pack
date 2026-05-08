<!-- Sample workflow for the bankruptcy profile. No YAML frontmatter (GitHub-style example). -->

# Sample workflow: end-to-end bankruptcy of an individual

> Generic illustrative workflow. Not legal advice. All citations are placeholders that an adopter must validate via WebFetch on the day of any filing (KILLCRITIC protocol).

This example shows how the `bankruptcy` profile sequences universal `core/skills/` and the planned bankruptcy-specific skills across the five canonical phases of personal-bankruptcy work.

---

## Phase 1 — Intake and risk assessment

**Goal:** decide whether bankruptcy is the right tool, and if so — which procedure (out-of-court / restructuring / realization).

**Skills engaged:**
- `core/skills/kb-search-first` — pull existing knowledge before any client-facing question
- `core/skills/legal-risk-assessment` — risk profile across discharge-refusal grounds, transaction history, single-dwelling exposure, subsidiary-liability exposure
- *(planned)* `domain-skills/client-intake-bankruptcy/` — structured intake interview

**Inputs collected at intake:**
- Total debt (itemized by creditor: bank loans, microloans, tax arrears, alimony, ИП-period debts, contingent liabilities)
- Property inventory (real estate, vehicles, accounts, securities, debts owed to the client)
- Three-year transaction history (sales, gifts, transfers to relatives, divorces with property division)
- Family composition (spouse, dependents, joint property regime, marital agreement)
- Prior IP / participation in LE management — for subsidiary-liability exposure
- Income sources and stability — to evaluate restructuring feasibility

**Risk-tier output:**
- **Tier 1 (clean):** debt below MFC ceiling, no enforcement procedures or only завершённые ИП under ст. 46 ч. 1 п. 4 ФЗ-229, no risky transactions in the past 3 years, single dwelling not mortgaged → recommend MFC track
- **Tier 2 (standard):** debt above MFC ceiling, stable income → restructuring under ст. 213.12-213.17 may be feasible
- **Tier 3 (most common):** debt above MFC ceiling, no stable income, no risky transactions, single dwelling protected → realization under ст. 213.24-213.28
- **Tier 4 (high-risk):** discharge-refusal grounds present (recent loans known to be unrepayable, concealed property, criminal damages, subsidiary-liability exposure) → bankruptcy not recommended without prior cleanup

**Deliverable:** intake memo with risk tier + recommendation.

---

## Phase 2 — Preparation

**Goal:** assemble the petition package and verify all numbers / norms before filing.

**Skills engaged:**
- `core/skills/legal-risk-assessment` — second-pass review for discharge-refusal grounds and transaction-challenge exposure
- `core/skills/attachments-registry-check` — verify the bankruptcy-specific exhibit matrix is complete
- *(planned)* `domain-skills/tabular-credit-analysis/` — recalculate disputed credit / loan amounts under FZ-353

**Mandatory exhibits (illustrative — verify by current Минэкономразвития form):**
- List of creditors (form approved by Минэкономразвития) — itemized
- Inventory of property (form approved by Минэкономразвития)
- Three-year transaction history
- Bank statements ≥ 3 years from all known accounts
- Salary slips / 2-NDFL for ≥ 3 years
- Family composition certificate
- Marriage / divorce / birth certificates (where applicable)
- Marital agreement (if any)
- Prior IP closure certificate (where applicable)
- Notification of the SRO of choice + financial-manager candidacy
- Receipt of state duty (currently 300 RUB per ст. 333.21 НК РФ — verify)
- Receipt of financial-manager remuneration deposit into the court deposit (currently 25 000 RUB — verify)

**Pre-filing red-team review:**
- `core/skills/red-team-verifier` — what would the financial manager / a secured creditor / the FNS argue against this petition?
- `core/skills/citation-verifier` — KILLCRITIC pass on every cited norm

**Deliverable:** filing package ready for upload.

---

## Phase 3 — Filing

**Goal:** submit the petition through `my.arbitr.ru` with UKEP and complete mandatory publications.

**Skills engaged:**
- *(planned)* `domain-skills/bankruptcy-filing/` — drives the petition flow end-to-end
- `core/skills/draft-legal-document` — draft the petition itself (parameterized via {{PRIMARY_CODE}}=АПК)
- `core/skills/citation-verifier` — final KILLCRITIC sweep before upload
- `core/skills/red-team-verifier` — final adversarial review

**Filing sequence:**
1. Upload petition + exhibits via `my.arbitr.ru` with UKEP of the debtor (or representative under power of attorney)
2. Petition acceptance ruling — typically within 5 working days (ст. 213.6 ФЗ-127)
3. First hearing — court determines whether to introduce restructuring or realization (within 30-90 days of filing)
4. Mandatory Fedresurs publication by the financial manager within the term set by ст. 213.7 — opens the 2-month creditor-claim window

**Deliverable:** procedure introduced, FM appointed, Fedresurs publication completed.

---

## Phase 4 — Monitoring and active conduct

**Goal:** track parallel channels (KAD + Fedresurs), respond to claim filings, defend transactions if challenged, attend hearings.

**Skills engaged:**
- *(planned)* `domain-skills/case-monitoring-bankruptcy/` — dual-channel monitoring with alert rules
- `core/skills/parallel-channels-status-check` — backbone of monitoring
- `core/skills/analyze-case-status` — KAD card analysis on each update
- `core/skills/court-hearing-prep` — before each AS hearing
- *(planned)* `domain-skills/creditor-negotiation/` — objections to creditor claims, mid-procedure settlement
- `core/skills/complaint-anti-bouncing` — escalation against the FM if needed (SRO → Rosreestr → court via ст. 60 ФЗ-127)
- `core/skills/appeal-or-cassation-strategy` — appealing intermediate rulings under АПК

**Critical deadlines to track:**
- 2-month window for creditor РТК filings from Fedresurs publication (ст. 213.7 ч. 4 ФЗ-127)
- FM reports per ст. 213.27 ФЗ-127
- Sale of estate property (auctions, valuation challenges)
- Hearings on transaction challenges (chapter III.1)

**Deliverable:** procedure runs to completion without missed deadlines or unwarranted concessions.

---

## Phase 5 — Completion and post-bankruptcy rehabilitation

**Goal:** secure discharge, manage the 5-year disclosure window, rebuild credit history.

**Skills engaged:**
- `core/skills/legal-risk-assessment` — final pass on discharge-refusal grounds before the FM's final report
- `core/skills/red-team-verifier` — anticipate objections to discharge
- *(planned)* `domain-skills/post-bankruptcy-rehab/` — credit-history rehabilitation calendar
- `core/skills/find-plan` — plan the 5-year disclosure protocol

**Key elements of post-bankruptcy life:**
- Discharge ruling (ст. 213.28 ч. 3 ФЗ-127) — verify it does not invoke ч. 4-6 grounds
- 5-year disclosure window (ст. 213.30 ФЗ-127) — when applying for credit, must disclose prior bankruptcy
- 10-year restriction on management of credit institutions; 3-year restriction on LE management; 5-year on insurance / NPF / investment funds
- Credit-history mark per ФЗ-218 — record persists for 10 years; rehabilitation strategy aims at lawful credit access despite the mark
- Tax effects — discharged debt is generally exempt from PIT under ст. 217 п. 62 НК РФ (verify current redaction)

**Deliverable:** discharge secured + rehabilitation calendar handed to the client.

---

## Universal skills always engaged

Across all five phases, the following universal skills run continuously:

- `core/skills/kb-search-first` — pull existing knowledge before any new research
- `core/skills/session-closing-and-index-sync` — workspace hygiene at end of each session
- `core/skills/voice-response` — voice / chat normalization
- `core/skills/find-plan` — planning the next-step protocol

---

## See also

- [`PROFILE__20260509120000-01.md`](../PROFILE__20260509120000-01.md) — domain overview
- [`statutes-registry__20260509120100-01.md`](../statutes-registry__20260509120100-01.md) — governing norms with KILLCRITIC markers
- [`skills.yml`](../skills.yml) — recommended skill roster
- [`docs/extending-pack__20260501203100-04.md`](../../../docs/extending-pack__20260501203100-04.md) — how to implement the planned bankruptcy-specific skills
