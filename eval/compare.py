"""Side-by-side comparison table of eval runs (the two experiments + baseline).

    python -m eval.compare                 # latest run per (experiment, split)
    python -m eval.compare <run_id> ...     # specific runs

Every number comes from a committed run.json — never typed by hand.
"""

from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "eval" / "results"


def label(meta: dict[str, Any]) -> str:
    """Experiment name plus its tool-description version, so runs that differ only in tool
    wording are not merged (runs recorded before versioning used v1)."""
    version = (meta.get("settings") or {}).get("tool_descriptions", "v1")
    return f"{meta.get('experiment', '?')} [{version}]"


def load_runs(run_ids: list[str] | None) -> list[dict[str, Any]]:
    if run_ids:
        return [json.loads((RESULTS_DIR / rid / "run.json").read_text()) for rid in run_ids]
    metas = [
        json.loads(Path(p).read_text()) for p in glob.glob(str(RESULTS_DIR / "*" / "run.json"))
    ]
    latest: dict[tuple[str, str, int], dict[str, Any]] = {}
    for meta in sorted(metas, key=lambda m: m.get("date", "")):
        key = (label(meta), meta["split"], meta.get("trial", 1))
        latest[key] = meta  # keep the newest per (experiment, split, trial)
    return list(latest.values())


def format_table(metas: list[dict[str, Any]]) -> str:
    """Render a markdown comparison table (pure, testable)."""
    header = (
        "| experiment | split | trial | model "
        "| exec acc | audited | first-try | recovery | blocked | scored |"
    )
    sep = "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"
    lines = [header, sep]
    order = sorted(metas, key=lambda m: (label(m), m.get("split", ""), m.get("trial", 1)))
    for meta in order:
        m = meta["metrics"]
        lines.append(
            f"| {label(meta)} | {meta['split']} | {meta.get('trial', 1)} "
            f"| {meta.get('model', '?')} "
            f"| {m['execution_accuracy']} | {m.get('audited_execution_accuracy', '—')} "
            f"| {m['first_try_valid_rate']} | {m['recovery_rate']} "
            f"| {m['blocked_query_rate']} | {m.get('scored', m.get('questions'))} |"
        )
    return "\n".join(lines)


def format_summary(metas: list[dict[str, Any]]) -> str:
    """Execution accuracy across repeat trials per (experiment, split): n, mean, min, max."""
    groups: dict[tuple[str, str], list[tuple[float, float | None]]] = {}
    for meta in metas:
        key = (label(meta), meta["split"])
        m = meta["metrics"]
        groups.setdefault(key, []).append(
            (m["execution_accuracy"], m.get("audited_execution_accuracy"))
        )
    lines = [
        "| experiment | split | trials | mean acc | min | max | mean audited |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for (exp, split), pairs in sorted(groups.items()):
        accs = [a for a, _ in pairs]
        mean = round(sum(accs) / len(accs), 4)
        audited = [b for _, b in pairs if b is not None]
        mean_audited = round(sum(audited) / len(audited), 4) if audited else "—"
        lines.append(
            f"| {exp} | {split} | {len(accs)} | {mean} | {min(accs)} | {max(accs)} "
            f"| {mean_audited} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "run_ids", nargs="*", help="run ids under eval/results/ (default: latest each)"
    )
    args = parser.parse_args(argv)
    metas = load_runs(args.run_ids or None)
    print(format_table(metas))
    print()
    print(format_summary(metas))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
