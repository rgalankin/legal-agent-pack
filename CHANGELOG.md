<!-- CHANGELOG: без YAML frontmatter (GitHub convention) -->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned (Stage XII / v1.1)

- 5 new advanced skills:
  - `citation-verifier` - pre-commit verification of legal citations against pravo.gov.ru, locally maintained Pleenum snapshots, and Russian-Law-MCP
  - `tabular-credit-analysis` - parse and counter-calculate credit-dispute objections (ст. 333/395/319 ГК, Plenum 7/2016)
  - `legal-risk-assessment` - 5-category risk matrix plus BATNA/WATNA/ZOPA framework
  - `red-team-verifier` - 7 critique techniques plus AI-style markers detection
  - `pii-anonymizer-light` - 5-layer local PII anonymizer (regex + dictionary NER + Natasha NER + fuzzy matching + local LLM)
- 5 new automation scripts:
  - `tools/citation_verifier.py`
  - `tools/calculate_credit_debt.py`
  - `tools/parse_credit_statement.py`
  - `tools/calculate_alimony.py`
  - `tools/pleenum_collector.py` v0
- `profiles/bankruptcy/` - generic ФЗ-127 profile (debtor-side and creditor-side)
- `integrations/` layer (new):
  - `integrations/mcp-russian-law/`
  - `integrations/mcp-dadata/`
  - `integrations/snapshots/`
- Documentation:
  - `CONTRIBUTING.md` (this PR)
  - `CHANGELOG.md` (this PR)
  - `LICENSE-NOTES.md` (this PR)
- Optional: GitHub Actions CI for `validate.py` + `confidentiality-sweep.py`

### Added (this PR / Stage XII PR-1)

- `CONTRIBUTING.md` - contributor checklist (DocOps frontmatter, KILLCRITIC, KB-FIRST, PR workflow, confidentiality, licensing)
- `CHANGELOG.md` - Keep a Changelog format
- `LICENSE-NOTES.md` - third-party attributions

## [1.0.0] - 2026-05-01

Initial public release. The pack ships:

### Added

- `core/identity/` - 9 identity templates (`AGENTS / CLAUDE / SOUL / IDENTITY / USER / HEARTBEAT / TOOLS / INDEX / config`)
- `core/skills/` - 14 universal operational skills:
  `draft-legal-document`, `complaint-anti-bouncing`, `gosuslugi-filing-rules`,
  `attachments-registry-check`, `parallel-channels-status-check`,
  `appeal-or-cassation-strategy`, `kb-search-first`,
  `session-closing-and-index-sync`, `analyze-case-status`,
  `court-hearing-prep`, `payment-deferral-strategy`,
  `enforcement-defense`, `voice-response`, `find-plan`
- `core/scripts/` - 3 DOCX automation scripts:
  `build_legal_docs.py`, `patch_docx_inplace.py`, `build_attachments_pack.py`
  (canonical layout: Times New Roman 10pt, 30/15/20/20 mm margins, header 8.5 cm,
  short hyphen `-`, A4, no-PDF policy)
- `profiles/family/` - reference family-law profile for the Russian Federation
- `profiles/_PROFILE.template/` - skeleton for creating new profiles
- `tools/install.py`, `tools/validate.py`, `tools/confidentiality-sweep.py`,
  `tools/add-profile.py`, `tools/test_install.sh`, `tools/test-config.yml`
- `docs/` - 8 standards documents (DocOps standards, schema, KILLCRITIC protocol,
  KB-FIRST policy, canonical layout, universal-vs-specific, memory-system,
  customization-guide, extending-pack)
- `manifest.json`, `whitelist.yml`, `INSTALL`, `ROADMAP`, `README`, `LICENSE` (MIT)

### Notes

- `manifest.json` reports `version: 0.1.0-draft` while the git tag is `v1.0.0`;
  the repository is functionally complete through Stage XI but the manifest
  field has not been bumped. A future maintenance PR may align them.

[Unreleased]: https://github.com/rgalankin/legal-agent-pack/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/rgalankin/legal-agent-pack/releases/tag/v1.0.0
