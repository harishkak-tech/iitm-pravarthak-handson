"""Shared schema for an LLM-proposed tool call."""
from pydantic import BaseModel, ConfigDict


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str
    args: dict
    confidence: float
