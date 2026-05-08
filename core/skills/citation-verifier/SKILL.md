---
id: skill-citation-verifier-20260509000000-01
name: citation-verifier
description: "Pre-commit verification of legal citations with KILLCRITIC two-pass and 5 markers (OK_VERIFIED / CHECK / OUTDATED_REDACTION / DO_NOT_USE / UNRELATED). Hard-block in strict mode."
title: "Citation Verifier"
summary: "Pre-commit verification of legal citations against pravo.gov.ru + Plenum Snapshot + Russian-Law-MCP. Two-pass KILLCRITIC."
type: skill
status: stable
source: legal-agent-pack
ai_weight: P0
created: 2026-05-09T00:00:00Z
updated: 2026-05-09T00:00:00Z
tags: [legal, citations, verification, pravo-gov-ru, pre-commit, killcritic]
applies_to_profiles: [_all]
version: 1.0.0
---

# Citation Verifier

Deterministic pre-commit skill that verifies legal citations in procedural drafts against authoritative sources. Closes the Schwartz-pattern (fabricated case numbers and Plenum points) and routine drafting errors that templates inherit silently (provisions that lost legal force, generic Plenum points cited as procedural grounds, federal-law parts misapplied across jurisdictions).

## 1. Trigger

The skill runs automatically in any of the following contexts:

1. From `draft-legal-document` at the pre-finalize step (before DOCX build / portal submission).
2. From a red-team / verifier skill as the mandatory first check.
3. From `attachments-registry-check` when an attachment contains legal citations.
4. Manually before submission via a court e-portal (e.g. `{{COURT_PORTAL_URL}}`) or a state-services portal.
5. Via CLI:

```bash
python3 ./core/scripts/citation_verifier.py \
  --doc <path/to/document.md> \
  --output <path/to/result.json> \
  --snapshots-dir <path/to/snapshots/> \
  --strict
```

**Hard-block:** in strict mode the agent must not proceed to DOCX build / submission while the report contains any `DO_NOT_USE` or `OUTDATED_REDACTION` verdict.

## 2. Goal

Replace ad-hoc human review of citations with a reproducible algorithm that detects:

1. Provisions that lost legal force.
2. Non-existent items inside a Plenum decision (e.g. asking for an item that exceeds the actual count).
3. Fabricated case numbers (Schwartz-pattern).
4. Norms applied to the wrong procedural track (general jurisdiction vs arbitrazh) or to the wrong party.
5. Outdated redactions after federal-law amendments.
6. Plenum items cited for an unrelated category of cases.
7. Cites left in a draft by accident (not connected to the operative facts).

The output is a per-citation verdict plus a single boolean `ready_to_finalize` and a list of `blockers`.

## 3. Workflow

```
draft document (markdown / text)
   |
   |  extract citations (regex; codes, federal laws, Plenums)
   v
Pass 1 - structural lookup
   |  local Plenum snapshot -> publication.pravo.gov.ru -> Russian-Law-MCP (optional)
   |  config blacklist matched (jurisdiction-specific)
   v
Pass 2 - semantic KILLCRITIC
   |  human-in-the-loop or LLM red-team prompt
   |  hierarchy / cross-jurisdiction / category-of-cases / fabricated-case checks
   v
JSON report (ready_to_finalize: bool, blockers: [...])
   |
   |  strict mode: exit 1 on any blocker
   v
chain to red-team-verifier or back to drafter
```

**Step 1. Preparation.** Make sure the draft has passed semantic editing and is saved as `.md` or `.docx`.

**Step 2. Run Pass 1 (structural).**

```bash
python3 ./core/scripts/citation_verifier.py \
  --doc <path/to/document.md> \
  --output /tmp/citations_pass1.json \
  --snapshots-dir ./snapshots \
  --strict
```

Pass 1 performs:

- Extraction by regex (code articles, federal laws, Plenum decisions, court rulings).
- Routing to the correct source (snapshot -> pravo.gov.ru -> MCP).
- Match against the configured blacklist (`config/citation-verifier-defaults.yml` plus user overrides).
- Assignment of one of the 5 markers to every citation.

