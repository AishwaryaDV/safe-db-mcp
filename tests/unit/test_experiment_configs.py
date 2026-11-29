"""Every recorded experiment must keep replaying from the committed cache."""

from pathlib import Path

import pytest
import yaml

CONFIGS = sorted((Path(__file__).resolve().parents[2] / "eval" / "configs").glob("*.yaml"))


@pytest.mark.unit
@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.stem)
def test_experiment_pins_its_analyst_prompt(path):
    # The prompt text is part of the replay cache key. A config that relies on the default
    # prompt stops replaying the day the default changes, so each one must name its prompt.
    env = yaml.safe_load(path.read_text()).get("env") or {}
    assert "ANALYST_PROMPT" in env, f"{path.name} must set env.ANALYST_PROMPT"
