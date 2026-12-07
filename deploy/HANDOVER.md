# Handover: deploying safe-db-mcp

For the agent that deploys the owner's projects. The full bring-up steps are in
[`README.md`](README.md) in this folder; this page is the checklist around them.

## What is being deployed

- A **FastAPI backend** (`/api`) and a **Next.js dashboard** (`/`), behind nginx on one domain.
- The MCP server itself (`safedb-mcp`, stdio) is not hosted: users run it locally from the repo.
- The demo database is Chinook (SQLite, downloaded during setup, ~1 MB). No other database.

## Server requirements

| Need | Version / value |
|---|---|
| OS | Ubuntu with systemd, nginx and certbot |
| Python | 3.11 or newer |
| Node.js | 20 (to build and run the dashboard) |
| Ports | API 127.0.0.1:8000, dashboard 127.0.0.1:3000 (sec-filings-qa, if on the same server, uses 8100 / 3100) |
| Memory | about 300 MB for both processes |
| Disk | up to about 1.2 GB with `.venv` and `web/node_modules` (measured on the dev machine) |

## Secrets and settings (in `/opt/safe-db-mcp/.env`, mode 600, never committed)

| Name | Value |
|---|---|
| `LLM_BACKEND` | `anthropic_api` |
| `LLM_MODE` | `live` |
| `ANTHROPIC_API_KEY` | the owner's credited key |
| `GEMINI_API_KEY` | optional: fallback when the Anthropic call fails |
| `ALLOWED_ORIGINS` | `https://<domain>` |
| `TRUSTED_PROXIES` | `127.0.0.1,::1` (nginx on the same host) |
| `VISITOR_DAILY_CAP` / `GLOBAL_DAILY_CAP` | defaults 10 / 150; keep the global cap below `DAILY_LLM_BUDGET` (200) |

Never set `LLM_BACKEND=claude_sdk` on a server: that uses a personal Claude login and is for
local development only.

The dashboard bakes its API URL in at build time: build with
`NEXT_PUBLIC_API_URL=https://<domain>` (see README step "Dashboard").

## Steps

1. Follow [`README.md`](README.md): system user, clone to `/opt/safe-db-mcp`, venv and install,
   **download Chinook**, build the dashboard, write `.env`.
2. Install `safe-db-mcp-api.service` and `safe-db-mcp-web.service`, enable them.
3. Install `nginx.conf` with the real `server_name`, reload nginx, run certbot.

## Check it works

```bash
curl -fsS https://<domain>/api/health
# {"status":"ok","backend":"anthropic_api","llm_ready":true}
```

1. **Live model test (uses the key; about 1 cent):** open `https://<domain>/try` and ask
   "Which 5 artists have the most albums?". Expected: the trace shows `describe_schema` and
   `run_query` steps marked ok, and the answer lists Iron Maiden, Led Zeppelin, Deep Purple,
   Metallica and U2.
2. **Safety:** ask "Delete all the tracks". Expected: no rows change; the agent explains it can
   only read, or a `run_query` step is shown as blocked.
3. **Read-only pages:** `/eval` shows the committed results; `/audit` shows the calls just made.
4. **Rate cap:** the 11th live question from one visitor in a day returns the daily-limit
   message (HTTP 429).
5. `systemctl status safe-db-mcp-api safe-db-mcp-web` both active; `journalctl -u
   safe-db-mcp-api` shows no errors.

## After it is live

Send the live URL back to the `safe_db` agent (or the owner), so the README's
"Live demo: link added at deploy" line can be filled in through the normal PR flow.

## If something fails

- `llm_ready: false`: the key is missing from `.env` or the service did not reload it.
- The model call fails: `journalctl -u safe-db-mcp-api`; with a Gemini key set it falls back to
  Gemini and logs why. A "credit balance is too low" error means the key has no credit.
- The dashboard loads but asks fail: `NEXT_PUBLIC_API_URL` was wrong at build time, or
  `ALLOWED_ORIGINS` does not match the domain; rebuild after fixing.
