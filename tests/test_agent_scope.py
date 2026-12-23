import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.agent_prompts import PLANNER_SCOPE, SCOPE_REPLY
from src.agents.answer import agent_answer
from src.agents.dynamic import planner_schema, response_format
from pydantic import ValidationError
from src.pipeline.settings import Settings


@pytest.mark.parametrize("label", ["out_of_scope", "unexpected", "timeout"])
def test_planner_scope_decision_skips_all_tools(monkeypatch, label):
    monkeypatch.setenv("OPENAI_API_KEY", "offline")
    monkeypatch.setenv("M3_PLANNER_MODEL", "gpt-4o-mini")
    client = MagicMock()
    create = client.return_value.__aenter__.return_value.chat.completions.create = AsyncMock()
    if label == "timeout":
        create.side_effect = TimeoutError
    else:
        create.return_value = SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=75, completion_tokens=1),
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"steps":"' + label + '"}'), finish_reason="stop")])
    monkeypatch.setattr("openai.AsyncOpenAI", client)
    events = []
    answer = asyncio.run(agent_answer("Explain binary trees", settings=Settings(use_fake=False),
                                      progress=events.append))
    create.assert_awaited_once()
    assert "tools" not in create.await_args.kwargs
    assert events == ["planning"]
    assert PLANNER_SCOPE in create.await_args.kwargs["messages"][0]["content"]
    assert answer.abstained and not answer.sources and not answer.retrieved
    assert answer.agent_diagnostics["rounds"] == 0
    assert answer.agent_diagnostics["steps"] == []
    if label == "out_of_scope":
        assert answer.reason == "out_of_scope" and answer.content == SCOPE_REPLY
        assert answer.agent_diagnostics["planner"]["calls"] == 1
        assert answer.agent_diagnostics["planning"]["decision"] == label
        assert answer.cost_usd > 0
    else:
        assert answer.reason == "blocked"


def test_scope_only_available_before_retrieval():
    payload = dict(enabled_tools=["policy"], remaining_calls=2, max_top_k=10)
    schema = response_format(payload)["json_schema"]["schema"]["properties"]["steps"]
    assert any(branch.get("const") == "out_of_scope" for branch in schema["anyOf"])
    calls = next(branch for branch in schema["anyOf"] if branch["type"] == "array")
    assert calls["minItems"] == 1 and calls["maxItems"] == 2
    with pytest.raises(ValidationError):
        planner_schema(payload).model_validate({"steps": []})
    payload["phase"] = "replan"
    with pytest.raises(ValidationError):
        planner_schema(payload).model_validate({"steps": "out_of_scope"})
