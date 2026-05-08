<!-- core/scripts/README: GitHub example, no DocOps frontmatter -->

# core/scripts

Universal automation scripts shipped with `legal-agent-pack`. All scripts are
zero-configuration by default and degrade gracefully when optional dependencies
(`requests`, `pyyaml`, `python-docx`) are missing.

## Inventory

| Script | Purpose |
|---|---|
| `build_attachments_pack.py` | Builds an indexed attachments pack from a YAML manifest, copying source files into `Приложения/Прил_NN_*` and computing per-file page counts. |
| `build_legal_docs.py` | Generates DOCX from Markdown legal-document drafts using the canonical layout (Times New Roman 10pt, A4 page, 30/15/20/20 mm margins, header at 8.5 cm left indent). |
| `patch_docx_inplace.py` | Applies YAML find/replace patches to an existing DOCX, preserving manual formatting and producing versioned output (`_v1.0` -> `_v1.1`). |
| `citation_verifier.py` | Deterministic 3-tier verifier for Russian-law citations (Plenum snapshots + `publication.pravo.gov.ru` + Russian-Law-MCP) with KILLCRITIC verdicts. |

## citation_verifier.py

Quickstart: see [`examples/citation-verifier-quickstart.md`](../../examples/citation-verifier-quickstart.md).

Default configuration: [`config/citation-verifier-defaults.yml`](config/citation-verifier-defaults.yml).

```bash
python3 citation_verifier.py \
  --doc path/to/draft.md \
  --output result.json \
  --snapshots-dir ./snapshots \
  --strict
```

Five KILLCRITIC verdicts: `OK_VERIFIED`, `CHECK`, `OUTDATED_REDACTION`,
`DO_NOT_USE`, `UNRELATED`. JSON output is stable and suitable for CI gating.

## Tests

```bash
cd core/scripts
python3 -m pytest tests/ -v
```

The shipped test suite uses synthetic fixtures only (`tests/fixtures/sample-snapshots/`). No client / case / project-specific data is used.
