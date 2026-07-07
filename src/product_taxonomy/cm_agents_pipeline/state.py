"""State and structured schemas for the ReAct Data Agent.

The agent follows a Read -> Plan -> Execute -> Reflect loop over long tabular
data. This module defines:

* ``DataAgentState`` - the LangGraph ``TypedDict`` state that flows between nodes.
* ``AgentPlan`` - the structured output emitted by the planner LLM.
* ``ToolCall`` / ``ToolResult`` - the contract between planner and executor.

Reducers (via ``Annotated``) let LangGraph merge partial updates from concurrent
nodes without the caller having to reason about mutable state.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Structured LLM outputs
# ---------------------------------------------------------------------------


class ToolCall(BaseModel):
    """A single tool invocation proposed by the planner."""

    tool: str = Field(..., description="Name of the tool registered in the ToolRegistry.")
    args: Dict[str, Any] = Field(
        default_factory=dict,
        description="Keyword arguments passed to the tool. Must match the tool signature.",
    )
    rationale: str = Field(
        "",
        description="Short natural-language reason the planner chose this tool for the current chunk.",
    )


class AgentPlan(BaseModel):
    """Structured plan emitted by the planner LLM at every ReAct iteration."""

    thought: str = Field(
        ...,
        description="Chain-of-thought summarising what was observed about the current data chunk.",
    )
    action: Literal["call_tool", "finish"] = Field(
        "call_tool",
        description="``call_tool`` runs the selected tool; ``finish`` stops the loop early.",
    )
    tool_call: Optional[ToolCall] = Field(
        None,
        description="Required when ``action == 'call_tool'``; ignored on ``finish``.",
    )
    stop_reason: str = Field(
        "",
        description="Only used when action=='finish' - the human-readable reason to stop.",
    )


class ToolResult(BaseModel):
    """Normalised output from a tool execution, appended to the scratchpad."""

    tool: str
    ok: bool
    payload: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


#langgraph state 
def _keep_last(_a: Any, b: Any) -> Any:
    """Reducer that always keeps the most recent value."""

    return b


class DataAgentState(TypedDict, total=False):
    """State object passed between graph nodes.

    Fields marked with ``operator.add`` accumulate across the loop; fields marked
    with ``_keep_last`` are overwritten with the latest value.
    """

    source_path: Annotated[str, _keep_last]
    sink_path: Annotated[Optional[str], _keep_last]

    chunk_size: Annotated[int, _keep_last]
    cursor: Annotated[int, _keep_last]
    total_rows: Annotated[int, _keep_last]

    chunk: Annotated[List[Dict[str, Any]], _keep_last]

    task: Annotated[str, _keep_last]
    plan: Annotated[Optional[AgentPlan], _keep_last]

    scratchpad: Annotated[List[Dict[str, Any]], operator.add]
    partial_results: Annotated[List[Dict[str, Any]], operator.add]

    iteration: Annotated[int, _keep_last]
    max_iterations: Annotated[int, _keep_last]

    done: Annotated[bool, _keep_last]
    stop_reason: Annotated[str, _keep_last]


__all__ = [
    "AgentPlan",
    "DataAgentState",
    "ToolCall",
    "ToolResult",
]