**Step 3. Inspect the Pass 1 report.** Open `/tmp/citations_pass1.json`. If any `DO_NOT_USE` or `OUTDATED_REDACTION` is present - stop, fix the draft, repeat Step 2.

**Step 4. Run Pass 2 (semantic KILLCRITIC).** A red-team LLM pass (or a senior peer review) checks what regex cannot:

```
SYSTEM: Senior litigator review. Flag the following classes of error:
1. Wrong hierarchy (article vs part vs item).
2. Norm applied to the wrong procedural track.
3. Plenum item cited for an unrelated category of cases.
4. Fabricated case numbers (Schwartz-pattern).
5. Wrong redaction for the date of filing.
```

**Step 5. Final report.** Combine Pass 1 + Pass 2 into a single JSON + Markdown summary. Decision: `BLOCK` / `WARN` / `OK`.

**Step 6. Logging.** Persist the report under `<workspace>/logs/citation-verifier-runs/YYYY-MM-DD.json` for later regression checks.

**Step 7. Hand off.** On `OK` / `WARN` chain to the next verifier; on `BLOCK` return the draft to the author with the list of edits.

## 4. Dependencies

**Scripts:**

- `core/scripts/citation_verifier.py` (CLI + library API).
- `core/scripts/config/citation-verifier-defaults.yml` (default blacklist; users override via `--config`).

**Data (user-provided):**

- `./snapshots/N<NNN>-<YYYY>.json` - per-Plenum snapshots (shape and example: see `examples/citation-verifier-quickstart.md` shipped with `core/scripts/`).
- Optional: a user-maintained blacklist YAML for jurisdiction-specific common misuses.

**External services (optional):**

- `publication.pravo.gov.ru` - public source for current redactions.
- Russian-Law-MCP - hosted MCP server for `validate_citation` (graceful fallback if unreachable).
- An LLM with capable Russian-law reasoning for Pass 2 (Claude Sonnet 4 / GPT-4 class).

**Sibling skills (cross-skill chain):**

- Called from: `draft-legal-document` (pre-finalize), red-team / verifier skills, `attachments-registry-check`.
- Calls onward: red-team / verifier skills (after `OK` / `WARN`).

## 5. KILLCRITIC chain

| Marker | Meaning | Action |
|--------|---------|--------|
| `OK_VERIFIED` | Confirmed against an authoritative source on the verification date. | Use as is. |
| `CHECK` | Frequently mis-cited; nuance present (historical redaction, ambiguous reference). | Use with explicit justification in the draft. |
| `OUTDATED_REDACTION` | Older redaction; the current redaction is different. | **HARD-BLOCK** in strict mode; rewrite to the current redaction. |
| `DO_NOT_USE` | Lost legal force / does not exist / wrong jurisdiction or wrong party. | **HARD-BLOCK**; replace or remove. |
| `UNRELATED` | The provision exists but is not relevant to the operative facts of the draft. | Remove. |

**Decision rule (strict mode):** if `blockers` is non-empty (any `DO_NOT_USE` / `OUTDATED_REDACTION` / `UNRELATED`), the verifier exits with code `1` and the agent must not finalize the draft.

**Synthetic examples:**

- `ст. 333 ГК РФ` (general clause on reduction of penalty) - typical `OK_VERIFIED` after structural lookup.
- `ст. 380.1 ГПК РФ` - typical `OUTDATED_REDACTION` (the article lost force during the cassation reform; templates still carry it). Pass 1 must catch it from a snapshot or the configured blacklist.
- `п. 999 Постановления Пленума ВС РФ № 56` - obvious `CHECK` / `DO_NOT_USE` (no Plenum has 999 items; either a typo or fabricated). Pass 1 catches it via snapshot bound checking.
- `ст. 17 СК РФ` cited in a B2B contract dispute - typical `UNRELATED` (Family Code clause in a commercial draft).
- A case number with a non-existent district code - typical `DO_NOT_USE` (Schwartz-pattern); Pass 2 LLM check should flag it.

**Two passes minimum:** Pass 1 is structural and offline-friendly; Pass 2 is semantic. Iterate until the report has no new findings.

