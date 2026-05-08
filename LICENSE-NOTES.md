<!-- LICENSE-NOTES: без YAML frontmatter (GitHub convention) -->

# Third-Party Notices and Attributions

This repository (`legal-agent-pack`) is licensed under the **MIT License** (see [`LICENSE`](LICENSE)). The sections below document conceptual influences, upstream sources, runtime dependencies, and data sources used by the pack and its planned extensions. **No third-party code is bundled** in this repository - only conceptual influences and architectural patterns are listed; runtime dependencies are linked but not vendored.

If you are an author whose work is mentioned and you wish a different attribution wording, or you believe MIT compatibility is misrepresented, please open a GitHub issue.

---

## Concepts and inspirations

### Methodology

- **Stanford LegalBench** (HazyResearch/legalbench, BSD-3-Clause for code; per-task data may be NOASSERTION). The rule-recall task family inspired the evaluation approach for the planned `citation-verifier` skill. No code or data from LegalBench is included in this repository.
- **awesome-legal-skills** (https://github.com/lawvable/awesome-legal-skills). The list as a whole is published under CC-BY-NC-ND 4.0 and is used here only for conceptual orientation. Several skill ideas (`legal-risk-assessment`, `red-team-verifier`, `tabular-review`) are reimplemented from scratch in our generic versions, with attribution to original authors below. Per-skill licenses inside the upstream catalog vary; before publishing any skill that is more than concept-level inspired by an upstream skill, the upstream `LICENSE.txt` will be reviewed and the attribution updated accordingly.
- **Patrick Munro et al.** - original authors of `legal-risk-assessment` and `red-team-verifier` skill ideas in `awesome-legal-skills`. Our planned skills with these names are independent generic re-implementations adapted to Russian jurisdiction; they credit the upstream concept while keeping their own prompt language.
- **Microsoft Presidio** (https://github.com/microsoft/presidio, MIT) - detection-pattern reference for the planned `pii-anonymizer-light` skill.
- **ELS-RD/anonymisation** (https://github.com/ELS-RD/anonymisation, Apache-2.0) - conceptual reference for multi-layer PII anonymization architecture.

### Frameworks and protocols

- **Fisher & Ury, "Getting to Yes"** (Penguin, 1981). The BATNA / WATNA / ZOPA negotiation framework is treated as a public-domain set of concepts; no quotations from the book are reproduced. Used in the planned `legal-risk-assessment` skill.
- **Keep a Changelog** (https://keepachangelog.com/) - format used for `CHANGELOG.md`.
- **Semantic Versioning** (https://semver.org/) - versioning policy.
- **Conventional Commits** (https://www.conventionalcommits.org/) - commit message style requested in `CONTRIBUTING.md`.

### Public reference cases

- *Mata v. Avianca, Inc.* (S.D.N.Y. 2023) - publicly reported case in which generative-AI hallucinations led to fabricated case citations. This public news story informed the design goal of the planned `citation-verifier` (defense against fabricated norms / rulings). No content from court documents is reproduced.

---

## Runtime dependencies (not bundled)

The following packages are referenced as runtime requirements by current scripts (`core/scripts/`) and planned scripts (`tools/citation_verifier.py`, `tools/parse_credit_statement.py`, etc.). Each is installed by the user through `pip` and remains under its own license; nothing is vendored into this repository.

| Package | License | Used by |
|---|---|---|
| PyYAML | MIT | manifest validation, configs |
| python-docx | MIT | `core/scripts/build_legal_docs.py`, `core/scripts/patch_docx_inplace.py`, `core/scripts/build_attachments_pack.py`, planned credit-statement parser, planned PII anonymizer |
| pypdf | BSD-3-Clause | `core/scripts/build_attachments_pack.py`, planned PDF-input scripts |
| pandas | BSD-3-Clause | planned `tabular-credit-analysis` |
| camelot-py | MIT | planned `parse_credit_statement.py` |
| openpyxl | MIT | planned `parse_credit_statement.py` |
| Natasha | MIT | planned `pii-anonymizer-light` |
| RapidFuzz | MIT | planned `pii-anonymizer-light` |
| Ollama (runtime) | MIT | planned `pii-anonymizer-light` (local LLM hosting) |
| Qwen 2.5:3b model weights | Tongyi Qianwen License | planned `pii-anonymizer-light` (permissive up to 100M MAU; users with larger deployments must consult Alibaba's terms) |

All listed runtime dependencies are MIT, BSD, Apache-2.0, or otherwise compatible with redistribution under MIT for the pack itself, since the pack does not bundle them.

---

## Data sources

Russian official-text sources are used as ground truth for citation verification and statute snapshots. According to Article 1259 of the Civil Code of the Russian Federation, official documents (laws, court rulings) are not subject to copyright; nevertheless, attribution is provided for the convenience of downstream users.

| Source | URL | Notes |
|---|---|---|
| pravo.gov.ru | https://pravo.gov.ru/ | Official portal of legal information of the Russian Federation |
| Supreme Court of the Russian Federation | https://www.vsrf.ru/ | Plenum resolutions, position summaries |
| Constitutional Court of the Russian Federation | https://www.ksrf.ru/ | Resolutions and definitions |
| Bank of Russia (key rate) | https://www.cbr.ru/hd_base/KeyRate/ | Used by planned `calculate_credit_debt.py`. Required attribution: "Source: Bank of Russia (cbr.ru), https://www.cbr.ru/hd_base/KeyRate/" |
| Rosstat (CPI) | https://rosstat.gov.ru/ | Used by planned `calculate_alimony.py` for indexation |
| consultant.ru / garant.ru / sudact.ru | as published | Secondary verification only; not preferred over pravo.gov.ru |

Snapshots of Plenum resolutions are user-maintained artifacts in `core/snapshots/` (planned). The pack ships only the schema; users are expected to populate snapshots themselves and follow KILLCRITIC verification before relying on them.

---

## Generic versions and excluded confidential material

The skills, scripts, and profiles published in this repository are **generic re-implementations**. The following classes of artifacts from the donor private workspace have been **excluded** and must remain confidential:

- Internal Кредо-Сервис registries (`feedback_legal_norms_verification.md` proprietary blacklists, internal MEMORY notes).
- Client-specific case identifiers, names, and document numbers.
- Locally collected Plenum snapshots that include redactional commentary by individual lawyers on the team.
- CBR key-rate snapshots (must be regenerated by users).
- Configuration of internal MCP servers, tokens, and environment variables.

Confidentiality is enforced by `tools/confidentiality-sweep.py` against the allowlist in `whitelist.yml`. Any contributor migrating material from a private workspace must run the sweep and visually re-read every diff before pushing.

---

## How to update this file

When introducing material that is more than trivially inspired by an external source, append a new section here in the same format:

```markdown
### <skill or module name>

- Source of inspiration (project, paper, public discussion, post): ...
- Upstream license: ...
- Relationship to upstream (independent re-implementation / adaptation / direct port): ...
- Required attribution wording: ...
```

Then update the `source` field in the YAML frontmatter of the affected `.md` file(s) and add an entry in `CHANGELOG.md` under `[Unreleased]`.
