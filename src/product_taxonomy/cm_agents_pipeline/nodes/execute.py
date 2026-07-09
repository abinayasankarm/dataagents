from __future__ import annotations

from typing import Any, Dict, List, Optional

from ...utils.logger import set_logger
from ..monitoring import AgentMonitor
from ..run_context import RunContext
from ..state import AgentPlan, DataAgentState, ToolCall, ToolResult
from ..tools import ToolRegistry


LOGGER = set_logger("product_taxonomy.node.execute", "logs/data_agent.log")


class ExecuteNode:
    def __init__(
        self,
        tools: ToolRegistry,
        monitor: Optional[AgentMonitor] = None,
        run_context: Optional[RunContext] = None,
    ) -> None:
        self.tools = tools
        self.monitor = monitor or AgentMonitor(enabled=False)
        self.run_context = run_context

    @staticmethod
    def _summarise_payload(payload: Any) -> Any:
        if isinstance(payload, list):
            return {"kind": "list", "len": len(payload)}
        if isinstance(payload, dict):
            return {"kind": "dict", "keys": list(payload.keys())}
        return {"kind": type(payload).__name__, "value": str(payload)[:200]}

    def _invoke_tool(
        self, tool_call: ToolCall, chunk: List[Dict[str, Any]]
    ) -> ToolResult:
        if not self.tools.has(tool_call.tool):
            LOGGER.error(
                "Tool '%s' not found. Available tools: %s",
                tool_call.tool,
                self.tools.names(),
            )
            return ToolResult(
                tool=tool_call.tool,
                ok=False,
                error=f"Tool '{tool_call.tool}' not registered",
            )

        tool = self.tools.get(tool_call.tool)
        args = tool_call.args or {}

        with self.monitor.tool_span(tool_call.tool, args=args) as span:
            try:
                payload = tool.run(chunk, **args)
                result = ToolResult(tool=tool_call.tool, ok=True, payload=payload)
                LOGGER.debug(
                    "Tool '%s' executed successfully with args: %s",
                    tool_call.tool,
                    list(args.keys()),
                )
                try:
                    span.update(
                        output={"ok": True, "summary": self._summarise_payload(payload)}
                    )
                except Exception:
                    pass
                return result
            except TypeError as exc:
                LOGGER.error("Tool '%s' argument error: %s", tool_call.tool, str(exc))
                try:
                    span.update(
                        output={"ok": False, "error": f"Argument error: {exc}"},
                        level="ERROR",
                    )
                except Exception:
                    pass
                return ToolResult(
                    tool=tool_call.tool,
                    ok=False,
                    error=f"Argument error: {exc}",
                )
            except Exception as exc:
                LOGGER.exception("Tool '%s' execution failed", tool_call.tool)
                try:
                    span.update(
                        output={"ok": False, "error": str(exc)}, level="ERROR"
                    )
                except Exception:
                    pass
                return ToolResult(tool=tool_call.tool, ok=False, error=str(exc))

    def __call__(self, state: DataAgentState) -> Dict[str, Any]:
        plan: Optional[AgentPlan] = state.get("plan")
        chunk = state.get("chunk", []) or []
        iteration = state.get("iteration")

        with self.monitor.node_span(
            "execute",
            input={
                "iteration": iteration,
                "chunk_size": len(chunk),
                "action": plan.action if plan else None,
            },
        ) as node_span:
            if plan is None or plan.action == "finish":
                stop_reason = plan.stop_reason if plan else "no_plan"
                try:
                    node_span.update(output={"stop_reason": stop_reason})
                except Exception:
                    pass
                return {"done": True, "stop_reason": stop_reason}

            assert plan.tool_call is not None, "call_tool action requires a tool_call"
            result = self._invoke_tool(plan.tool_call, chunk)

            observation = {
                "iteration": iteration,
                "tool": result.tool,
                "ok": result.ok,
                "error": result.error,
                "summary": self._summarise_payload(result.payload),
            }

            partial: List[Dict[str, Any]] = []
            if result.ok and isinstance(result.payload, list):
                partial = [r for r in result.payload if isinstance(r, dict)]

            if self.run_context is not None and isinstance(iteration, int):
                try:
                    self.run_context.write_iteration(
                        iteration,
                        {
                            "plan": {
                                "thought": plan.thought,
                                "action": plan.action,
                                "tool_call": {
                                    "tool": plan.tool_call.tool,
                                    "args": plan.tool_call.args,
                                    "rationale": plan.tool_call.rationale,
                                },
                            },
                            "observation": observation,
                            "partial_added": len(partial),
                        },
                    )
                except Exception as exc:
                    LOGGER.warning("intermediate write failed: %s", exc)

            try:
                node_span.update(
                    output={
                        "tool": result.tool,
                        "ok": result.ok,
                        "partial_added": len(partial),
                    }
                )
            except Exception:
                pass

            return {"scratchpad": [observation], "partial_results": partial}


__all__ = ["ExecuteNode"]
