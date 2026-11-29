"""Result-comparison rule (>=10 cases), metrics, and the gold-leak detector."""

import pytest
from eval.score import compute_metrics, find_leak, result_matches


@pytest.mark.unit
@pytest.mark.parametrize(
    "actual, gold, order_matters, expected",
    [
        ([[1], [2]], [[1], [2]], False, True),  # 1 identical
        ([[2], [1]], [[1], [2]], False, True),  # 2 same rows, order ignored
        ([[2], [1]], [[1], [2]], True, False),  # 3 order matters -> mismatch
        ([[1.123456]], [[1.1235]], False, True),  # 4 float rounded to 4 dp
        ([[None]], [[None]], False, True),  # 5 NULL as None
        ([[1]], [[2]], False, False),  # 6 different value
        ([[1], [2]], [[1]], False, False),  # 7 different row count
        ([], [], False, True),  # 8 both empty
        ([], [[1]], False, False),  # 9 empty vs non-empty
        ([[1], [1]], [[1]], False, False),  # 10 multiset: duplicate counts matter
        ([["a", "b"]], [["b", "a"]], False, True),  # 11 column order ignored (Spider test-suite)
        ([[1], [2]], [[1], [2]], True, True),  # 12 order matters, same order
    ],
)
def test_result_matches(actual, gold, order_matters, expected):
    assert result_matches(actual, gold, order_matters) is expected


@pytest.mark.unit
def test_find_leak_detects_gold_sql():
    messages = [{"role": "user", "content": "the answer is SELECT count(*) FROM singer"}]
    assert find_leak(messages, "SELECT count(*) FROM singer", [[4]]) is not None


@pytest.mark.unit
def test_find_leak_detects_gold_result_array():
    messages = [{"role": "user", "content": "here: [[42]]"}]
    assert find_leak(messages, "SELECT x FROM t", [[42]]) is not None


@pytest.mark.unit
def test_find_leak_clean():
    messages = [{"role": "user", "content": "How many singers are there?"}]
    assert find_leak(messages, "SELECT count(*) FROM singer", [[4]]) is None


def _record(match, first_try, blocked=0, difficulty="easy", steps=None):
    return {
        "match": match,
        "first_try_valid": first_try,
        "blocked_count": blocked,
        "tool_calls": 2,
        "latency_ms": 1000,
        "tokens_in": 100,
        "tokens_out": 20,
        "difficulty": difficulty,
        "steps": steps or [{"tool": "run_query"}],
    }


@pytest.mark.unit
def test_compute_metrics():
    records = [
        _record(True, True, difficulty="easy"),
        _record(True, False, difficulty="hard"),  # recovered
        _record(False, False, blocked=1, difficulty="hard"),
    ]
    m = compute_metrics(records)
    assert m["questions"] == 3
    assert m["execution_accuracy"] == round(2 / 3, 4)
    assert m["first_try_valid_rate"] == round(1 / 3, 4)
    assert m["recovery_rate"] == round(1 / 2, 4)  # 2 failed first, 1 recovered
    assert m["accuracy_by_difficulty"]["easy"] == 1.0
    assert m["accuracy_by_difficulty"]["hard"] == 0.5


@pytest.mark.unit
def test_columns_in_a_different_order_match():
    # e.g. q050: the model returned first_name, country_code; gold is country_code, first_name
    assert result_matches([["Julia", "USA"]], [["USA", "Julia"]], order_matters=True)
    assert result_matches([[1, "a"], [2, "b"]], [["b", 2], ["a", 1]], order_matters=False)


@pytest.mark.unit
def test_column_permutation_must_keep_rows_together():
    # swapping columns independently per row is not allowed: rows must stay intact
    assert not result_matches([[1, "b"], [2, "a"]], [["a", 1], ["b", 2]], order_matters=False)


@pytest.mark.unit
def test_different_column_count_never_matches():
    assert not result_matches([["Julia"]], [["USA", "Julia"]], order_matters=False)
    assert not result_matches([[7, "F", 3]], [[7, "F", 3, 7]], order_matters=False)


@pytest.mark.unit
def test_column_order_with_row_order_respected():
    gold = [["x", 1], ["y", 2]]
    assert result_matches([[1, "x"], [2, "y"]], gold, order_matters=True)
    assert not result_matches([[2, "y"], [1, "x"]], gold, order_matters=True)


@pytest.mark.unit
def test_duplicate_columns_are_handled():
    # gold repeats a column (Spider q012 returns student_id twice)
    gold = [[7, "Frida", 3, 7]]
    assert result_matches([[7, 7, "Frida", 3]], gold, order_matters=False)
    assert not result_matches([[6, 6, "Frida", 3]], gold, order_matters=False)


@pytest.mark.unit
def test_rescore_recomputes_match_from_stored_rows():
    from eval.score import rescore

    gold = {"q1": {"gold_result": [["USA", "Julia"]], "order_matters": False}}
    record = {"id": "q1", "final_rows": [["Julia", "USA"]], "match": False, "first_try_valid": True}
    (out,) = rescore([record], gold)
    assert out["match"] is True and out["recovered"] is False


@pytest.mark.unit
def test_audited_accuracy_leaves_out_disputed_gold_only():
    def rec(qid, match):
        return {
            "id": qid,
            "match": match,
            "scorable": True,
            "first_try_valid": True,
            "steps": [],
            "blocked_count": 0,
            "tool_calls": 1,
            "latency_ms": 1,
            "tokens_in": 1,
            "tokens_out": 1,
        }

    records = [rec("q1", True), rec("q2", False), rec("q3", False), rec("q4", True)]
    m = compute_metrics(records, disputed={"q2"})
    assert m["execution_accuracy"] == 0.5  # strict score is unchanged
    assert m["audited_scored"] == 3
    assert m["audited_execution_accuracy"] == round(2 / 3, 4)
    assert compute_metrics(records, disputed=set())["audited_execution_accuracy"] == 0.5
