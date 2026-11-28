"""Scoring: compare a result to the gold answer, compute metrics, detect gold leaks.

The result-comparison rule (also documented in the README): convert each row to a tuple, round
floats to 4 decimals, treat NULL as None, compare the two result sets as multisets of tuples,
ignore column names and column order (the same number of columns is required), and compare row
order only when ``order_matters`` is true. Allowing columns in any order follows the official
Spider test-suite evaluation (``result_eq`` in taoyds/test-suite-sql-eval).

    python -m eval.score --run <run_id>            # print metrics for a saved run
    python -m eval.score --run <run_id> --write    # re-score it in place from its stored rows
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "eval" / "results"


def _normalize_cell(value: Any) -> Any:
    return round(value, 4) if isinstance(value, float) else value


def _as_tuples(rows: list[list[Any]] | None) -> list[tuple[Any, ...]]:
    return [tuple(_normalize_cell(v) for v in row) for row in (rows or [])]


def _rows_equal(a: list[tuple[Any, ...]], g: list[tuple[Any, ...]], order_matters: bool) -> bool:
    return a == g if order_matters else Counter(a) == Counter(g)


def _column_orders(a: list[tuple[Any, ...]], g: list[tuple[Any, ...]]) -> list[tuple[int, ...]]:
    """Orderings of ``a``'s columns worth trying against ``g``: each gold column may only take a
    predicted column holding the same multiset of values, and each column is used once."""
    width = len(g[0])
    a_cols = [Counter(row[i] for row in a) for i in range(width)]
    g_cols = [Counter(row[j] for row in g) for j in range(width)]
    candidates = [[i for i in range(width) if a_cols[i] == g_cols[j]] for j in range(width)]
    return [p for p in product(*candidates) if len(set(p)) == width]


def result_matches(
    actual: list[list[Any]] | None, gold: list[list[Any]] | None, order_matters: bool
) -> bool:
    """Compare the model's result to the gold result under the documented rule."""
    a = _as_tuples(actual)
    g = _as_tuples(gold)
    if _rows_equal(a, g, order_matters):
        return True
    if not a or not g or len(a) != len(g) or len(a[0]) != len(g[0]):
        return False
    return any(
        _rows_equal([tuple(row[i] for i in order) for row in a], g, order_matters)
        for order in _column_orders(a, g)
    )


def find_leak(messages: Any, gold_sql: str, gold_result: list[list[Any]]) -> str | None:
    """Return a reason string if the gold SQL or gold result appears in the model request.

    Checks the distinctive gold SQL and the exact serialized gold-result array (individual
    values are not checked, to avoid false positives on numbers the model legitimately derives).
    """
    text = json.dumps(messages, default=str)
    if gold_sql and gold_sql in text:
        return "gold_sql present in request"
    if gold_result and json.dumps(gold_result) in text:
        return "gold_result present in request"
    return None


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def compute_metrics(
    records: list[dict[str, Any]], disputed: set[str] | None = None
) -> dict[str, Any]:
    """Headline metrics from per-question records (see the eval harness spec).

    ``execution_accuracy`` is the strict score over every scorable question. The audited score
    also leaves out questions whose gold answer ``eval.gold_audit`` shows to be wrong; it is
    reported next to the strict score, never instead of it.
    """
    if disputed is None:
        from eval.gold_audit import load_disputed

        disputed = load_disputed()
    n = len(records)
    if n == 0:
        return {"questions": 0}

    # A question whose gold_result is empty is unscorable (here: a Spider-mirror whitespace
    # quirk makes the gold join return nothing), so it is excluded from accuracy.
    scorable = [r for r in records if r.get("scorable", True)]
    denom = len(scorable) or 1

    matches = sum(1 for r in scorable if r["match"])
    first_try = sum(1 for r in scorable if r["first_try_valid"])
    failed_first = [r for r in scorable if not r["first_try_valid"]]
    recovered = sum(1 for r in failed_first if r["match"])

    run_query_attempts = sum(
        1 for r in records for step in r["steps"] if step["tool"] == "run_query"
    )
    blocked = sum(r["blocked_count"] for r in records)

    tool_calls = [r["tool_calls"] for r in records]
    latencies = [r["latency_ms"] for r in records]

    audited = [r for r in scorable if r.get("id") not in disputed]
    audited_matches = sum(1 for r in audited if r["match"])

    by_difficulty: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in scorable:
        by_difficulty[r.get("difficulty", "unknown")].append(r)

    return {
        "questions": n,
        "scored": len(scorable),
        "excluded_unscorable": n - len(scorable),
        "execution_accuracy": round(matches / denom, 4),
        "audited_scored": len(audited),
        "audited_execution_accuracy": round(audited_matches / (len(audited) or 1), 4),
        "first_try_valid_rate": round(first_try / denom, 4),
        "recovery_rate": round(recovered / len(failed_first), 4) if failed_first else 0.0,
        "blocked_query_rate": round(blocked / run_query_attempts, 4) if run_query_attempts else 0.0,
        "tool_calls_mean": round(_mean(tool_calls), 2),
        "tool_calls_p95": round(_percentile(tool_calls, 95), 2),
        "latency_ms_mean": round(_mean(latencies), 1),
        "latency_ms_p95": round(_percentile(latencies, 95), 1),
        "tokens_in_mean": round(_mean([r["tokens_in"] for r in records]), 1),
        "tokens_out_mean": round(_mean([r["tokens_out"] for r in records]), 1),
        "accuracy_by_difficulty": {
            d: round(sum(1 for r in rs if r["match"]) / len(rs), 4)
            for d, rs in sorted(by_difficulty.items())
        },
    }


def load_records(run_id: str) -> list[dict[str, Any]]:
    path = RESULTS_DIR / run_id / "questions.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


SLICE_PATH = REPO_ROOT / "eval" / "questions" / "slice.jsonl"


def rescore(records: list[dict[str, Any]], gold: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Recompute ``match`` and ``recovered`` from each record's stored ``final_rows``."""
    out = []
    for r in records:
        if "final_rows" not in r:
            raise SystemExit(f"{r['id']}: no stored final_rows; this run cannot be re-scored")
        q = gold[r["id"]]
        match = result_matches(r["final_rows"], q["gold_result"], q["order_matters"])
        out.append(r | {"match": match, "recovered": (not r["first_try_valid"]) and match})
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument(
        "--write", action="store_true", help="re-score from stored rows and update the run"
    )
    args = parser.parse_args(argv)
    records = load_records(args.run)
    if args.write:
        gold = {
            q["id"]: q
            for q in (json.loads(x) for x in SLICE_PATH.read_text().splitlines() if x.strip())
        }
        records = rescore(records, gold)
        run_dir = RESULTS_DIR / args.run
        (run_dir / "questions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
        meta = json.loads((run_dir / "run.json").read_text())
        meta["metrics"] = compute_metrics(records)
        (run_dir / "run.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(compute_metrics(records), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
