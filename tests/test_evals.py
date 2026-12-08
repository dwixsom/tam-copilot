"""Golden evaluation integrity checks and live ADK AgentEvaluator runner."""

from __future__ import annotations

import json
import os
from pathlib import Path

from tam_copilot.tools import __all__ as REGISTERED_TOOL_NAMES

EVAL_DIR = Path(__file__).resolve().parent.parent / "evaluations"
EVALSET_PATH = EVAL_DIR / "tam_copilot.evalset.json"
CONFIG_PATH = EVAL_DIR / "test_config.json"


def test_evalset_json_schema_and_tool_names_match_code() -> None:
    evalset = json.loads(EVALSET_PATH.read_text(encoding="utf-8"))
    assert evalset["eval_set_id"] == "tam_copilot_golden_v1"
    cases = evalset["eval_cases"]
    assert len(cases) >= 4

    registered = set(REGISTERED_TOOL_NAMES)
    for case in cases:
        assert case["session_input"]["app_name"] == "tam_copilot"
        for turn in case["conversation"]:
            for tool_use in turn["intermediate_data"]["tool_uses"]:
                assert tool_use["name"] in registered


def test_eval_config_thresholds_are_strict() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    criteria = config["criteria"]
    assert criteria["tool_trajectory_avg_score"] >= 0.8
    assert criteria["response_match_score"] >= 0.7


async def test_live_adk_agent_eval() -> None:
    """Runs ADK AgentEvaluator against the golden evalset when RUN_LIVE_EVALS=1."""
    if os.getenv("RUN_LIVE_EVALS") != "1":
        return

    from google.adk.evaluation.agent_evaluator import AgentEvaluator

    await AgentEvaluator.evaluate(
        agent_module="tam_copilot",
        eval_dataset_file_path_or_dir=str(EVALSET_PATH),
        num_runs=2,
    )
