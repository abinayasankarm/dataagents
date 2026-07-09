from __future__ import annotations

from ..state import DataAgentState


def route_after_read(state: DataAgentState) -> str:
    chunk = state.get("chunk", []) or []
    iteration = int(state.get("iteration", 0) or 0)
    max_iter = int(state.get("max_iterations", 0) or 0)

    if not chunk:
        return "finalize"
    if max_iter and iteration >= max_iter:
        return "finalize"
    return "plan"


def route_after_reflect(state: DataAgentState) -> str:
    if state.get("done"):
        return "finalize"

    cursor = int(state.get("cursor", 0) or 0)
    total = int(state.get("total_rows", 0) or 0)
    iteration = int(state.get("iteration", 0) or 0)
    max_iter = int(state.get("max_iterations", 0) or 0)

    if total and cursor >= total:
        return "finalize"
    if max_iter and iteration >= max_iter:
        return "finalize"
    return "read"


__all__ = ["route_after_read", "route_after_reflect"]
