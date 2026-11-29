# Problems & solutions log (per phase)

A running record of the real snags we hit each phase and how we resolved them — the "what
actually went wrong and what we did about it" that doesn't show up in the commit history.

---

## P1 — Skeleton & read-only tools

- **The MCP Python SDK API had changed, and web search was unreliable.** WebSearch/WebFetch
  gave conflicting, partly-hallucinated answers (`FastMCP` vs `MCPServer`, a wrong version,
  invented dependencies).
  **Solution:** stopped trusting web summaries — `pip install`ed the real package and
  introspected it. Found `mcp` **2.3.0**, where `FastMCP` was renamed to `MCPServer`; confirmed
  the decorator API and `mcp.run("stdio")` directly, then built `server.py` against that.

- **TLS certificate verification failed on the Chinook download.** The macOS python.org
  interpreter ships without a usable CA bundle, so `urllib` raised
  `SSLCertVerificationError`.
  **Solution:** build an SSL context from `certifi`'s CA bundle and add `certifi` as a
  dependency, so `make setup` works on a clean machine.

- **`ruff format` reflowed the Python code blocks inside our Markdown docs**, clobbering
  intended formatting in `PROJECT_A.md` / the brief.
  **Solution:** scoped ruff to Python only (`extend-exclude = ["*.md"]`) and restored the docs.

- **MCP Inspector is a GUI, so it can't be the automated proof.**
  **Solution:** proved the server over stdio with the real MCP *client* in an integration test
  (same protocol the Inspector/Claude Desktop use); left the Inspector as a manual spot-check.

## P1b — Related-work research

- **Needed to claim "differences" honestly without overclaiming, and READMEs weren't enough.**
  **Solution:** shallow-cloned and read the actual **source** of DBHub, Postgres MCP Pro, and
  mcp-sqlite-readonly; built a comparison table with file/line references; only claimed a
  difference when a code citation backed it. Result: SQLite support and a SQLite row cap are
  **not** differences; the audit log, the authorizer, a SQLite statement timeout, and
  AST-level validation **are**.

- **mcp-sqlite-readonly splits statements with a naive `split(';')`.**
  **Solution:** added hostile-query test #40 (`SELECT ';' ; DROP TABLE Album`) — a case that
  beats a naive splitter, which our parser-based "exactly one statement" rule handles.

## P2 — Safety layer

- **sqlglot parses odd inputs in non-obvious ways**, so the validator couldn't be written from
  assumptions (`SAVEPOINT` → `Alias`, `REINDEX` → `Column`, empty string → `[None]`).
  **Solution:** empirically probed sqlglot on every hostile input first, then built the
  validator on the observed AST: root must be `Select`/`Union`/set-op, walk-and-deny write
  node types, deny dangerous functions by name. The odd cases fall out of the root allow-list.

- **The timeout tests wouldn't fire with a plain `SELECT`** — the row cap short-circuits a big
  result before the stopwatch matters.
  **Solution:** used `count(*)` over a 4-way cross join and an endless recursive CTE, which
  force full evaluation, so the progress-handler timeout actually triggers.

- **`elapsed_ms` was `None` on the timeout path**, failing the "timed out promptly" assertion.
  **Solution:** populate `elapsed_ms` in the executor's error branch too.

## P3 — Audit log & hints

- **The brief put the audit write "in the executor's `finally`," but two of the four tools
  don't go through the executor** — and the gate requires *every* tool call to be logged.
  **Solution:** audit at the server (tool boundary) via an `_audit_call` context manager
  wrapping all four tools, so ok/blocked/failed calls all log exactly one row. Recorded the
  deviation in `DECISIONS.md`.

- Minor: ruff `UP017` → switched to the `datetime.UTC` alias.

## P4 — Real client proof

- **Can't operate a desktop GUI (Claude Desktop) or screen-record it from here.**
  **Solution:** proved functionality with the automated stdio integration test (identical MCP
  protocol); deferred the demo GIF/screenshot and the one tool-description tweak to the
  end-of-project capture pass (the punch-list in `VERIFY.md`).

## P5 — Eval harness

- **How to call Claude on the owner's local login without an API key** (the `claude_sdk`
  backend).
  **Solution:** the official `anthropic` SDK with a zero-arg `Anthropic()` client resolves the
  local Claude Code / `ant auth login` credential automatically (confirmed via the claude-api
  reference). No key needed for development or the record run.

- **Sonnet 5 / Opus 4.8 reject non-default `temperature` and thinking config with a 400.**
  **Solution:** the Claude backend omits `temperature` and sets `thinking: disabled`.

- **A multi-turn tool loop needs the assistant's `tool_use` ids to match the following
  `tool_result` ids**, but the neutral `LLMResult` had abstracted the id away — and leaving
  thinking on would also require echoing thinking blocks back unchanged.
  **Solution:** thread the real `tool_use` id through the neutral `ToolCall`, and disable
  thinking to avoid the thinking-block replay requirement. Replay stays deterministic because
  the recorded responses (with their ids) are replayed in the same order, producing identical
  cache keys.

- **The chosen Spider mirror (`xlangai/spider`) ships questions only — no database files**, so
  gold results couldn't be computed (you can't run SQL without the database).
  **Solution:** a two-source plan — questions + gold SQL from `xlangai/spider`, and the SQLite
  databases per-file from `premai-io/spider` (fetch only the ones the slice uses; no 1 GB Drive
  zip). Recorded in `DECISIONS.md` / `DATA_SOURCES.md`.

