from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from ...utils.logger import set_logger
from ..monitoring import AgentMonitor
from ..run_context import RunContext
from ..state import DataAgentState


LOGGER = set_logger("product_taxonomy.node.finalize", "logs/data_agent.log")


class FinalizeNode:
    def __init__(
        self,
        sink_path: Optional[str] = None,
        monitor: Optional[AgentMonitor] = None,
        run_context: Optional[RunContext] = None,
    ) -> None:
        self.sink_path = sink_path
        self.monitor = monitor or AgentMonitor(enabled=False)
        self.run_context = run_context

    def __call__(self, state: DataAgentState) -> Dict[str, Any]:
        sink = state.get("sink_path") or self.sink_path
        partials = state.get("partial_results", []) or []
        with self.monitor.node_span(
            "finalize",
            input={"sink": sink, "partials": len(partials)},
        ) as span:
            written = 0
            written_path: Optional[str] = None
            if sink and partials:
                path = Path(sink)
                path.parent.mkdir(parents=True, exist_ok=True)
                pd.DataFrame(partials).to_parquet(path, index=False)
                written = len(partials)
                written_path = str(path)
                LOGGER.info("finalize wrote rows=%d sink=%s", written, path)
            stop_reason = state.get("stop_reason") or "completed"

            if self.run_context is not None:
                summary = {
                    "stop_reason": stop_reason,
                    "iterations": state.get("iteration"),
                    "cursor": state.get("cursor"),
                    "total_rows": state.get("total_rows"),
                    "partial_results_count": len(partials),
                    "final_parquet": written_path,
                }
                try:
                    self.run_context.write_summary(summary)
                except Exception as exc:
                    LOGGER.warning("run summary write failed: %s", exc)

            try:
                span.update(
                    output={
                        "rows_written": written,
                        "stop_reason": stop_reason,
                        "sink": written_path,
                    }
                )
            except Exception:
                pass
        return {"done": True, "stop_reason": stop_reason, "sink_path": sink}


__all__ = ["FinalizeNode"]
