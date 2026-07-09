from __future__ import annotations

import json
from typing import Any, Callable, Dict, Optional

from ...utils.logger import set_logger
from ..monitoring import AgentMonitor
from ..state import AgentPlan, DataAgentState
from ..tools import ToolRegistry


LOGGER = set_logger("product_taxonomy.node.plan", "logs/data_agent.log")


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


class PlanNode:
    def __init__(
        self,
        task: str,
        tools: ToolRegistry,
        llm_call: Callable[[str], str],
        max_iterations: int,
        preview_rows: int = 3,
        scratchpad_tail: int = 4,
        monitor: Optional[AgentMonitor] = None,
    ) -> None:
        self.task = task
        self.tools = tools
        self.llm_call = llm_call
        self.max_iterations = max_iterations
        self.preview_rows = preview_rows
        self.scratchpad_tail = scratchpad_tail
        self.monitor = monitor or AgentMonitor(enabled=False)

    def _build_prompt(self, state: DataAgentState) -> str:
        chunk = state.get("chunk", []) or []
        scratchpad = state.get("scratchpad", []) or []
        iteration = int(state.get("iteration", 0) or 0)
        return PLANNER_SYSTEM_PROMPT.format(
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

    def __call__(self, state: DataAgentState) -> Dict[str, Any]:
        iteration = int(state.get("iteration", 0) or 0)
        prompt = self._build_prompt(state)
        with self.monitor.node_span(
            "plan",
            input={"iteration": iteration, "prompt_len": len(prompt)},
        ) as span:
            raw = self.llm_call(prompt)
            plan = self._parse_plan(raw)
            try:
                span.update(
                    output={
                        "action": plan.action,
                        "tool": plan.tool_call.tool if plan.tool_call else None,
                        "stop_reason": plan.stop_reason,
                    }
                )
            except Exception:  # noqa: BLE001
                pass
            LOGGER.info(
                "planner iter=%d action=%s tool=%s",
                iteration,
                plan.action,
                plan.tool_call.tool if plan.tool_call else "-",
            )
        return {"plan": plan, "iteration": iteration + 1}

    @staticmethod
    def _parse_plan(raw: str) -> AgentPlan:
        text = (raw or "").strip()

        try:
            data = json.loads(text)
            return AgentPlan.model_validate(data)
        except (json.JSONDecodeError, ValueError):
            pass

        if "```" in text:
            for block in text.split("```"):
                block = block.strip()
                if block.startswith("json"):
                    block = block[4:].strip()
                if block.startswith("{"):
                    try:
                        data = json.loads(block)
                        return AgentPlan.model_validate(data)
                    except (json.JSONDecodeError, ValueError):
                        continue

        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            candidate = text[start : end + 1]
            try:
                data = json.loads(candidate)
                return AgentPlan.model_validate(data)
            except (json.JSONDecodeError, ValueError):
                pass

        cleaned = text
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:].strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()
        try:
            data = json.loads(cleaned)
            return AgentPlan.model_validate(data)
        except (json.JSONDecodeError, ValueError):
            pass

        LOGGER.error("Failed to parse plan from LLM output: %s", (raw or "")[:500])
        return AgentPlan(
            thought="LLM returned unparseable response",
            action="finish",
            stop_reason="parse_error",
        )


__all__ = ["PlanNode", "PLANNER_SYSTEM_PROMPT"]