- **The `claude_sdk` backend first used the raw `anthropic` API SDK, which demanded an API
  key** — but the owner (like Offroute / reddit-outreach) uses the **Claude Code subscription,
  no API keys**.
  **Solution:** switched the Claude path to the **Claude Agent SDK** (`claude-agent-sdk`), which
  runs on the local Claude Code login. Because that SDK runs its own loop (it won't hand a tool
  call back for us to execute), the Claude path is **per-question** — the Agent SDK drives the
  MCP server directly — while Gemini stays on our per-turn loop. Both score identically.

- **Gemini free tier = 20 `generate_content` requests/day/model** — far below the ~100–150 an
  agentic 50-question eval needs, so the full baseline can't be recorded on the free tier in a
  day. **Solution:** documented the limit; the baseline is recorded on the Claude subscription
  (Sonnet) instead, with Gemini kept as the deployed backend + a smaller comparison.

- **Gemini model/compat churn:** `gemini-2.5-flash` is retired for new keys (404); Gemini 3.x
  requires echoing a `thought_signature` back on `functionCall` parts (400 without it); and the
  endpoint throws transient 503/429.
  **Solution:** pin `gemini-3.5-flash`, thread the `thought_signature` through the neutral
  `ToolCall`, and add exponential-backoff retry for 429/503.

- **The leak detector false-positived when the model wrote the same SQL as the gold** (the
  model being *correct* looked like a leak).
  **Solution:** scope the leak check to content we *author* (system prompt + question), not the
  model's own tool calls or the results derived from them.

- **Four hard `flight_2` questions had an empty gold result, so they could never match.** The
  Spider-mirror's `flight_2` database stores airport codes with trailing spaces, so the gold
  SQL's exact-match join (`AirportCode = SourceAirport`) returns nothing; the model noticed the
  padding, used `TRIM(...)`, and got real rows — scored as a *miss* against an empty gold (it
  was arguably more correct than the gold).
  **Solution:** treat empty-gold questions as **unscorable** and exclude them from accuracy
  (reported as `excluded_unscorable` in the metrics); re-scored for free via replay, no
  re-record. The honest tune baseline is over the 26 scorable questions (holdout has none).
  A future `build_slice` could also skip empty-gold at selection time.

## P6 — Experiments & comparison

- **The `make eval` target passed an experiment config where a server config was expected.**
  Experiment descriptors (`eval/configs/*.yaml`) hold `{name, server_config, env}` and are
  selected with `--experiment`; `--config` expects a *server* config. Passing the former as the
  latter would misparse.
  **Solution:** `make eval` now runs the key-free replay gate
  (`run_eval --split tune --mode replay --gate`), which is what we actually want to reproduce.

- **`compare.py` raised `KeyError: 'questions'`** because older run metadata used `questions`
  while newer runs report `scored`.
  **Solution:** read `m.get('scored', m.get('questions'))` so both shapes format.

- **Experiments on the Claude path would have replayed the baseline.** The Agent SDK runs the
  whole tool loop, so its cache keys on the question and system prompt only; a server-only
  change (sample rows, hints) produced the same key.
  **Solution:** add a fingerprint of the server-side settings (tool descriptions hash, limits,
  hints) to the key, and re-key the 30 committed cache files so the baseline replays exactly.

- **Most "misses" were right answers graded on the wrong query.** The harness grades the last
  successful `run_query`, but the model often ended on an exploratory query (extra count
  columns, top-5 to check ties) and answered correctly in prose.
  **Solution:** prompt experiments. `answer_shape` (only asked-for columns, one row for "the
  most") moved tune accuracy 42.3% → 46.2%; `final_query` (also: end with one query that returns
  exactly the answer) moved it to 65.4%. Holdout confirmation pending.

- **Claude input tokens showed ~8 per question.** The Agent SDK reports prompt-cache reads and
  writes separately from fresh input tokens.
  **Solution:** sum all three; runs recorded after the fix report the real prompt size.

## P7 — API & dashboard

- **CORS origins come from the environment, not code.** Hard-coding origins would break the
  self-hosted deploy.
  **Solution:** added `ALLOWED_ORIGINS` to `Settings` (comma-separated) and wired it into the
  FastAPI CORS middleware. Empty first meant "allow all"; hardening finding H4 changed it to
  deny all cross-origin requests unless origins are listed (`docs/HARDENING.md`).

- **SSE streaming dies behind a default nginx proxy.** nginx buffers proxied responses, so the
  `/api/ask` event stream arrives all at once (or times out) instead of token-by-token.
  **Solution:** the reference `deploy/nginx.conf` sets `proxy_buffering off` and a long
  `proxy_read_timeout` on the `/api/` location.

- **`NEXT_PUBLIC_API_URL` is baked in at build time.** The dashboard can't learn the API host at
  runtime, so a wrong value means every fetch hits the wrong origin.
  **Solution:** documented it in `web/.env.example` and the deploy guide — set it before
  `npm run build`, and rebuild if the public host changes.

- **`eval/results/` is gitignored, so a fresh deploy had an empty Eval page.**
  **Solution:** force-committed one canonical run (`eval/results/baseline-tune/`) so the
  dashboard ships with real data; further runs stay ignored.

## Production smoke test (bring-your-own-key path)

- **A failed Anthropic call surfaced as a Gemini error.** With no Anthropic credit and no Gemini
  key, the fallback tried Gemini anyway and the user-facing failure was the Gemini client's
  "No API key was provided", hiding the real cause.
  **Solution:** fall back only when `GEMINI_API_KEY` is set; otherwise, or if Gemini fails too,
  raise the original Anthropic error (Gemini's failure is attached as a note) and log which
  happened.

- **The Gemini fallback had never worked.** It passed the Claude model name to Gemini, which
  returned 404. The unit test used a fake Gemini that ignored the model, so it never showed.
  **Solution:** the fallback asks Gemini for its own default model, and the test now asserts it.

