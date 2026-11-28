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


@pytest.mark.unit
def test_tool_description_versions(monkeypatch):
    from safedb.tool_descriptions import descriptions_hash, tool_descriptions

    monkeypatch.delenv("TOOL_DESCRIPTIONS", raising=False)
    assert tool_descriptions() == tool_descriptions("v3")  # v3 is the default
    assert "own LIMIT" in tool_descriptions("v3")["run_query"]
    assert "max_rows" in tool_descriptions("v2")["run_query"]
    assert "max_rows" not in tool_descriptions("v1")["run_query"]
    # only run_query changed between versions; the hash tells the two apart
    v1, v2 = tool_descriptions("v1"), tool_descriptions("v2")
    assert {k for k in v1 if v1[k] != v2[k]} == {"run_query"}
    assert descriptions_hash("v1") != descriptions_hash("v2")
    for text in [*v2.values(), *tool_descriptions("v3").values()]:  # at most three sentences
        assert text.count(". ") + 1 <= 3
