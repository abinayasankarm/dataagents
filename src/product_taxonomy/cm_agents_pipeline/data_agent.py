from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..utils.helpers import count_rows, create_default_llm_factory
from ..utils.logger import set_logger
from .monitoring import AgentMonitor
from .nodes import (
    ExecuteNode,
    FinalizeNode,
    PlanNode,
    ReadNode,
    ReflectNode,
    route_after_read,
    route_after_reflect,
)
from .run_context import RunContext
from .state import DataAgentState
from .tools import ToolRegistry, build_default_registry


LOGGER = set_logger("product_taxonomy.data_agent", "logs/data_agent.log")

_DATA_AGENT_LOGGERS = (
    "product_taxonomy.data_agent",
    "product_taxonomy.node.read",
    "product_taxonomy.node.plan",
    "product_taxonomy.node.execute",
    "product_taxonomy.node.reflect",
    "product_taxonomy.node.finalize",
    "product_taxonomy.monitor",
)


class DataAgent:
    def __init__(
        self,
        *,
        model_name: str,
        task: str,
        source_path: str,
        output_dir: str,
        chunk_size: int = 500,
        max_iterations: int = 25,
        tools: Optional[ToolRegistry] = None,
        llm_factory: Optional[Callable[[str], Callable[[str], str]]] = None,
        preview_rows: int = 3,
        scratchpad_tail: int = 4,
        save_intermediates: bool = True,
        monitor: Optional[AgentMonitor] = None,
    ) -> None:
        self.model_name = model_name
        self.task = task
        self.source_path = source_path
        self.output_dir = output_dir
        self.chunk_size = chunk_size
        self.max_iterations = max_iterations
        self.tools = tools or build_default_registry()
        self.preview_rows = preview_rows
        self.scratchpad_tail = scratchpad_tail
        self.save_intermediates = save_intermediates

        self.run_context = RunContext(
            output_dir=output_dir,
            run_name="data_agent",
            save_intermediates=save_intermediates,
        )
        self.sink_path = str(self.run_context.path("final.parquet"))

        factory = llm_factory or create_default_llm_factory
        self._llm_call = factory(model_name)

        self.monitor = monitor or AgentMonitor(
            agent_name="data_agent",
            metadata={
                "model_name": model_name,
                "task_head": (task or "")[:120],
                "source_path": source_path,
                "output_dir": output_dir,
            },
        )

        self.read_node = ReadNode(source_path, chunk_size, monitor=self.monitor)
        self.plan_node = PlanNode(
            task=task,
            tools=self.tools,
            llm_call=self._llm_call,
            max_iterations=max_iterations,
            preview_rows=preview_rows,
            scratchpad_tail=scratchpad_tail,
            monitor=self.monitor,
        )
        self.execute_node = ExecuteNode(
            self.tools, monitor=self.monitor, run_context=self.run_context
        )
        self.reflect_node = ReflectNode(monitor=self.monitor)
        self.finalize_node = FinalizeNode(
            self.sink_path, monitor=self.monitor, run_context=self.run_context
        )

        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        try:
            from langgraph.graph import END, START, StateGraph
        except ImportError as exc:
            raise RuntimeError(
                "langgraph is required to build the DataAgent graph. Install "
                "langgraph>=1.2.6 or override _build_graph in a subclass."
            ) from exc

        graph: Any = StateGraph(DataAgentState)
        graph.add_node("read", self.read_node)
        graph.add_node("plan", self.plan_node)
        graph.add_node("execute", self.execute_node)
        graph.add_node("reflect", self.reflect_node)
        graph.add_node("finalize", self.finalize_node)

        graph.add_edge(START, "read")
        graph.add_conditional_edges(
            "read",
            route_after_read,
            {"plan": "plan", "finalize": "finalize"},
        )
        graph.add_edge("plan", "execute")
        graph.add_edge("execute", "reflect")
        graph.add_conditional_edges(
            "reflect",
            route_after_reflect,
            {"read": "read", "finalize": "finalize"},
        )
        graph.add_edge("finalize", END)

        return graph.compile()

    def initial_state(self) -> DataAgentState:
        return {
            "source_path": self.source_path,
            "sink_path": self.sink_path,
            "chunk_size": self.chunk_size,
            "cursor": 0,
            "total_rows": count_rows(self.source_path),
            "chunk": [],
            "task": self.task,
            "plan": None,
            "scratchpad": [],
            "partial_results": [],
            "iteration": 0,
            "max_iterations": self.max_iterations,
            "done": False,
            "stop_reason": "",
        }

    def _attach_run_logs(self) -> None:
        import logging

        loggers = [logging.getLogger(name) for name in _DATA_AGENT_LOGGERS]
        self.run_context.attach_loggers(loggers)

    def _detach_run_logs(self) -> None:
        self.run_context.detach_loggers()

    def _write_error_summary(self, exc: BaseException) -> None:
        try:
            self.run_context.write_summary(
                {
                    "stop_reason": "error",
                    "error": str(exc),
                    "output_dir": self.output_dir,
                }
            )
        except Exception:
            pass

    def run(
        self, extra_state: Optional[Dict[str, Any]] = None
    ) -> DataAgentState:
        state: DataAgentState = self.initial_state()
        if extra_state:
            state.update(extra_state)

        self.run_context.start()
        self._attach_run_logs()
        self.monitor.start_run(
            task=self.task,
            metadata={
                "chunk_size": self.chunk_size,
                "max_iterations": self.max_iterations,
                "output_dir": self.output_dir,
            },
            input={"task": self.task, "source_path": self.source_path},
        )

        try:
            final: DataAgentState = self._graph.invoke(
                state,
                config={"recursion_limit": max(50, self.max_iterations * 6)},
            )
            LOGGER.info(
                "run complete iterations=%s stop_reason=%s partials=%s",
                final.get("iteration"),
                final.get("stop_reason"),
                len(final.get("partial_results", []) or []),
            )
            self.monitor.end_run(
                output={
                    "stop_reason": final.get("stop_reason"),
                    "iterations": final.get("iteration"),
                    "partials": len(final.get("partial_results", []) or []),
                    "sink_path": final.get("sink_path"),
                    "output_dir": self.output_dir,
                }
            )
            return final
        except Exception as exc:
            self._write_error_summary(exc)
            self.monitor.end_run(
                output={"error": str(exc)}, level="ERROR", status_message=str(exc)
            )
            raise
        finally:
            self._detach_run_logs()

    def stream(self, extra_state: Optional[Dict[str, Any]] = None):
        state: DataAgentState = self.initial_state()
        if extra_state:
            state.update(extra_state)

        self.run_context.start()
        self._attach_run_logs()
        self.monitor.start_run(
            task=self.task,
            metadata={
                "chunk_size": self.chunk_size,
                "max_iterations": self.max_iterations,
                "output_dir": self.output_dir,
            },
            input={"task": self.task, "source_path": self.source_path},
        )
        try:
            for event in self._graph.stream(
                state,
                config={"recursion_limit": max(50, self.max_iterations * 6)},
            ):
                for node_name, delta in event.items():
                    yield node_name, delta
            self.monitor.end_run()
        except Exception as exc:
            self._write_error_summary(exc)
            self.monitor.end_run(
                output={"error": str(exc)}, level="ERROR", status_message=str(exc)
            )
            raise
        finally:
            self._detach_run_logs()


__all__ = ["DataAgent"]
