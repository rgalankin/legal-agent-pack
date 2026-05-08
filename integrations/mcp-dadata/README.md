<!-- README: no YAML frontmatter (GitHub convention) -->

# `mcp-dadata/` — DaData MCP Integration

> Counterparty verification (ЕГРЮЛ/ЕГРИП), address standardization, and bank-details lookup via DaData.ru.

**Upstream:** [`@metarebalance/dadata-mcp`](https://www.npmjs.com/package/@metarebalance/dadata-mcp) (npm), listed on [MCPMarket](https://mcpmarket.com)
**License:** MIT
**Transport:** stdio (local npm process)

---

## What it is

DaData.ru is a commercial Russian data-quality service that exposes JSON APIs for:

- **ЕГРЮЛ / ЕГРИП lookups** by ИНН, ОГРН, name fragment.
- **Address standardization** to ФИАС / КЛАДР.
- **Bank-details lookup** by БИК / SWIFT.
- **ФИО parsing** (gender, transliteration).

`@metarebalance/dadata-mcp` is an open-source MCP wrapper that exposes these APIs as MCP tools usable by Claude Code and other MCP clients.

DaData offers a **free tier** (10,000 requests/day for most endpoints) that is sufficient for personal legal practice. Paid tiers are available for higher volume.

## Use cases in legal practice

| Scenario | DaData tool | Why it matters |
|---|---|---|
| Verify a counterparty before litigation | `findOrganization(inn)` | Confirm legal name, address, ОГРН, status (active/liquidating) |
| Bankruptcy case research | `findOrganization` + `findFounders` | Check affiliated structures, founders, recent address changes |
| Credit-debt verification | `findBank(bik)` | Confirm correspondent bank details for payment claims |
| Address normalization in pleadings | `cleanAddress(raw)` | Convert "г Москва, ул. Тверская д.1" → ФИАС-standard form |
| ФИО validation in inheritance cases | `cleanName(raw)` | Detect typos, normalize patronymic, confirm gender |

## Use in this pack

DaData MCP is **not currently called by `core/scripts/`** directly. It is intended for **skill-level use cases** where the agent needs to verify facts about external organizations or addresses during drafting.

Example: in `core/skills/draft-legal-document/SKILL.md`, before generating a статья about a counterparty, the agent can call `findOrganization` to confirm legal name and ОГРН to avoid embarrassing typos in pleadings.

If you build skills that handle bankruptcy or arbitration cases, DaData MCP should be one of the first integrations you wire in.

## Why a separate integration?

The pack ships citation verification (`mcp-russian-law/`) as a hard requirement for citation-verifier. DaData is **optional** because:

- Not every legal practice needs counterparty verification.
- Free tier requires registration (gives a personal API key).
- Paid usage is opt-in (bills the user directly, not the pack).

Hence: separate subdirectory, opt-in setup.

## Quick start

See [`setup-guide.md`](setup-guide.md). Setup takes ~10 minutes (most of which is registering on dadata.ru).

## License attribution

`@metarebalance/dadata-mcp` is © its authors, MIT-licensed. The DaData service itself is governed by [DaData's Terms of Service](https://dadata.ru/terms/). This pack only references the public npm package and DaData's public API; no DaData code is bundled here.

## Important: API key handling

- **Never commit** your DaData API key. Use `.env.example` as a template and put real values in your local `.env` (which is `.gitignore`d at the repo level).
- DaData distinguishes "API key" (read-only, rate-limited) from "Secret key" (server-to-server, billing-tied). For most legal-research use cases you only need the **API key**; do not expose the secret in client tools.
- If you accidentally commit a key, rotate it immediately at https://dadata.ru/profile/.
