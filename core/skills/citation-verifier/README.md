<!-- citation-verifier skill README: GitHub example, no DocOps frontmatter -->

# citation-verifier (skill)

Pre-commit verification of Russian-law citations in procedural drafts. Two-pass KILLCRITIC review with five verdicts: `OK_VERIFIED`, `CHECK`, `OUTDATED_REDACTION`, `DO_NOT_USE`, `UNRELATED`. Hard-block in strict mode.

This is the **skill specification** that an AI agent loads before running the verifier. The runnable script lives in `core/scripts/`; the end-user quickstart lives in `examples/`.

## Files

| Path | Purpose |
|---|---|
| `SKILL.md` | Skill spec - 9 sections: Trigger, Goal, Workflow, Dependencies, KILLCRITIC chain, Edge cases, Output template, Applicability, Cross-skill chain. |
| `README.md` | This file. |
| `examples/sample-output.json` | Sample report (illustrative; not a test fixture). |

## How an agent uses this skill

1. Load `SKILL.md` before drafting or finalizing a procedural document.
2. Follow the workflow:
   - Step 1 - prepare the draft (`.md` or `.docx`).
   - Step 2 - run Pass 1 (structural lookup) via `core/scripts/citation_verifier.py`.
   - Step 3 - inspect the JSON report; stop on any blocker.
   - Step 4 - run Pass 2 (semantic KILLCRITIC) - human or LLM red-team.
   - Step 5 - merge into a final report (`OK` / `WARN` / `BLOCK`).
   - Step 6 - persist the report under `<workspace>/logs/citation-verifier-runs/`.
   - Step 7 - hand off to the next skill in the chain (red-team verifier or finalization).
3. Never finalize a draft while `ready_to_finalize` is `false`.

## CLI quickstart

```bash
# verify a Markdown draft
python3 ./core/scripts/citation_verifier.py \
  --doc draft-complaint.md \
  --output result.json \
  --snapshots-dir ./snapshots \
  --strict
```

`--strict` exits with code `1` on any blocker (`OUTDATED_REDACTION` / `DO_NOT_USE` / `UNRELATED`). Suitable for pre-commit hooks and CI.

For full CLI options, snapshot shape, and CI-integration sketch see [`examples/citation-verifier-quickstart.md`](../../scripts/../../examples/citation-verifier-quickstart.md) (shipped with `core/scripts/`).

## Configuration

Default policy lives in `core/scripts/config/citation-verifier-defaults.yml`. Users override via `--config my-config.yml`. Recommended overrides per jurisdiction:

- `blacklist:` - articles that lost legal force in your practice area.
- `plenums.snapshots_dir:` - path to user-maintained Plenum snapshots.
- `mcp.enabled:` - turn Russian-Law-MCP on / off.
- `pravo_gov_ru.timeout_sec:` - raise on slow networks.

## Cross-skill chain

```
draft-legal-document
   -> citation-verifier (this skill)
   -> red-team / verifier skills
   -> finalization
   -> attachments-registry-check
   -> submission
```

## Applicability

`applies_to_profiles: [_all]`. Works for any profile that drafts Russian-law procedural documents (general civil, family, arbitrazh, administrative, tax, labour). Profile-specific tuning is done via the user config and snapshots, not via skill edits.

## License

MIT (inherited from the repository root).
