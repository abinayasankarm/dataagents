"""ReAct-style Data Agent template for long / chunked data processing.

Loop shape
----------

::

    +---------+     +--------+     +----------+     +-----------+
    |  READ   | --> |  PLAN  | --> |  EXECUTE | --> |  REFLECT  |
    +---------+     +--------+     +----------+     +-----+-----+
         ^                                                |
         |                                                v
         +------------------- next chunk ------------- more? --> FINALIZE

* **READ**    - pull the next ``chunk_size`` rows from the source (parquet/csv/jsonl).
* **PLAN**    - LLM returns an ``AgentPlan`` deciding which tool to call.
* **EXECUTE** - run the chosen tool on the chunk, appending to the scratchpad
                and (optionally) to ``partial_results``.
* **REFLECT** - decide whether to load another chunk or finalise.
* **FINALIZE** - flush aggregated partial_results to the sink, if configured.

The agent is designed as a **template**: subclass it, or override the planner /
tool registry to specialise behaviour for a specific use case (classification,
enrichment, extraction, dedup, etc.). See ``examples`` in the module docstring
below.

Minimal usage
-------------

::

    from product_taxonomy.cm_agents_pipeline import DataAgent

    agent = DataAgent(
        model_name="gpt-4o-mini",
        task="Filter to shampoo products, tag them with brand, and write to sink.",
        source_path="data/products.parquet",
        sink_path="data/products.tagged.parquet",
        chunk_size=500,
    )
    final_state = agent.run()
    print(final_state["stop_reason"])
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import pandas as pd
from ..utils.helpers import count_rows, create_default_llm_factory, load_chunk
from ..utils.logger import set_logger
from .state import AgentPlan, DataAgentState, ToolCall, ToolResult
from .tools import ToolRegistry, build_default_registry


LOGGER = set_logger("product_taxonomy.data_agent", "logs/data_agent.log")


PLANNER_SYSTEM_PROMPT = """You are a highly accurate data-processing ReAct agent operating on ONE chunk of a
long dataset at a time. Your goal is to process data systematically and efficiently.

EXECUTION LOOP: Read (already done) -> Plan (this step) -> Execute (runtime will execute your tool choice).

You must return a JSON object matching this EXACT schema:
{{
  "thought": "<detailed reasoning about the current chunk: what you observe, patterns, relevant info>",
  "action": "call_tool" | "finish",
  "tool_call": {{
    "tool": "<one of the registered tool names>",
    "args": {{...}},
    "rationale": "<explain why this tool is the best choice now>"
  }},
  "stop_reason": "<only when action == 'finish': e.g., 'task_complete', 'no_more_relevant_data'>"
}}

TASK DESCRIPTION:
{task}

AVAILABLE TOOLS (use ONLY these):
{tools}

CURRENT CHUNK ANALYSIS:
- Preview (first {preview_rows} rows):
{preview}

EXECUTION HISTORY (recent observations from last {scratchpad_tail} operations):
{scratchpad}

PROGRESS: Iteration {iteration} of {max_iterations}

