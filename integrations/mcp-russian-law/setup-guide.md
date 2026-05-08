<!-- Setup guide: no YAML frontmatter (GitHub convention) -->

# Setup Guide — Russian-Law-MCP

Two installation modes:

- **Hosted** (~2 minutes) — connect to the official Fly.io endpoint. Recommended for most users.
- **Self-host** (~1 hour) — run the server locally via Docker. Recommended for offline work or compliance-sensitive deployments.

---

## Option A: Hosted setup (~2 min)

### 1. Locate your MCP config

Claude Code reads MCP servers from `~/.mcp.json` (or per-project `.mcp.json`). Create the file if it does not exist:

```bash
test -f ~/.mcp.json || echo '{"mcpServers": {}}' > ~/.mcp.json
```

### 2. Merge the config fragment

Copy the contents of [`mcp-config.json`](mcp-config.json) into `~/.mcp.json`. If you already have other MCP servers, merge under the `mcpServers` key:

```json
{
  "mcpServers": {
    "russian-law": {
      "type": "http",
      "url": "https://russian-law-mcp.fly.dev/mcp"
    }
  }
}
```

### 3. Restart Claude Code

```bash
# In Claude Code:
/mcp
```

You should see `russian-law` listed as connected. If not, check `claude --mcp-debug`.

### 4. Smoke test

In a Claude Code session, ask:

> Validate citation: ст. 333 ГК РФ

Expected response (via `validate_citation` tool):

```
OK_VERIFIED — Гражданский кодекс РФ, статья 333 «Уменьшение неустойки», в силе.
```

If you get this, the integration works. Now try a known-repealed norm:

> Check currency: ст. 333 ч. 2 ГПК РФ as of 2026-01-01

Expected:

```
WARN_REPEALED — часть 2 утратила силу с 01.01.2026 (ФЗ-...).
```

---

## Option B: Self-host setup (~1 hour)

Use this if you need offline operation, custom indexing, or compliance with data-residency rules.

### Prerequisites

- Docker Engine ≥ 20.10
- Docker Compose ≥ 2.x
- ~5 GB disk for the indexed corpus
- ~2 GB RAM

### 1. Clone the upstream repo

```bash
git clone https://github.com/ansvar-systems/russian-law-mcp.git
cd russian-law-mcp
```

### 2. Build and start

```bash
docker compose up -d --build
```

First run downloads and indexes the pravo.gov.ru corpus (~30 minutes depending on bandwidth).

### 3. Verify the server

```bash
curl -sf http://localhost:3000/healthz
# expected: {"status":"ok","laws_indexed":12369,"articles_indexed":77647}
```

### 4. Update `~/.mcp.json` to point to local

```json
{
  "mcpServers": {
    "russian-law": {
      "type": "http",
      "url": "http://localhost:3000/mcp"
    }
  }
}
```

### 5. Restart Claude Code, run smoke test

Same as Option A step 4.

---

## Failover with `core/scripts/citation_verifier.py`

`legal-agent-pack` ships a citation verifier (`core/scripts/citation_verifier.py`) with **automatic failover**:

1. **Primary lookup:** Russian-Law-MCP (`validate_citation`, `check_currency`).
2. **Fallback for Plenums:** local Pleenum Snapshots in `<your-deployment>/snapshots/`.
3. **Last resort:** WebFetch to pravo.gov.ru (manual confirmation required).

If the hosted endpoint is unreachable, the verifier returns `WARN_OFFLINE` and recommends the user re-run when network is available. The script itself does not crash.

To configure the failover chain, see `core/scripts/citation_verifier.py --help`:

```bash
python3 core/scripts/citation_verifier.py --help
```

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `russian-law` not in `/mcp` list | Config not loaded | Check `~/.mcp.json` syntax with `jq . ~/.mcp.json` |
| `OK_VERIFIED` always returns for non-existent articles | Wrong endpoint URL | Verify `url` field is `https://russian-law-mcp.fly.dev/mcp` |
| `NOT_FOUND` for ст. 213.4 ГК РФ | Known limitation (decimal articles) | Use `core/scripts/citation_verifier.py` dual-lookup |
| `Timeout` on `validate_citation` | Hosted endpoint down | Switch to self-host (Option B) or wait + retry |
| Decimal-letter articles (ст. 333.36 НК) `NOT_FOUND` | Same indexing gap | Manual confirmation via WebFetch to pravo.gov.ru |

---

## Upgrade path

The hosted endpoint upgrades automatically. For self-host:

```bash
cd russian-law-mcp
git pull
docker compose down
docker compose up -d --build
```

Re-indexing happens on first start after upgrade.
