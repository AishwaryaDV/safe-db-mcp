# Verification checklist (for us)

> How we see and verify each phase is actually done. Internal working doc — one phase = one
> PR, sequential, no next phase until the current gate is fully green. Full spec lives in
> [`PROJECT_A.md`](./PROJECT_A.md).

---

## P1 — Skeleton & read-only tools
**See it:** run the server, open MCP Inspector (`npx @modelcontextprotocol/inspector safedb-mcp --config config.yaml`). It lists the four tools, the `schema://{database}` resource and the `analyst` prompt. Call `list_databases` → `chinook` + table count. Call `describe_schema` on `chinook` → tables, columns, keys, 3 sample rows; with `sample_rows=0` the samples vanish.
**Verify (gate):**
- [x] `make setup` works on a clean machine (fresh clone, 2026-11-28; needs Python 3.11+, `make setup PYTHON=python3.11` where `python3` is older)
- [ ] Inspector lists 4 tools + resource + prompt — covered by the stdio integration test; manual Inspector check pending
- [x] `list_databases` / `describe_schema` correct for Chinook, with and without samples
- [x] Integration test starts the server over stdio with the MCP client and calls each tool — green

## P1b — Related-work research (with owner)
**See it:** read `docs/related-work.md` — a table of concrete safety checks and who enforces each.
**Verify (gate):**
- [x] Code + docs of DBHub, Postgres MCP Pro, mcp-sqlite-readonly opened; each check in plain words with its file
- [x] SQLite support recorded from docs (SQLite is NOT a claimed difference)
- [x] Gaps → new test or a one-line "doesn't apply"; count updated to "32 plus N"; README Related-work drafted

## P2 — Safety layer
**See it:** in Inspector, `DROP TABLE Album` → `{ok:false, error_type:"blocked"}` (not a crash, not a dropped table). A 4-way cross join → `timeout` in a few seconds. `make test` shows all 32 attack cases go red → green.
**Verify (gate):**
- [x] All 32 safety tests pass; authorizer-only test passes (40 with the related-work additions)
- [x] Data file checksums identical before/after the suite (asserted by a test)
- [x] Coverage of `safety.py` + `executor.py` ≥ 90% (96%, 2026-11-28)

## P3 — Audit log & hints
**See it:** run a good query, a blocked query, and a typo (`SELECT Nme FROM Artist`). Typo returns a hint naming `Name`. Open `audit.sqlite` → one row per call incl. the blocked one, with status/reason/timing. `HINTS=off` → error has `message` only.
**Verify (gate):**
- [x] Test asserts an audit row for every call, including blocked ones
- [x] Hint tests #28–30 pass; `HINTS=off` returns message only

## P4 — Real client proof
**See it:** add the server to Claude Desktop / Cursor and ask plain-English Chinook questions; watch it call `describe_schema`, write SQL, answer. Screenshot + GIF are the artifacts.
**Verify (gate):**
- [x] Five Chinook questions answered through a real client (Claude Code; `docs/CLIENT_TEST.md`)
- [ ] GIF recorded and saved in the repo
- [x] Tool descriptions revised once (v2, then v3; `tool_descriptions.py`)
**Owner:** Claude Desktop or Cursor installed; Claude login active.

## P5 — Eval harness
**See it:** `python -m eval.build_slice` writes `slice.jsonl` (gold hidden). `python -m eval.run_eval --split tune --mode record` streams through questions. `eval/results/<run_id>/run.json` shows accuracy/latency/tokens. `--mode replay` reproduces the exact numbers with no key.
**Verify (gate):**
- [x] 50 questions with gold results; leak test passes
- [x] `record` saves; `replay` reproduces metrics exactly
- [ ] Baseline committed; CI regression gate green (fails on >3-pt drop or cache miss) — gate green locally on a fresh clone; CI on `main` turns green once `agent/safe_db` is merged
**Owner:** one free LLM backend for the record run (decided at P5 start).

## P6 — Experiments
**See it:** `python -m eval.compare` → side-by-side table with accuracy delta for each experiment. Ambiguity transcripts show ask-vs-guess.
**Verify (gate):**
- [x] Both experiments on tune; comparison table generated from `run.json`
- [x] Ambiguity set run; owner scores in `ambiguity_scores.csv`; script reports counts (10/10 good, 2026-11-28)
- [x] Final settings chosen; one holdout run recorded (never tuned on)

## P7 — Dashboard, deploy, docs
**See it:** open the live URL. `/audit` = query log with filters, blocked rows marked. `/eval` = metric cards + per-question drilldown (model attempts next to gold). `/try` = ask a question, watch it stream; hit the cap → friendly 429 with cached examples.
**Verify (gate):**
- [ ] Three pages work against the deployed API; daily caps verified by a test (429 path)
- [x] README meets the standard (hostile-query table, five written-up failures, Related-work section)
- [ ] Live link + demo GIF in the README
**Deploy:** self-hosted on the owner's server (Ubuntu + nginx), frontend and backend, like the other fullstack projects — not free hosts. See `DECISIONS.md`.

---

## Deferred to the final capture/deploy pass (owner-in-the-loop)

Code and automated tests for every phase are built straight through; these human-only tasks
are batched at the end:

- [ ] P4 — record the Claude Desktop demo GIF/screenshot; revise `tool_descriptions.py` once
      based on anything the model fumbled.
- [x] P5 — provide an LLM backend for the one-time eval `record` run (likely the local
      `claude_sdk` login; else a `GEMINI_API_KEY`), then commit the baseline cache + metrics.
- [x] P6 — score the 10 ambiguity answers (good/bad) in `ambiguity_scores.csv`.
- [ ] P7 — deploy frontend + backend to the owner's server; capture the final demo GIF and
      add the live link to the README.
