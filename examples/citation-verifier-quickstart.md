<!-- citation-verifier-quickstart: GitHub example, no DocOps frontmatter -->

# citation_verifier - Quickstart

`core/scripts/citation_verifier.py` is a deterministic, three-tier verifier for Russian-law citations embedded in legal documents. It extracts cites (code articles, federal laws, Plenum decisions), looks them up against local snapshots, `publication.pravo.gov.ru`, and a hosted MCP service, then emits a five-status KILLCRITIC verdict per cite.

## Why

Drafts of procedural documents commonly inherit obsolete or irrelevant citations from templates - parts of articles that lost legal force, generic Plenum points cited as procedural grounds, or federal-law parts misapplied across jurisdictions. Manual review is slow and error-prone. `citation_verifier.py` automates Pass 1 and a portion of Pass 2 of a KILLCRITIC review, leaving a focused list of CHECK / DO_NOT_USE cites for human attention.

## Verdicts

| Status | Meaning |
|---|---|
| `OK_VERIFIED` | The cite is valid and current. |
| `CHECK` | Human review required - typically common-misuse pattern detected. |
| `OUTDATED_REDACTION` | The cited provision lost legal force. |
| `DO_NOT_USE` | The cite is incorrect or forbidden by configured policy. |
| `UNRELATED` | The provision exists but does not apply to the context. |

## Install

```bash
git clone https://github.com/<org>/legal-agent-pack.git
cd legal-agent-pack/core/scripts
python3 -m pip install requests pyyaml
```

`requests` and `pyyaml` are optional - the script degrades gracefully without them (offline-only mode, default blacklist still applies).

## Run

### Verify a single text

```bash
python3 citation_verifier.py \
  --text "Применяется ст. 333 ч. 2 ГПК РФ." \
  --output result.json \
  --no-mcp
```

### Verify a Markdown document

```bash
python3 citation_verifier.py \
  --doc draft-complaint.md \
  --output result.json \
  --snapshots-dir ./snapshots \
  --strict
```

`--strict` exits with code `1` when at least one blocker is present (`OUTDATED_REDACTION` / `DO_NOT_USE` / `UNRELATED`). Useful in pre-commit hooks.

### Custom configuration

Copy and extend the defaults:

```bash
cp config/citation-verifier-defaults.yml my-config.yml
# edit my-config.yml: add jurisdiction-specific blacklist entries
python3 citation_verifier.py --doc draft.md --output r.json --config my-config.yml
```

## Snapshots

A snapshot is a small JSON file describing one Plenum decision. The verifier expects `<snapshots-dir>/N<NNN>-<YYYY>.json`. Minimal shape:

```json
{
  "pleenum_n": "56",
  "year": "2017",
  "title": "...",
  "verified_on": "2026-05-09",
  "items": [
    { "n": 27, "topic": "...", "status": "active" },
    { "n": 42, "topic": "...", "status": "amended" },
    { "n": 50, "topic": "...", "status": "active",
      "common_misuses": ["..."] }
  ]
}
```

`status` may be `active`, `amended`, `outdated`, or `superseded`. `common_misuses` is an optional list - if non-empty the verdict will be `CHECK`.

## Output schema

```json
{
  "tool": "citation-verifier",
  "version": "1.0.0",
  "verified_at": "2026-05-09T12:00:00+00:00",
  "snapshots_dir": "./snapshots",
  "mcp_enabled": true,
  "total_citations": 3,
  "by_status": {
    "OK_VERIFIED": 1,
    "CHECK": 1,
    "OUTDATED_REDACTION": 1,
    "DO_NOT_USE": 0,
    "UNRELATED": 0
  },
  "citations": [
    {
      "ref": "ст. 333 ч. 2 ГПК РФ",
      "type": "article",
      "document": "ГПК",
      "number": "333",
      "part": "2",
      "position": 12,
      "status": "OUTDATED_REDACTION",
      "source": "config:defaults",
      "details": "...",
      "common_misuses": []
    }
  ],
  "ready_to_finalize": false,
  "blockers": ["1 OUTDATED_REDACTION"]
}
```

## CI integration

The script's `--strict` mode is the recommended hook for pre-commit / CI:

```yaml
# .github/workflows/verify-citations.yml (sketch)
- name: Verify citations
  run: |
    python3 core/scripts/citation_verifier.py \
      --doc drafts/complaint.md \
      --output /tmp/citations.json \
      --no-mcp \
      --strict
```

## Troubleshooting

- **All cites come back `CHECK`.** Either snapshots are missing or the network is unreachable. Inspect the per-cite `source` field; `no-source-available` means no source returned a hit.
- **`pravo.gov.ru` always returns `unavailable`.** The script uses a 10s timeout. Slow / offline networks can push that limit; raise `pravo_gov_ru.timeout_sec` in your config.
- **Custom code missing from regex.** Russian-law codes are hard-coded (`ГК`, `ГПК`, `АПК`, `КАС`, `УК`, `УПК`, `КоАП`, `СК`, `ТК`, `НК`, `БК`). Open an issue if you need additional codes.