## 6. Edge cases

| Situation | Resolution |
|-----------|------------|
| Older redaction cited in a retrospective document covering a period before the amendment | `OUTDATED_REDACTION` with `retrospective_ok=true`; allow with explicit justification. |
| Citation without a part/item (`ст. 65 СК`) | `CHECK` with `vague_reference`; require the author to refine. |
| Generic legal-formula reference (`применяется законодательство по аналогии`) | `OK_VERIFIED`; do not block. |
| Regional statute (city / oblast law) | Fetch from the regional gazette; if unreachable - `CHECK` with `verification_method=fallback`. |
| International treaty | Snapshot of the treaty text or fetch from the treaty registry. |
| Reference to a draft federal law (still in committee) | `DO_NOT_USE` strictly (no legal force). |
| Russian-Law-MCP unreachable | Fall back to local snapshot + pravo.gov.ru; mark `verification_method=fallback`. |
| Snapshot older than 30 days | Warn in the report; ask the user to refresh via their snapshot collector. |
| Citation in a foreign language (e.g. translated quote of a foreign statute) | Skip with `unsupported_language`; rely on Pass 2 review. |
| Cite spanning multiple articles (`ст. 88-94 ГПК`) | Verify the boundary articles; if both `OK_VERIFIED`, mark the range `OK_VERIFIED`. |

## 7. Output template

```json
{
  "tool": "citation-verifier",
  "version": "1.0.0",
  "verified_at": "2026-05-09T12:00:00+00:00",
  "input_path": "/path/to/document.md",
  "snapshots_dir": "./snapshots",
  "mcp_enabled": true,
  "total_citations": 12,
  "by_status": {
    "OK_VERIFIED": 9,
    "CHECK": 1,
    "OUTDATED_REDACTION": 1,
    "DO_NOT_USE": 1,
    "UNRELATED": 0
  },
  "citations": [
    {
      "ref": "ст. 380.1 ГПК РФ",
      "type": "article",
      "document": "ГПК",
      "number": "380.1",
      "part": null,
      "position": 412,
      "status": "OUTDATED_REDACTION",
      "source": "config:defaults",
      "details": "Lost legal force during the cassation reform; use ст. 379.5/379.7 ГПК.",
      "common_misuses": []
    }
  ],
  "killcritic_pass2_findings": [],
  "ready_to_finalize": false,
  "blockers": ["1 OUTDATED_REDACTION", "1 DO_NOT_USE"]
}
```

A short Markdown summary is recommended for human review (3-5 columns: `#`, `ref`, `type`, `marker`, `note`).

## 8. Applicability

`applies_to_profiles: [_all]`. Suitable for any profile that drafts Russian-law procedural documents (general civil, family, arbitrazh, administrative, tax, labour). Profile-specific tuning is done by:

- adding profile-aware entries to the user blacklist (`my-config.yml`),
- shipping profile-specific snapshots under `./snapshots/`,
- enabling Russian-Law-MCP if a remote `validate_citation` service is preferred.

**When not to use:**

- Internal artefacts (logs, scratch notes, working memory) - the citation rules are advisory there.
- Retrospective documents covering a period before an amendment - mark `retrospective_ok=true` and accept `OUTDATED_REDACTION` with justification.

## 9. Cross-skill chain

```
draft-legal-document            (drafting)
   |
   v
citation-verifier               (Pass 1 + Pass 2 KILLCRITIC) <- this skill
   |
   v
red-team / verifier skills      (broader critique techniques)
   |
   v
draft-legal-document            (finalization to canonical layout)
   |
   v
attachments-registry-check
   |
   v
submission                      (court e-portal / state-services / postal)
```

**Called from:**

- `draft-legal-document` at the pre-finalize step.
- Any red-team / verifier skill as the first concrete check.
- `attachments-registry-check` when an attachment contains legal citations.

**Hands off to:**

- On `OK` / `WARN` - the next verifier in the chain.
- On `BLOCK` - back to the author with the list of edits.

For a runnable end-to-end example see `examples/citation-verifier-quickstart.md` (shipped under `core/scripts/`).
