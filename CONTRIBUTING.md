<!-- CONTRIBUTING: без YAML frontmatter (GitHub convention) -->

# Contributing to legal-agent-pack

Thank you for considering a contribution. This project is a universal AI-lawyer pack for Russian-jurisdiction legal practice; it is intentionally tooling-driven, opinionated about documentation and verification, and conservative about what enters the public repository.

This document is the contributor checklist. The full standards live in `docs/` (DocOps, KILLCRITIC, KB-FIRST, canonical layout, universal-vs-specific, extending-pack).

---

## Project mission

`legal-agent-pack` provides:

1. **Identity templates** for deploying a personal AI lawyer agent (`AGENTS.md / CLAUDE.md / SOUL.md / IDENTITY.md / USER.md / HEARTBEAT.md / TOOLS.md / INDEX.md / config.yml`).
2. **Universal skills** (`core/skills/`) - operational procedures applicable across legal domains.
3. **Domain profiles** (`profiles/<domain>/`) - codified expertise for a specific area (currently `family/`; `arbitration/` and `bankruptcy/` are roadmap items).
4. **Automation scripts** (`core/scripts/`, `tools/`) - DOCX generation, attachment packs, install / validate / confidentiality-sweep tooling.

The pack ships generic, production-quality patterns. Confidential client data, internal company artifacts, and proprietary registries are explicitly excluded - see `tools/confidentiality-sweep.py` and `whitelist.yml`.

---

## Repository structure

```
legal-agent-pack/
|-- core/                   # universal layer (identity, skills, scripts)
|   |-- identity/
|   |-- skills/<name>/SKILL__YYYYMMDDhhmmss-NN.md
|   `-- scripts/<name>.py
|-- profiles/               # domain-specific layer
|   |-- _PROFILE.template/
|   |-- family/
|   |   |-- PROFILE__*.md
|   |   |-- statutes-registry__*.md
|   |   `-- domain-skills/<name>/SKILL__*.md
|   `-- <future>/           # arbitration, bankruptcy, tax, labor...
|-- tools/                  # install / validate / confidentiality-sweep / add-profile
|-- docs/                   # standards (DocOps, KILLCRITIC, KB-FIRST, etc.)
|-- integrations/           # planned: MCP servers, external integrations
|-- LICENSE                 # MIT
|-- LICENSE-NOTES.md        # third-party attributions
|-- CHANGELOG.md            # Keep a Changelog format
|-- CONTRIBUTING.md         # this file
|-- README.md
|-- ROADMAP__*.md
|-- manifest.json
`-- whitelist.yml
```

---

## DocOps frontmatter (mandatory for every `.md` with timestamp in name)

Every Markdown file whose name contains a timestamp (`<slug>__YYYYMMDDhhmmss-NN.md`) must include a YAML frontmatter block with the following 10 fields:

```yaml
---
id: 20260508140000-01           # matches the timestamp+suffix in the filename
title: "Human-readable title"
summary: >                      # 2-4 lines, fold-block (`>`)
  One short paragraph describing the document.
type: legal-skill               # see catalog in docs/docops-standards
status: draft                   # draft | active | archived | deprecated | superseded
source: skill-creator           # see source allowlist in docs/docops-standards
ai_weight: high                 # high | normal | low
created: 2026-05-08             # immutable after creation
updated: 2026-05-08             # bump on substantive edits
tags:                           # 3-5 tags from ~/Documents/AgentOps/tags.yml
  - legal-product/skill
  - docops/standard
---
```

For skills (`core/skills/<name>/SKILL__*.md`) the following extension fields are also required:

```yaml
name: kb-search-first                                # internal activation name
description: "Mirrors summary; consumed by Claude Code UI"
allowed-tools: Read,Grep,Glob,WebSearch,WebFetch
applies_to_profiles: [_all]                          # or [family, arbitration, bankruptcy]
applies_to_environments: [kb_enabled, kb_disabled]   # or one of them
```

Anchor files without timestamps in their names are limited to: `AGENTS.md`, `CLAUDE.md`, `SOUL.md`, `IDENTITY.md`, `USER.md`, `TOOLS.md`, `INDEX.md`, `HEARTBEAT.md`, `MEMORY.md`, plus root-level `README.md`, `LICENSE`, `INSTALL.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `ROADMAP.md`. These do not need a YAML frontmatter.

Memory feedback files use the form `feedback_<topic>.md` (no timestamp, no frontmatter).

---

## Naming convention

- File names: lowercase kebab-case, with timestamp and 2-digit collision suffix: `<slug>__YYYYMMDDhhmmss-NN.<ext>`.
- `slug`: 1-5 words, no dates, no author names.
- `id` field in YAML must equal the timestamp portion of the filename.
- Anchor files: see exceptions above.

---

## KILLCRITIC protocol (mandatory for any document citing legal norms)

Every document that contains references to articles of codes, federal laws, Plenum resolutions, or court rulings must pass KILLCRITIC verification before merge:

1. Extract all citations.
2. WebFetch each citation against the source hierarchy (pravo.gov.ru -> consultant.ru -> garant.ru -> vsrf.ru -> ksrf.ru -> sudact.ru).
3. Tag each citation with one of five status markers:
   - `OK VERIFIED YYYY-MM-DD` - confirmed on date.
   - `CHECK` - frequently miscited; use with caution.
   - `OUTDATED REDACTION` - older redaction; update wording.
   - `DO NOT USE` - has lost force, does not exist, or applies to a different branch / party.
   - `UNRELATED` - left over from a different draft; remove.
4. Fix all `OUTDATED REDACTION` / `DO NOT USE` / `UNRELATED` items.
5. Run at least two rounds (the second round must produce zero new findings).

Full protocol: `docs/killcritic-protocol__*.md`.

---

## KB-FIRST policy (mandatory for any skill or script that searches information)

Search order:

1. `kb_search()` (only when `kb_enabled`)
2. `unified_search()` (only when `kb_enabled`)
3. `contact_search()` (only when `kb_enabled`)
4. `message_search()` (only when `kb_enabled`)
5. Filesystem (`Read` / `Glob` / `Grep`) - universal
6. Web (`WebSearch` / `WebFetch`) - public information only
7. Ask the user with a "I did not find X in [list of sources]; please clarify" template

Skills must declare `applies_to_environments: [kb_enabled, kb_disabled]` or a single mode. Full policy: `docs/kb-first-policy__*.md`.

---

## Python script conventions

- Shebang: `#!/usr/bin/env python3`
- `from __future__ import annotations`
- Multi-line docstring with sections "Использование" / "Usage" and "Exit codes"
- Type hints in modern style (`list[str]`, `dict[str, Any]`)
- CLI on `argparse`, including `--dry-run` and `--verbose`
- Logging via `logging.getLogger("...")`, set up in a `setup_logging(verbose)` helper
- Constants in `UPPER_CASE` with a comment-link to the relevant standard in `docs/`
- Documented exit codes (0 = success, 1 = manifest / config error, 2 = validation, etc.)
- Heavy dependencies: prefer documenting them in the script's docstring rather than auto-installing them; if auto-install is used, gate it behind a CLI flag and explain in the docstring

