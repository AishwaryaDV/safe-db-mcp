"""Audit gold answers that the Spider data itself shows to be wrong.

    python -m eval.gold_audit          # print the evidence table and write disputed.json

Each entry runs the gold query's logic and a corrected version against the real database and
prints both, so the claim "the gold is wrong" is backed by a script, not by opinion. Disputed
questions are never dropped from the strict score; they are only excluded from a second,
clearly labelled "audited" score (see score.compute_metrics).

Needs the Spider databases (``python -m eval.build_slice`` downloads them).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DISPUTED_PATH = REPO_ROOT / "eval" / "questions" / "disputed.json"
SPIDER_DIR = REPO_ROOT / "data" / "spider" / "database"

# (question id, database, problem, query as the gold reads the data, query reading it correctly)
AUDIT = [
    (
        "q001",
        "student_transcripts_tracking",
        "transcript_date is text, so avg() keeps only the leading year",
        "SELECT avg(transcript_date) FROM Transcripts",
        "SELECT datetime(avg(julianday(transcript_date))) FROM Transcripts",
    ),
    (
        "q014",
        "flight_2",
        "airport codes are stored with a leading space, so the exact-match join finds nothing",
        "SELECT count(*) FROM flights f JOIN airports a ON f.DestAirport = a.AirportCode "
        "WHERE a.City = 'Aberdeen'",
        "SELECT count(*) FROM flights f JOIN airports a "
        "ON trim(f.DestAirport) = trim(a.AirportCode) WHERE trim(a.City) = 'Aberdeen'",
    ),
    (
        "q034",
        "flight_2",
        "airport codes are stored with a leading space, so the exact match finds nothing",
        "SELECT count(*) FROM flights WHERE SourceAirport = 'APG'",
        "SELECT count(*) FROM flights WHERE trim(SourceAirport) = 'APG'",
    ),
    (
        "q026",
        "car_1",
        "Horsepower is text, so the gold sorts it alphabetically ('100' before '46')",
        "SELECT Horsepower FROM cars_data ORDER BY Horsepower ASC LIMIT 1",
        "SELECT Horsepower FROM cars_data WHERE Horsepower <> 'null' "
        "ORDER BY CAST(Horsepower AS INTEGER) ASC LIMIT 1",
    ),
    (
        "q031",
        "car_1",
        "Horsepower is text with 'null' values, so the gold's largest horsepower is 'null'",
        "SELECT Horsepower FROM cars_data ORDER BY Horsepower DESC LIMIT 1",
        "SELECT Horsepower FROM cars_data WHERE Horsepower <> 'null' "
        "ORDER BY CAST(Horsepower AS INTEGER) DESC LIMIT 1",
    ),
]


def _one(db: str, sql: str) -> object:
    path = SPIDER_DIR / db / f"{db}.sqlite"
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


def load_disputed() -> set[str]:
    """Question ids whose gold answer the audit shows to be wrong (empty if never audited)."""
    if not DISPUTED_PATH.exists():
        return set()
    return {d["id"] for d in json.loads(DISPUTED_PATH.read_text())}


def main() -> int:
    rows, disputed = [], []
    for qid, db, problem, gold_sql, fixed_sql in AUDIT:
        as_gold, corrected = _one(db, gold_sql), _one(db, fixed_sql)
        if as_gold == corrected:
            raise SystemExit(f"{qid}: gold and corrected agree ({as_gold!r}); not disputed")
        rows.append(f"| {qid} | {db} | {problem} | `{as_gold}` | `{corrected}` |")
        disputed.append(
            {"id": qid, "problem": problem, "gold_reads": as_gold, "data_says": corrected}
        )
    DISPUTED_PATH.write_text(json.dumps(disputed, indent=2) + "\n")
    print("| question | database | problem | gold's reading | correct reading |")
    print("| --- | --- | --- | --- | --- |")
    print("\n".join(rows))
    print(f"\nwrote {DISPUTED_PATH.relative_to(REPO_ROOT)} ({len(disputed)} questions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
