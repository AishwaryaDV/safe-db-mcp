import pytest
from eval.compare import format_table


@pytest.mark.unit
def test_format_table():
    metas = [
        {
            "experiment": "baseline",
            "split": "tune",
            "model": "sonnet",
            "metrics": {
                "execution_accuracy": 0.42,
                "first_try_valid_rate": 0.92,
                "recovery_rate": 0.5,
                "blocked_query_rate": 0.0,
                "scored": 26,
            },
        },
        {
            "experiment": "no_hints",
            "split": "tune",
            "model": "sonnet",
            "metrics": {
                "execution_accuracy": 0.38,
                "first_try_valid_rate": 0.9,
                "recovery_rate": 0.3,
                "blocked_query_rate": 0.0,
                "scored": 26,
            },
        },
    ]
    table = format_table(metas)
    assert "| experiment | split | trial | model" in table
    assert "baseline" in table and "no_hints" in table
    assert "0.42" in table and "0.38" in table


@pytest.mark.unit
def test_format_summary_aggregates_trials():
    from eval.compare import format_summary

    def meta(exp, trial, acc):
        return {
            "experiment": exp,
            "split": "tune",
            "trial": trial,
            "metrics": {"execution_accuracy": acc},
        }

    table = format_summary(
        [
            meta("baseline", 1, 0.4),
            meta("baseline", 2, 0.5),
            meta("baseline", 3, 0.3),
            meta("final_query", 1, 0.6),
        ]
    )
    assert "| baseline [v1] | tune | 3 | 0.4 | 0.3 | 0.5 |" in table
    assert "| final_query [v1] | tune | 1 | 0.6 | 0.6 | 0.6 |" in table
