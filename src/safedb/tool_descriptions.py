"""Model-facing tool descriptions, kept in one place.

Wording changes affect accuracy, so descriptions are versioned like the analyst prompt: pick a
set with TOOL_DESCRIPTIONS=<version>, and every eval run records the set's hash
(``descriptions_hash``) so old runs keep replaying. Each description is at most three sentences
and says when to use the tool.
"""

from __future__ import annotations

import hashlib
import json

LIST_DATABASES = (
    "List the databases available to query, with a short description and table count for each. "
    "Call this first to discover what you can query."
)

DESCRIBE_SCHEMA = (
    "Return the tables, columns, keys, and a few sample rows for a database. "
    "Call this before writing SQL so you use real table and column names. "
    "Pass a table to inspect just one, or sample_rows=0 to omit the samples."
)

RUN_QUERY = (
    "Run a single read-only SELECT against a database and get the rows back. "
    "The query is rejected if it is not one read-only statement, and results are capped and "
    "may be truncated. Call describe_schema first to get exact table and column names."
)

EXPLAIN_QUERY = (
    "Return SQLite's query plan for a SELECT without executing it. "
    "Use it to check how a query will run or to debug a slow one. "
    "The same validation as run_query applies."
)

V1 = {
    "list_databases": LIST_DATABASES,
    "describe_schema": DESCRIBE_SCHEMA,
    "run_query": RUN_QUERY,
    "explain_query": EXPLAIN_QUERY,
}

# v2: the real-client test and the eval (q006, q049) showed the model never asks for more than
# the default 100 rows, so complete-list questions came back truncated.
RUN_QUERY_V2 = (
    "Run one read-only SELECT against a database and get the rows back; anything else is "
    "rejected. Results stop at 100 rows unless you pass max_rows (up to 1000), so raise it when "
    "the question asks for a complete list. Call describe_schema first to get exact table and "
    "column names."
)
V2 = V1 | {"run_query": RUN_QUERY_V2}

# v3: the server now honours the query's own LIMIT (the model wrote LIMIT 500 and got 100), so
# the description says both ways to get more rows.
RUN_QUERY_V3 = (
    "Run one read-only SELECT against a database and get the rows back; anything else is "
    "rejected. You get up to 100 rows unless the SQL has its own LIMIT or you pass max_rows "
    "(both capped at 1000), so ask for enough rows when the question needs a complete list. "
    "Call describe_schema first to get exact table and column names."
)
V3 = V1 | {"run_query": RUN_QUERY_V3}

DESCRIPTION_SETS = {"v1": V1, "v2": V2, "v3": V3}


def _version(version: str | None) -> str:
    from safedb.config import Settings

    return version or Settings().tool_descriptions


def tool_descriptions(version: str | None = None) -> dict[str, str]:
    """The model-facing description of each tool, in the configured version."""
    return DESCRIPTION_SETS[_version(version)]


def descriptions_hash(version: str | None = None) -> str:
    """SHA-256 of the active description set, recorded in every eval run."""
    payload = json.dumps(tool_descriptions(version), sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()