A minimal smoke test (bash) per script is preferred (see `tools/test_install.sh` as a reference).

---

## Pull Request workflow

1. **Open or comment on a discussion / issue first** for non-trivial changes (>1 file, new profile, new integration). For small typo fixes, a direct PR is fine.
2. **Fork the repository** and create a branch:
   - `feature/<topic>` - new functionality
   - `fix/<issue-id>` - bug fix
   - `docs/<topic>` - documentation only
3. **Write commits in Conventional Commits style**: `feat:`, `fix:`, `docs:`, `refactor:`, `chore:`, `test:`.
4. **Keep PRs small** - target <=500 lines of diff. One PR = one logical unit.
5. **Run validation locally** before pushing:
   - `python3 tools/validate.py --mode pack` exits 0
   - `python3 tools/confidentiality-sweep.py` exits 0 (no client names, no PII)
   - For new skills / docs: pass DocOps lint (`python3 ~/Documents/AgentOps/scripts/docops-lint.py <pack-root> --report` if you have it; otherwise rely on `tools/validate.py`)
   - For new scripts: a smoke test that exits 0 on a minimal input
   - For documents with legal citations: KILLCRITIC pass complete, all citations marked `OK VERIFIED`
6. **Open a PR** with:
   - Title: `<type>: <short summary>` matching the leading commit
   - Body: purpose, list of changes, link to the related issue, the validation checklist below
7. **Address review feedback** with new commits (do not force-push during review unless asked).

### PR validation checklist

```
- [ ] All changed `.md` files (with timestamp in name) have a complete 10-field YAML frontmatter
- [ ] All changed skills declare `applies_to_profiles` and `applies_to_environments`
- [ ] All file names follow `<slug>__YYYYMMDDhhmmss-NN.<ext>` (or are anchor files)
- [ ] No `{{PLACEHOLDERS}}` left in finalized files
- [ ] No client names, no real case numbers (or only entries explicitly added to `whitelist.yml`)
- [ ] `tools/confidentiality-sweep.py` exits 0
- [ ] `tools/validate.py --mode pack` exits 0
- [ ] KILLCRITIC pass for every legal citation in changed files
- [ ] `LICENSE-NOTES.md` updated when introducing third-party-inspired material
- [ ] `CHANGELOG.md` updated under `[Unreleased]`
- [ ] Conventional Commits messages
```

---

## Confidentiality

- Never commit names of real clients, real case numbers, contact data, internal registries, or proprietary blacklists.
- The `tools/confidentiality-sweep.py` script enforces this; `whitelist.yml` documents the exceptions allowed for demo data.
- If you migrate material from a private workspace, run the sweep, then visually re-read every diff before pushing.

---

## Licensing

The repository is licensed under MIT (see `LICENSE`). By submitting a contribution you agree that your contribution will also be released under the MIT License.

If your contribution is inspired by an external project (an open-source skill catalog, an academic paper, a public discussion), please:

- Document the inspiration in `LICENSE-NOTES.md` (one section per skill / module).
- Set the `source` field in YAML frontmatter to capture the upstream attribution (e.g. `source: "adapted from <project> by <author> (license: ...)"`).
- For skills derived from third-party MIT/Apache work, mirror the upstream license headers as required by that license.

If a contribution is inspired by content under copyleft (GPL/AGPL) or non-commercial (CC-BY-NC*) licenses, it cannot be merged - rewrite as a generic implementation with attribution to the public concept only.

---

## Code style and tests

- Python 3.11+, type hints, structured logging.
- Bash for smoke tests; keep them deterministic and offline (no network calls without `--online` flag).
- For now, the project does not require pytest; smoke tests under `tools/test_*.sh` are the convention. A future PR may introduce pytest with a `pyproject.toml`; please do not add it ad-hoc in unrelated PRs.

---

## Where to ask questions

- For design discussions: open a GitHub issue with the `discussion` or `enhancement` label.
- For confirmed bugs: open an issue with steps to reproduce.
- For sensitive matters (security, attribution disputes): contact the maintainer directly via the email in `LICENSE`.

Thanks for contributing, and welcome aboard.
