from __future__ import annotations

from typing import Any, Dict, Optional

from ...utils.logger import set_logger
from ..monitoring import AgentMonitor
from ..state import DataAgentState


LOGGER = set_logger("product_taxonomy.node.reflect", "logs/data_agent.log")


class ReflectNode:
    def __init__(self, monitor: Optional[AgentMonitor] = None) -> None:
        self.monitor = monitor or AgentMonitor(enabled=False)

    def __call__(self, state: DataAgentState) -> Dict[str, Any]:
        cursor = int(state.get("cursor", 0) or 0)
        chunk = state.get("chunk", []) or []
        new_cursor = cursor + len(chunk)
        with self.monitor.node_span(
            "reflect",
            input={"cursor": cursor, "chunk_size": len(chunk)},
        ) as span:
            try:
                span.update(output={"new_cursor": new_cursor})
            except Exception:  # noqa: BLE001
                pass
            LOGGER.debug("reflect cursor=%d -> %d", cursor, new_cursor)
        return {"cursor": new_cursor}


__all__ = ["ReflectNode"]
