from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


ToolFn = Callable[..., Any]


@dataclass
class Tool:
    name: str
    description: str
    fn: ToolFn
    args_schema: Dict[str, str] = field(default_factory=dict)

    def run(self, chunk: List[Dict[str, Any]], **kwargs: Any) -> Any:
        return self.fn(chunk=chunk, **kwargs)

    def as_prompt_spec(self) -> str:
        arg_block = (
            ", ".join(f"{k}: {v}" for k, v in self.args_schema.items())
            if self.args_schema
            else "no args"
        )
        return f"- {self.name}({arg_block}) -> {self.description}"


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}

    def register(
        self,
        name: str,
        description: str,
        args_schema: Optional[Dict[str, str]] = None,
    ) -> Callable[[ToolFn], ToolFn]:
        def decorator(fn: ToolFn) -> ToolFn:
            self._tools[name] = Tool(
                name=name,
                description=description,
                fn=fn,
                args_schema=args_schema or {},
            )
            return fn

        return decorator

    def add(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            raise KeyError(
                f"Tool '{name}' is not registered. Available: {sorted(self._tools)}"
            )
        return self._tools[name]

    def has(self, name: str) -> bool:
        return name in self._tools

    def names(self) -> List[str]:
        return sorted(self._tools)

    def catalog(self) -> str:
        if not self._tools:
            return "(no tools registered)"
        return "\n".join(self._tools[name].as_prompt_spec() for name in self.names())


__all__ = ["Tool", "ToolFn", "ToolRegistry"]
