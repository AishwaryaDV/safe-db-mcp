"""Runs record the settings that shape what the model sees, so they replay after defaults change."""

import pytest
from eval.run_eval import RECORDED_SETTINGS, _settings_snapshot, apply_recorded_settings


@pytest.mark.unit
def test_snapshot_round_trips_through_the_env(monkeypatch):
    for env in RECORDED_SETTINGS.values():
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setenv("ANALYST_PROMPT", "baseline")
    monkeypatch.setenv("HINTS", "off")
    monkeypatch.setenv("TOOL_DESCRIPTIONS", "v1")
    snap = _settings_snapshot("eval/eval_config.yaml", 2)
    assert snap == {
        "analyst_prompt": "baseline",
        "hints": "off",
        "tool_descriptions": "v1",
        "server_config": "eval/eval_config.yaml",
        "trial": 2,
    }

    monkeypatch.setenv("ANALYST_PROMPT", "final_query")
    monkeypatch.setenv("HINTS", "on")
    monkeypatch.setenv("TOOL_DESCRIPTIONS", "v2")
    apply_recorded_settings(snap)  # restoring a recorded run overrides the current defaults
    assert _settings_snapshot("eval/eval_config.yaml", 2) == snap