CRITICAL RULES:
1. ALWAYS return valid JSON ONLY. No prose before or after JSON.
2. Verify the tool name exists in AVAILABLE TOOLS before choosing it.
3. Ensure tool args match the expected schema for the chosen tool.
4. If chunk is empty or irrelevant, use profile_chunk to record it and continue.
5. Only choose "finish" when: (a) task is truly complete, (b) no more data, or (c) irrecoverable error.
6. Use "thought" to show your reasoning - this helps verify accuracy.
7. Maximize progress per iteration - choose the most impactful tool for this chunk.
"""


# DataAgent - Main Agent Class
class DataAgent:
    """ReAct-style agent that reads long data in chunks and processes it via tools.

    Parameters
    ----------
    model_name:
        Any langchain-compatible model identifier (e.g. ``"gpt-4o-mini"``,
        ``"anthropic:claude-3-5-sonnet-latest"``).
    task:
        Natural-language description of what the agent should achieve. This is
        injected into the planner prompt on every iteration.
    source_path:
        Input parquet/csv/jsonl file to iterate over.
    sink_path:
        Optional output parquet path. When provided, ``finalize`` flushes the
        accumulated ``partial_results`` to disk.
    chunk_size:
        Number of rows to load per iteration. Keep small enough to fit in the
        LLM context, e.g. 100-2000 rows depending on schema width.
    max_iterations:
        Safety cap. The graph exits with ``stop_reason='max_iterations'`` when
        exceeded.
    tools:
        Optional ``ToolRegistry``. When omitted, ``build_default_registry()``
        is used.
    llm_factory:
        Optional factory ``(model_name) -> callable(prompt) -> str``. Handy for
        unit tests - return a stub that yields deterministic JSON plans.
    preview_rows / scratchpad_tail:
        Amount of context surfaced to the planner prompt.
    """

    def __init__(
        self,
        *,
        model_name: str,
        task: str,
        source_path: str,
        sink_path: Optional[str] = None,
        chunk_size: int = 500,
        max_iterations: int = 25,
        tools: Optional[ToolRegistry] = None,
        llm_factory: Optional[Callable[[str], Callable[[str], str]]] = None,
        preview_rows: int = 3,
        scratchpad_tail: int = 4,
    ) -> None:
        self.model_name = model_name
        self.task = task
        self.source_path = source_path
        self.sink_path = sink_path
        self.chunk_size = chunk_size
        self.max_iterations = max_iterations
        self.tools = tools or build_default_registry()
        self.preview_rows = preview_rows
        self.scratchpad_tail = scratchpad_tail

        factory = llm_factory or create_default_llm_factory
        self._llm_call = factory(model_name)

        self._graph = self._build_graph()


    # Graph construction
    def _build_graph(self):
        try:
            from langgraph.graph import END, START, StateGraph
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "langgraph is required to build the DataAgent graph. Install "
                "langgraph>=1.2.6 or override _build_graph in a subclass."
            ) from exc

        graph: Any = StateGraph(DataAgentState)
        graph.add_node("read", self._node_read)
        graph.add_node("plan", self._node_plan)
        graph.add_node("execute", self._node_execute)
        graph.add_node("reflect", self._node_reflect)
        graph.add_node("finalize", self._node_finalize)

        graph.add_edge(START, "read")
        graph.add_conditional_edges(
            "read",
            self._route_after_read,
            {"plan": "plan", "finalize": "finalize"},
        )
        graph.add_edge("plan", "execute")
        graph.add_edge("execute", "reflect")
        graph.add_conditional_edges(
            "reflect",
            self._route_after_reflect,
            {"read": "read", "finalize": "finalize"},
        )
        graph.add_edge("finalize", END)

        return graph.compile()

    # Nodes
    def _node_read(self, state: DataAgentState) -> Dict[str, Any]:
        cursor = int(state.get("cursor", 0) or 0)
        chunk_size = int(state.get("chunk_size", self.chunk_size))
        source_path = state.get("source_path", self.source_path)

        chunk = load_chunk(source_path, cursor, chunk_size)
        LOGGER.info(
            "read chunk source=%s cursor=%d size=%d rows=%d",
            source_path,
            cursor,
            chunk_size,
            len(chunk),
        )
        return {"chunk": chunk}

    def _node_plan(self, state: DataAgentState) -> Dict[str, Any]:
        chunk = state.get("chunk", []) or []
        scratchpad = state.get("scratchpad", []) or []
        iteration = int(state.get("iteration", 0) or 0)

        prompt = PLANNER_SYSTEM_PROMPT.format(
            task=state.get("task", self.task),
            tools=self.tools.catalog(),
            preview_rows=self.preview_rows,
            preview=json.dumps(chunk[: self.preview_rows], default=str, indent=2),
            scratchpad_tail=self.scratchpad_tail,
            scratchpad=json.dumps(
                scratchpad[-self.scratchpad_tail :], default=str, indent=2
            ),
            iteration=iteration,
            max_iterations=int(state.get("max_iterations", self.max_iterations)),
        )

        raw = self._llm_call(prompt)
        plan = self._parse_plan(raw)
        LOGGER.info(
            "planner iter=%d action=%s tool=%s",
            iteration,
            plan.action,
            plan.tool_call.tool if plan.tool_call else "-",
        )
        return {"plan": plan, "iteration": iteration + 1}

    def _node_execute(self, state: DataAgentState) -> Dict[str, Any]:
        plan: Optional[AgentPlan] = state.get("plan")
        chunk = state.get("chunk", []) or []

        if plan is None or plan.action == "finish":
            return {"done": True, "stop_reason": plan.stop_reason if plan else "no_plan"}

        assert plan.tool_call is not None, "call_tool action requires a tool_call"
        tool_call: ToolCall = plan.tool_call

        # Validate tool exists
        if tool_call.tool not in self.tools._tools:
            LOGGER.error(
                "Tool '%s' not found. Available tools: %s",
                tool_call.tool,
                sorted(self.tools._tools),
            )
            result = ToolResult(
                tool=tool_call.tool,
                ok=False,
                error=f"Tool '{tool_call.tool}' not registered",
            )
        else:
            try:
                tool = self.tools.get(tool_call.tool)
                # Validate and sanitize arguments
                args = tool_call.args or {}
                payload = tool.run(chunk, **args)
                result = ToolResult(tool=tool_call.tool, ok=True, payload=payload)
                LOGGER.debug(
                    "Tool '%s' executed successfully with args: %s",
                    tool_call.tool,
                    list(args.keys()),
                )
            except TypeError as e:
                # Likely invalid argument types/names
                LOGGER.error("Tool '%s' argument error: %s", tool_call.tool, str(e))
                result = ToolResult(
                    tool=tool_call.tool,
                    ok=False,
                    error=f"Argument error: {str(e)}",
                )
            except Exception as exc:  # noqa: BLE001
                LOGGER.exception("Tool '%s' execution failed", tool_call.tool)
                result = ToolResult(tool=tool_call.tool, ok=False, error=str(exc))

        observation = {
            "iteration": state.get("iteration"),
            "tool": result.tool,
            "ok": result.ok,
            "error": result.error,
            "summary": self._summarise_payload(result.payload),
        }

        partial: List[Dict[str, Any]] = []
        if result.ok and isinstance(result.payload, list):
            partial = [r for r in result.payload if isinstance(r, dict)]

        return {"scratchpad": [observation], "partial_results": partial}

    def _node_reflect(self, state: DataAgentState) -> Dict[str, Any]:
        cursor = int(state.get("cursor", 0) or 0)
        chunk = state.get("chunk", []) or []
        new_cursor = cursor + len(chunk)
        return {"cursor": new_cursor}

    def _node_finalize(self, state: DataAgentState) -> Dict[str, Any]:
        sink = state.get("sink_path") or self.sink_path
        partials = state.get("partial_results", []) or []

        if sink and partials:
            path = Path(sink)
            path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(partials).to_parquet(path, index=False)
            LOGGER.info("finalize wrote rows=%d sink=%s", len(partials), path)

        return {"done": True, "stop_reason": state.get("stop_reason") or "completed"}

    # Routers
    def _route_after_read(self, state: DataAgentState) -> str:
        chunk = state.get("chunk", []) or []
        iteration = int(state.get("iteration", 0) or 0)
        max_iter = int(state.get("max_iterations", self.max_iterations))

        if not chunk:
            return "finalize"
        if iteration >= max_iter:
            return "finalize"
        return "plan"

    def _route_after_reflect(self, state: DataAgentState) -> str:
        if state.get("done"):
            return "finalize"

        cursor = int(state.get("cursor", 0) or 0)
        total = int(state.get("total_rows", 0) or 0)
        iteration = int(state.get("iteration", 0) or 0)
        max_iter = int(state.get("max_iterations", self.max_iterations))

        if total and cursor >= total:
            return "finalize"
        if iteration >= max_iter:
            return "finalize"
        return "read"

    # Helpers
    @staticmethod
    def _summarise_payload(payload: Any) -> Any:
        if isinstance(payload, list):
            return {"kind": "list", "len": len(payload)}
        if isinstance(payload, dict):
            return {"kind": "dict", "keys": list(payload.keys())}
        return {"kind": type(payload).__name__, "value": str(payload)[:200]}

    @staticmethod
    def _parse_plan(raw: str) -> AgentPlan:
        """Robust JSON extraction with multiple fallback strategies for accuracy."""

        text = raw.strip()

        # Strategy 1: Direct JSON parsing
        try:
            data = json.loads(text)
            return AgentPlan.model_validate(data)
        except (json.JSONDecodeError, ValueError):
            pass

        # Strategy 2: Extract JSON from fenced code blocks
        if "```" in text:
            blocks = text.split("```")
            for block in blocks:
                block = block.strip()
                if block.startswith("json"):
                    block = block[4:].strip()
                if block.startswith("{"):
                    try:
                        data = json.loads(block)
                        return AgentPlan.model_validate(data)
                    except (json.JSONDecodeError, ValueError):
                        continue

        # Strategy 3: Find JSON object boundaries and extract
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            json_candidate = text[start:end + 1]
            try:
                data = json.loads(json_candidate)
                return AgentPlan.model_validate(data)
            except (json.JSONDecodeError, ValueError):
                pass

        # Strategy 4: Try to fix common JSON issues
        cleaned = text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:].strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()

        try:
            data = json.loads(cleaned)
            return AgentPlan.model_validate(data)
        except (json.JSONDecodeError, ValueError):
            pass

        # Fallback: Return error plan
        LOGGER.error("Failed to parse plan from LLM output: %s", raw[:500])
        return AgentPlan(
            thought="LLM returned unparseable response",
            action="finish",
            stop_reason="parse_error",
        )
    
    # Public API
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

    def run(self, extra_state: Optional[Dict[str, Any]] = None) -> DataAgentState:
        """Execute the ReAct loop end-to-end and return the terminal state."""

        state: DataAgentState = self.initial_state()
        if extra_state:
            state.update(extra_state)  # type: ignore[arg-type]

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
        return final

    def stream(self, extra_state: Optional[Dict[str, Any]] = None):
        """Yield ``(node_name, state_delta)`` pairs while the graph executes.

        Useful for long-running jobs where you want to log progress per iteration.
        """

        state: DataAgentState = self.initial_state()
        if extra_state:
            state.update(extra_state)  # type: ignore[arg-type]

        for event in self._graph.stream(
            state,
            config={"recursion_limit": max(50, self.max_iterations * 6)},
        ):
            for node_name, delta in event.items():
                yield node_name, delta


__all__ = ["DataAgent"]
