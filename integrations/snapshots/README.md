<!-- README: no YAML frontmatter (GitHub convention) -->

# `snapshots/` — Pleenum Resolution Snapshots

> Local JSON registry of paragraphs from Постановления Пленума Верховного Суда РФ. Used by `core/scripts/citation_verifier.py` for citation validation when Russian-Law-MCP cannot help (Plenums are not in pravo.gov.ru's MCP-indexed corpus).

**Format:** JSON (UTF-8).
**Schema:** see [`_template-pleenum.json`](_template-pleenum.json).
**Storage convention:** `<your-deployment>/snapshots/N<NNN>-<YYYY>.json`.

---

## What is a Pleenum Snapshot?

A **Pleenum Snapshot** is a JSON file enumerating individual paragraphs (пункты) of a single Постановление Пленума ВС РФ — for example, № 56 от 26.12.2017 «О применении судами законодательства при рассмотрении дел, связанных со взысканием алиментов».

Each snapshot contains:

- Identifying metadata (number, date, title, official URL).
- The list of paragraphs (`items`), each with full text or a high-fidelity paraphrase.
- Tags, applicability hints, and known misuses.
- Verification metadata (`verified_on`, `next_review`, `version`).

## Why are snapshots needed?

Russian-Law-MCP (see [`../mcp-russian-law/`](../mcp-russian-law/README.md)) covers federal laws and codices but **not** Plenum Resolutions. Yet ~30 % of legal citations in pleadings reference Plenums — they are critical for procedural and substantive rules of application.

Without snapshots, `citation_verifier.py` cannot validate `п. 5 Постановления Пленума ВС РФ № 56 от 26.12.2017`. With snapshots, it performs a local lookup against your curated JSON files and returns one of:

- `OK_VERIFIED` — paragraph exists and matches.
- `WARN_TEXT_DRIFT` — paragraph exists but text in draft does not match snapshot.
- `NOT_FOUND` — paragraph number absent from snapshot.

## When to create a snapshot

Create a snapshot any time your practice cites a specific Postanovlenie Plenuma repeatedly. Common triggers:

- A new case track involves Plenum citations not yet covered.
- A draft is rejected by `citation_verifier.py` with `NO_SNAPSHOT_AVAILABLE`.
- A Plenum is amended (re-snapshot the new version, archive the old).

## How to create a snapshot

### Option A: Manual (recommended for first-time)

1. Locate the official text on **vsrf.ru** (e.g., https://vsrf.ru/documents/own/26284/).
2. Copy [`_template-pleenum.json`](_template-pleenum.json) to your deployment's `snapshots/` directory.
3. Rename to `N<NNN>-<YYYY>.json`, e.g., `N056-2017.json`.
4. Fill in metadata (`title`, `url_official`, `verified_on`).
5. Iterate through paragraphs (пункты), adding each to `items[]` with full text.
6. For each paragraph, set `applicable_when` (when to use in pleadings) and `common_misuses` (optional but valuable).
7. Run `core/scripts/citation_verifier.py --validate-snapshot snapshots/N056-2017.json` to catch JSON errors.

### Option B: Semi-automatic via `pleenum_collector.py` (planned)

`core/scripts/pleenum_collector.py` (Stage XIII roadmap) will scrape vsrf.ru, segment the text by paragraph, and produce a draft JSON. Manual review is still required for legal accuracy.

Until that lands, use Option A.

## Storage and versioning

- **Naming:** `N<NNN>-<YYYY>.json` (e.g., `N056-2017.json` for № 56 от 2017 г.).
- **Location:** in **your local deployment**, typically `<workspace>/snapshots/`. **Do not commit your filled snapshots to this public pack** — keep them private.
- **Versioning:** semver in `version` field. Bump minor for additions, major for amendments after the Plenum itself is amended.
- **Review:** set `next_review` to `verified_on + 3 months`. Re-check vsrf.ru for amendments at that interval.

## Storage convention summary

| File | Status | Behavior |
|---|---|---|
| `_template-pleenum.json` | Committed (this repo) | Generic template, no real content. Copy to start a new snapshot. |
| `sample-*.json` | Committed (this repo, optional) | Public-domain examples for documentation. |
| `N*.json` | **Not committed** (`.gitignore`) | User snapshots, may contain attorney work-product. Keep local. |
| `*.local.json` | **Not committed** (`.gitignore`) | Per-user variants for testing. |

See [`.gitignore`](.gitignore).

## Integration with `citation_verifier.py`

Citation verifier looks up Plenum citations in this priority order:

1. `<deployment>/snapshots/N<NNN>-<YYYY>.json` — primary.
2. WebFetch to `vsrf.ru` — fallback when snapshot missing (returns `WARN_NEEDS_MANUAL_CHECK`).

Run with explicit snapshot directory:

```bash
python3 core/scripts/citation_verifier.py \
    --snapshots-dir ~/my_lawyer/snapshots \
    --input draft.docx
```

See `core/scripts/citation_verifier.py --help` for full options.

## Best practices

1. **One file per Plenum.** Do not merge multiple Plenums into one file.
2. **Full text or close paraphrase.** Quote-level fidelity matters for `WARN_TEXT_DRIFT` to be meaningful.
3. **Annotate `common_misuses`.** Many junior lawyers misapply Plenum points; this field saves drafting time.
4. **Re-verify quarterly.** Plenums get amended, paragraphs get repealed. Set calendar reminders matching `next_review`.
5. **Never commit private snapshots to public repos.** They may contain attorney work-product or hint at active matters.

## Confidentiality reminder

A snapshot of a public Plenum is itself public information — but the **selection** of which Plenums you snapshot reveals your practice areas. If your firm's `snapshots/` directory contains 12 bankruptcy Plenums and 3 family-law Plenums, that's a leak about your business mix. **Keep your snapshots in a private repository or local-only.**
