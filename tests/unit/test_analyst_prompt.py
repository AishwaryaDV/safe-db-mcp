"""The analyst prompt variants used by the eval's prompt experiment."""

import pytest

from safedb.server import ANALYST_PROMPT, analyst_prompt


@pytest.mark.unit
def test_default_is_final_query(monkeypatch):
    monkeypatch.delenv("ANALYST_PROMPT", raising=False)
    assert analyst_prompt("chinook") == analyst_prompt("chinook", variant="final_query")


@pytest.mark.unit
def test_baseline_variant_is_the_unchanged_original_prompt():
    # The recorded baseline runs are keyed on this exact text; it must not drift.
    assert analyst_prompt("chinook", variant="baseline") == ANALYST_PROMPT.format(
        database="chinook"
    )


@pytest.mark.unit
def test_env_selects_answer_shape_variant(monkeypatch):
    monkeypatch.setenv("ANALYST_PROMPT", "answer_shape")
    text = analyst_prompt("chinook")
    assert text.startswith(ANALYST_PROMPT.format(database="chinook"))
    assert "only the columns the question asks for" in text
    assert "LIMIT 1" in text


@pytest.mark.unit
def test_final_query_variant_extends_answer_shape(monkeypatch):
    monkeypatch.setenv("ANALYST_PROMPT", "final_query")
    text = analyst_prompt("chinook")
    assert text.startswith(analyst_prompt("chinook", variant="answer_shape"))
    assert "final query that returns exactly your answer" in text
