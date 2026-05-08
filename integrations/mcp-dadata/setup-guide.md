<!-- Setup guide: no YAML frontmatter (GitHub convention) -->

# Setup Guide — DaData MCP

Steps:

1. Register a DaData account, get API keys (~5 min).
2. Add the MCP entry to your Claude Code config (~2 min).
3. Wire env vars (~1 min).
4. Smoke test (~1 min).

---

## 1. Get DaData API keys

1. Go to **https://dadata.ru/api/**.
2. Click **"Получить ключ"** (Get key) → register with email or Yandex/Google ID.
3. After registration, navigate to **Profile → API keys** (https://dadata.ru/profile/).
4. Copy two values:
   - **API-ключ** (e.g., `abcd1234ef5678...`).
   - **Secret-ключ** (only required for write/billing endpoints; can skip for pure lookups).
5. Note your **free quota**: 10,000 requests/day for most endpoints. Sufficient for personal practice.

> **Privacy note:** DaData logs all queries on its servers. Avoid sending client-confidential PII unless your DaData plan includes the appropriate confidentiality terms.

---

## 2. Install the MCP package

The package runs via `npx`, so no global install is needed. To pre-cache it (optional):

```bash
npx -y @metarebalance/dadata-mcp --version
```

Expected output: a version string (e.g., `1.x.x`). If `npx` cannot find the package, ensure your Node.js is ≥ 20:

```bash
node --version
# v20.x.x or higher
```

---

## 3. Add MCP server to Claude Code

### 3.1 Locate `~/.mcp.json`

```bash
test -f ~/.mcp.json || echo '{"mcpServers": {}}' > ~/.mcp.json
```

### 3.2 Merge the config from [`mcp-config.json`](mcp-config.json)

Add this entry under `mcpServers`:

```json
{
  "mcpServers": {
    "dadata": {
      "command": "npx",
      "args": ["-y", "@metarebalance/dadata-mcp"],
      "env": {
        "DADATA_API_KEY": "${DADATA_API_KEY}",
        "DADATA_SECRET_KEY": "${DADATA_SECRET_KEY}"
      }
    }
  }
}
```

The `${DADATA_API_KEY}` syntax expands from your shell environment.

### 3.3 Set environment variables

Copy [`.env.example`](.env.example) to your local `.env`:

```bash
cp integrations/mcp-dadata/.env.example ~/.env.dadata
# edit ~/.env.dadata, fill in real keys
```

Source it before launching Claude Code:

```bash
set -a && source ~/.env.dadata && set +a
claude
```

Or add the variables to your shell profile (`~/.zshrc` / `~/.bashrc`) if you use DaData regularly. **Do not commit the populated file.**

---

## 4. Smoke test

In a Claude Code session:

> Look up the organization with ИНН 7707083893.

Expected: the agent calls the DaData MCP tool and returns:

```
ОАО «Сбербанк России»
ОГРН: 1027700132195
Адрес: 117997, г. Москва, ул. Вавилова, 19
Статус: ДЕЙСТВУЮЩЕЕ
```

(ИНН 7707083893 is Sberbank — public information, safe for testing.)

If you get a `401 Unauthorized` error, verify `DADATA_API_KEY` is set in the environment Claude Code inherits. Restart Claude Code after changing env vars.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `dadata` not in `/mcp` list | Config not loaded | Check `~/.mcp.json` syntax with `jq . ~/.mcp.json` |
| `401 Unauthorized` | API key empty or wrong | `echo $DADATA_API_KEY` should be non-empty before `claude` starts |
| `429 Too Many Requests` | Free tier quota exhausted | Upgrade plan or wait for daily reset (00:00 МСК) |
| `npx: command not found` | Node.js missing | Install Node.js ≥ 20 |
| `Cannot find package` | First-time `npx` install blocked by network | Run `npx -y @metarebalance/dadata-mcp --version` once with internet access |

---

## Use from skills

Once configured, any `core/skills/` skill can request DaData lookups by simply asking the agent (e.g., "verify counterparty by ИНН"). The agent will choose the appropriate tool. Skill authors can be explicit by referencing `dadata` in their skill's `tools:` frontmatter list.

---

## Cost considerations

- Free tier: 10K req/day, no credit card required.
- Paid tiers: 50K–10M req/day, see https://dadata.ru/api/.
- Most legal practices stay within free tier easily.
- Monitor usage at https://dadata.ru/profile/usage/.

---

## Security checklist

- [ ] `.env` files containing real keys are `.gitignore`d.
- [ ] Repo grep returns 0 matches for your real `DADATA_API_KEY` value.
- [ ] If you ever paste a key into a commit message or PR, rotate it immediately at https://dadata.ru/profile/.
- [ ] Use the read-only **API key** for skills; reserve the **Secret key** for server-to-server batch jobs only.
