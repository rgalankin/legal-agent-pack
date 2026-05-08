<!-- README: no YAML frontmatter (GitHub convention) -->

# `mcp-russian-law/` — Russian-Law-MCP Integration

> Live validation of legal citations against pravo.gov.ru (12,369 federal laws, 77,647 articles).

**Upstream:** [Ansvar Systems SE — russian-law-mcp](https://github.com/ansvar-systems/russian-law-mcp)
**License:** Apache 2.0
**Transport:** HTTP (hosted) or stdio (self-host)

---

## What it is

Russian-Law-MCP is an open-source MCP server maintained by Ansvar Systems SE that exposes the contents of the official Russian legal portal **pravo.gov.ru** as MCP tools. It provides:

- **12,369 federal laws** (ФЗ, кодексы, конституция).
- **77,647 articles** indexed and searchable.
- **Real-time currency checks** (whether an article is in force as of a given date).
- **Hosted endpoint:** `https://russian-law-mcp.fly.dev/mcp` (zero-setup).
- **Self-host option:** Docker compose, ~1 hour setup.

## Available MCP tools

| Tool | Purpose | Example |
|---|---|---|
| `validate_citation` | Verify that a citation (e.g., `ст. 333 ГК РФ`) exists and is in force | `validate_citation("ст. 333 ГК РФ")` → `OK_VERIFIED` |
| `check_currency` | Check whether an article was in force on a specific date | `check_currency("ст. 333 ч. 2 ГПК РФ", "2026-01-01")` → `WARN_REPEALED` |
| `lookup_article` | Retrieve full text of an article | `lookup_article("ст. 80 СК РФ")` → text |
| `search_by_keyword` | Free-text search across the corpus | `search_by_keyword("неустойка")` → list of articles |

## Use in this pack

Russian-Law-MCP is referenced by:

- **`core/scripts/citation_verifier.py`** — primary lookup; uses `validate_citation` and `check_currency` for every cited norm in a draft document.
- **`core/skills/draft-legal-document/SKILL.md`** — Step 7 (citation audit) checks norms via this MCP.
- **`core/skills/appeal-or-cassation-strategy/SKILL.md`** — verifies that procedural norms (КАС, ГПК) cited in appeals are still in force.

## Known limitations

The MCP server is excellent but **not exhaustive**. Two known gaps require workarounds:

### 1. Decimal-numbered articles missing

Articles like `ст. 213.4 ГК РФ` (банкротство граждан) sometimes return `NOT_FOUND` even though they exist on pravo.gov.ru. This is an indexing limitation upstream.

**Workaround:** `core/scripts/citation_verifier.py` falls back to a local snapshot or returns `WARN_NEEDS_MANUAL_CHECK` when a decimal article is `NOT_FOUND`. Skill authors should treat `NOT_FOUND` for decimal articles as inconclusive, not absence-of-evidence.

### 2. Plenum Resolutions not covered

Постановления Пленума ВС РФ (e.g., № 56 от 2017 г. о взыскании алиментов) are **not** in the upstream corpus. MCP is laws-only.

**Workaround:** Use **Pleenum Snapshots** in `../snapshots/` together with `citation_verifier.py`'s dual-lookup logic:

1. Tries Russian-Law-MCP first (for ФЗ/кодексы).
2. Falls back to local Pleenum Snapshots for Plenum citations (`п. 5 Постановления Пленума ВС РФ № 56`).

This dual lookup is documented in `core/scripts/citation_verifier.py` and `core/skills/draft-legal-document/SKILL.md` Step 7.

## Quick start

See [`setup-guide.md`](setup-guide.md). Hosted setup takes ~2 minutes.

## License attribution

Russian-Law-MCP is © Ansvar Systems SE, released under [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). This pack only references the public hosted endpoint or self-host instructions; no Ansvar code is bundled here.
