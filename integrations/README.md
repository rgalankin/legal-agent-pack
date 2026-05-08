<!-- README: no YAML frontmatter (GitHub convention) -->

# `integrations/` — Extension Layer

> Optional integrations with external services. Each integration is self-contained: copy the subdirectory you need, follow `setup-guide.md`, ignore the rest.

**Status:** `0.1.0` (PR-7 of Stage XII — Public Pack).
**Scope:** MCP servers, snapshot templates, and future API connectors used by `core/skills/` and `core/scripts/`.

---

## What is `integrations/`?

`integrations/` is the **extension layer** of `legal-agent-pack`. Where `core/` ships universal identity templates and skills, `integrations/` provides **opt-in connectors** to external services that augment legal research, citation verification, and counterparty validation.

Integrations are **not required** for the pack to function. The `core/` skills work with any LLM out of the box. Integrations enhance specific workflows (e.g., citation validation gains live coverage of 12K+ federal laws when `mcp-russian-law` is configured).

## Currently included

| Integration | Type | Purpose | License |
|---|---|---|---|
| **`mcp-russian-law/`** | MCP server (HTTP) | Live validation of citations against pravo.gov.ru (12,369 laws, 77,647 articles) | Apache 2.0 (Ansvar Systems SE) |
| **`mcp-dadata/`** | MCP server (npm) | ЕГРЮЛ/ЕГРИП lookups, address validation for counterparty checks | MIT (`@metarebalance/dadata-mcp`) |
| **`snapshots/`** | JSON template | Pleenum Resolution snapshots (manual reference DB for citation-verifier) | MIT (this repo) |

## Future integrations (TBD)

The following are tracked for future PRs once stable public APIs become available:

- **Casebook API** — federated search across судебных решений (если откроют публичный API).
- **Garant API** — fallback для citation-verifier при недоступности pravo.gov.ru.
- **FSSP API** — статус исполнительных производств (требует SLA-согласования).
- **Сourt-portal scrapers** — `mos-gorsud.ru`, `sudrf.ru` (через Playwright MCP, в `core/skills/`).

## How to use

Each subdirectory has its own `README.md` and `setup-guide.md`. Recommended workflow:

1. Read this overview, decide which integrations you need.
2. `cd integrations/<integration>/`.
3. Follow `setup-guide.md` (typically: copy `mcp-config.json` into `~/.mcp.json`, set env vars, run smoke test).
4. Reference the integration from your skill or script (examples in each `README.md`).

## Configuration model

All MCP integrations use Claude Code's standard `~/.mcp.json` configuration. The `mcp-config.json` files in each subdirectory are **fragments** — copy the relevant `mcpServers` entries into your global config.

Environment variables (API keys, secrets) are loaded from `~/.env` or per-integration `.env` files. **Never commit real keys** — use the provided `.env.example` files as templates.

## Compatibility

- **Claude Code:** ≥ 1.0 (MCP HTTP and stdio transports).
- **Python:** ≥ 3.11 (for snapshot tooling integration with `core/scripts/`).
- **Node.js:** ≥ 20 (for npm-based MCP servers like DaData).

## Security notes

- API keys go in `.env` files, never in `mcp-config.json`.
- Hosted MCP endpoints (`russian-law-mcp.fly.dev`) send query strings over HTTPS — do not include client-identifying data in queries.
- DaData lookups are billable; keep an eye on quota in production deployments.

## Contributing a new integration

To propose a new integration:

1. Open an issue describing the service, license, and use case in `core/skills/`.
2. Submit a PR adding `integrations/<service>/` with `README.md`, `setup-guide.md`, and `mcp-config.json` (or equivalent).
3. Update this `README.md` table.
4. PR ≤ 500 lines preferred; split larger integrations into multiple PRs.

## License

[MIT](../LICENSE) for files in this repo. Each integrated service retains its own license (see per-integration `README.md`).
