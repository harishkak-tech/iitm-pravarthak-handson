"""A local human must review the exact arguments before external calls."""
import logging
from langgraph.types import interrupt

THRESHOLD = 0.7


def approval(step, tool):
    if not tool.external and step.confidence >= THRESHOLD:
        return None
    return {"tool": step.tool, "arguments": step.args, "confidence": step.confidence,
            "reason": "external request" if tool.external else "low routing confidence"}


def gate(state):
    request = state["approval"]
    decision = interrupt(request) if request else True
    if request:
        logging.getLogger(__name__).info("review tool=%s approved=%s", request["tool"], decision is True)
    return {"allowed": decision is True}
