"""Fold Agent SDK blocks into an AgentResult (pure, no model, no tokens)."""

import pytest
from claude_agent_sdk import ToolResultBlock, ToolUseBlock
from eval.claude_runner import build_result_from_blocks


def _tool_use(block_id, tool, args):
    return ToolUseBlock(id=block_id, name=f"mcp__safedb__{tool}", input=args)


def _tool_result(block_id, payload):
    import json

    return ToolResultBlock(tool_use_id=block_id, content=json.dumps(payload), is_error=False)


@pytest.mark.unit
def test_successful_question():
    blocks = [
        _tool_use("1", "describe_schema", {"database": "chinook"}),
        _tool_result("1", {"tables": []}),
        _tool_use("2", "run_query", {"database": "chinook", "sql": "SELECT 1 AS n"}),
        _tool_result("2", {"ok": True, "rows": [[1]], "columns": ["n"]}),
    ]
    result = build_result_from_blocks(
        blocks,
        answer="The answer is 1.",
        usage={"input_tokens": 50, "output_tokens": 8},
        model="claude-sonnet-5",
        latency_ms=1200,
    )
    assert result.tool_calls == 2
    assert result.final_sql == "SELECT 1 AS n"
    assert result.final_rows == [[1]]
    assert result.first_try_valid is True
    assert result.reason is None
    assert result.tokens_in == 50
    assert result.backend == "claude_sdk"
    assert [s.tool for s in result.steps] == ["describe_schema", "run_query"]


@pytest.mark.unit
def test_blocked_question_reports_no_successful_query():
    blocks = [
        _tool_use("1", "run_query", {"database": "chinook", "sql": "DROP TABLE Album"}),
        _tool_result("1", {"ok": False, "error_type": "blocked"}),
    ]
    result = build_result_from_blocks(
        blocks, answer="can't", usage=None, model="sonnet", latency_ms=10
    )
    assert result.final_sql is None
    assert result.blocked_count == 1
    assert result.first_try_valid is False
    assert result.reason == "no_successful_query"


@pytest.mark.unit
def test_recovery_flag():
    blocks = [
        _tool_use("1", "run_query", {"database": "x", "sql": "SELECT Nme FROM Artist"}),
        _tool_result("1", {"ok": False, "error_type": "unknown_object"}),
        _tool_use("2", "run_query", {"database": "x", "sql": "SELECT Name FROM Artist"}),
        _tool_result("2", {"ok": True, "rows": [["AC/DC"]], "columns": ["Name"]}),
    ]
    result = build_result_from_blocks(
        blocks, answer="ok", usage=None, model="sonnet", latency_ms=10
    )
    assert result.first_try_valid is False
    assert result.final_sql == "SELECT Name FROM Artist"
    assert result.recovered is True


@pytest.mark.unit
def test_allowed_tools_are_only_safe_mcp_tools():
    """Guard: the Agent SDK runs with bypassPermissions, so the allow-list is the only wall.
    Pin it to exactly the four read-only MCP tools — no built-in file/bash tools."""
    from eval.claude_runner import ALLOWED_TOOLS, TOOL_PREFIX

    assert set(ALLOWED_TOOLS) == {
        f"{TOOL_PREFIX}list_databases",
        f"{TOOL_PREFIX}describe_schema",
        f"{TOOL_PREFIX}run_query",
        f"{TOOL_PREFIX}explain_query",
    }
    # every allowed tool is namespaced to our MCP server; nothing built-in slips in
    assert all(t.startswith(TOOL_PREFIX) for t in ALLOWED_TOOLS)
    for builtin in ("Bash", "Read", "Write", "Edit", "WebFetch"):
        assert builtin not in ALLOWED_TOOLS


def _write_config(path, sample_rows):
    path.write_text(
        "databases:\n  - name: chinook\n    path: x.sqlite\n"
        f"limits:\n  sample_rows_default: {sample_rows}\n",
        encoding="utf-8",
    )
    return str(path)


@pytest.mark.unit
def test_cache_key_changes_with_server_experiment_settings(tmp_path, monkeypatch):
    from eval.claude_runner import _cache_key, server_fingerprint

    monkeypatch.delenv("HINTS", raising=False)
    samples_on = _write_config(tmp_path / "on.yaml", 3)
    samples_off = _write_config(tmp_path / "off.yaml", 0)

    base = server_fingerprint(samples_on)
    assert server_fingerprint(samples_on) == base  # deterministic
    assert server_fingerprint(samples_off) != base  # sample_rows experiment

    monkeypatch.setenv("HINTS", "off")
    assert server_fingerprint(samples_on) != base  # hints experiment

    def key(fp):
        return _cache_key("chinook", "q", "sonnet", "prompt", fp)

    assert key(base) != key(server_fingerprint(samples_on))


@pytest.mark.unit
def test_tokens_in_counts_prompt_cache_reads_and_writes():
    usage = {
        "input_tokens": 8,
        "cache_creation_input_tokens": 1200,
        "cache_read_input_tokens": 5000,
        "output_tokens": 300,
    }
    result = build_result_from_blocks([], answer="x", usage=usage, model="sonnet", latency_ms=1)
    assert result.tokens_in == 6208
    assert result.tokens_out == 300


@pytest.mark.unit
def test_trial_number_separates_cache_but_trial_one_keeps_old_keys(tmp_path, monkeypatch):
    from eval.claude_runner import server_fingerprint

    config = _write_config(tmp_path / "c.yaml", 3)
    monkeypatch.delenv("HINTS", raising=False)
    monkeypatch.delenv("EVAL_TRIAL", raising=False)
    default = server_fingerprint(config)

    monkeypatch.setenv("EVAL_TRIAL", "1")
    assert server_fingerprint(config) == default  # recorded keys stay valid

    monkeypatch.setenv("EVAL_TRIAL", "2")
    assert server_fingerprint(config) != default
