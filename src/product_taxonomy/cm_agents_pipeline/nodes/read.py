from __future__ import annotations

from typing import Any, Dict, Optional

from ...utils.helpers import load_chunk
from ...utils.logger import set_logger
from ..monitoring import AgentMonitor
from ..state import DataAgentState


LOGGER = set_logger("product_taxonomy.node.read", "logs/data_agent.log")


class ReadNode:
    def __init__(
        self,
        source_path: str,
        chunk_size: int,
        monitor: Optional[AgentMonitor] = None,
    ) -> None:
        self.source_path = source_path
        self.chunk_size = chunk_size
        self.monitor = monitor or AgentMonitor(enabled=False)

    def __call__(self, state: DataAgentState) -> Dict[str, Any]:
        cursor = int(state.get("cursor", 0) or 0)
        chunk_size = int(state.get("chunk_size", self.chunk_size))
        source_path = state.get("source_path", self.source_path)

        with self.monitor.node_span(
            "read",
            input={"cursor": cursor, "chunk_size": chunk_size, "source": source_path},
        ) as span:
            chunk = load_chunk(source_path, cursor, chunk_size)
            try:
                span.update(output={"rows": len(chunk)})
            except Exception:  # noqa: BLE001
                pass
            LOGGER.info(
                "read chunk source=%s cursor=%d size=%d rows=%d",
                source_path,
                cursor,
                chunk_size,
                len(chunk),
            )
        return {"chunk": chunk}


__all__ = ["ReadNode"]
