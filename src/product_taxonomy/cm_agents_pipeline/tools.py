"""Pluggable tool registry for the ReAct Data Agent.

Every tool is a plain Python callable that receives:

* ``chunk`` - the current list of records (``list[dict]``)
* ``**kwargs`` - keyword arguments proposed by the planner LLM

and returns any JSON-serialisable payload. The wrapping ``Tool`` object captures
the metadata the planner needs to choose the tool intelligently.

The registry is intentionally minimal so downstream users can:

* register their own tools with ``@registry.register(...)``,
* override the built-in tools by re-registering the same name, or
* pass a fresh ``ToolRegistry`` to ``DataAgent`` for isolated pipelines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd


ToolFn = Callable[..., Any]


@dataclass
class Tool:
    """A named tool with a JSON-schema-like description for LLM planning."""

    name: str
    description: str
    fn: ToolFn
    args_schema: Dict[str, str] = field(default_factory=dict)

    def run(self, chunk: List[Dict[str, Any]], **kwargs: Any) -> Any:
        return self.fn(chunk=chunk, **kwargs)

    def as_prompt_spec(self) -> str:
        """Human/LLM-readable one-liner used inside the planner prompt."""

        arg_block = (
            ", ".join(f"{k}: {v}" for k, v in self.args_schema.items())
            if self.args_schema
            else "no args"
        )
        return f"- {self.name}({arg_block}) -> {self.description}"


class ToolRegistry:
    """Small in-memory registry mapping tool name -> ``Tool``."""

    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}

    def register(
        self,
        name: str,
        description: str,
        args_schema: Optional[Dict[str, str]] = None,
    ) -> Callable[[ToolFn], ToolFn]:
        """Decorator: ``@registry.register("my_tool", "does X", {"arg1": "str"})``."""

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

    def names(self) -> List[str]:
        return sorted(self._tools)

    def catalog(self) -> str:
        """Formatted catalog string for prompting the planner LLM."""

        if not self._tools:
            return "(no tools registered)"
        return "\n".join(self._tools[name].as_prompt_spec() for name in self.names())


# ---------------------------------------------------------------------------
# Built-in tools - safe defaults for tabular / product-description data.
# Users can override any of these by re-registering the same name.
# ---------------------------------------------------------------------------


def build_default_registry() -> ToolRegistry:
    """Return a registry pre-populated with generic long-data tools."""

    registry = ToolRegistry()

    @registry.register(
        "profile_chunk",
        "Return simple statistics (row count, column set, null counts) for the current chunk.",
        args_schema={},
    )
    def profile_chunk(chunk: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not chunk:
            return {"row_count": 0, "columns": [], "null_counts": {}}
        df = pd.DataFrame(chunk)
        return {
            "row_count": int(len(df)),
            "columns": list(df.columns),
            "null_counts": {c: int(df[c].isna().sum()) for c in df.columns},
            "dtypes": {c: str(df[c].dtype) for c in df.columns},
        }

    @registry.register(
        "filter_records",
        "Keep only records where the given column contains any of the provided substrings (case-insensitive).",
        args_schema={"column": "str", "contains_any": "list[str]"},
    )
    def filter_records(
        chunk: List[Dict[str, Any]],
        column: str,
        contains_any: List[str],
    ) -> List[Dict[str, Any]]:
        needles = [str(n).lower() for n in (contains_any or [])]
        filtered: List[Dict[str, Any]] = []
        for record in chunk:
            hay = str(record.get(column, "")).lower()
            if any(n in hay for n in needles):
                filtered.append(record)
        return filtered

    @registry.register(
        "filter_by_condition",
        "Filter records where a column has a specific value, range, or null status.",
        args_schema={"column": "str", "value": "Any", "match_type": "str (exact|contains|greater|less|null)"},
    )
    def filter_by_condition(
        chunk: List[Dict[str, Any]],
        column: str,
        value: Any = None,
        match_type: str = "exact",
    ) -> List[Dict[str, Any]]:
        """Filter with multiple comparison strategies."""
        filtered = []
        for record in chunk:
            col_val = record.get(column)
            if match_type == "exact" and col_val == value:
                filtered.append(record)
            elif match_type == "contains" and value and str(value).lower() in str(col_val).lower():
                filtered.append(record)
            elif match_type == "greater" and col_val is not None and col_val > value:
                filtered.append(record)
            elif match_type == "less" and col_val is not None and col_val < value:
                filtered.append(record)
            elif match_type == "null" and col_val is None:
                filtered.append(record)
        return filtered

    @registry.register(
        "deduplicate_records",
        "Remove duplicate records based on specified columns (keeps first occurrence).",
        args_schema={"columns": "list[str] (use empty for all columns)"},
    )
    def deduplicate_records(
        chunk: List[Dict[str, Any]],
        columns: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Remove duplicates efficiently."""
        if not chunk:
            return []
        df = pd.DataFrame(chunk)
        subset = columns if columns else None
        df_dedup = df.drop_duplicates(subset=subset)
        return df_dedup.to_dict(orient="records")

    @registry.register(
        "select_columns",
        "Project every record to the given subset of columns.",
        args_schema={"columns": "list[str]"},
    )
    def select_columns(
        chunk: List[Dict[str, Any]],
        columns: List[str],
    ) -> List[Dict[str, Any]]:
        cols = list(columns or [])
        if not cols:
            return chunk
        return [{c: r.get(c) for c in cols if c in r} for r in chunk]

    @registry.register(
        "annotate_records",
        "Add a constant key/value pair to every record in the chunk (useful for tagging batches).",
        args_schema={"key": "str", "value": "Any"},
    )
    def annotate_records(
        chunk: List[Dict[str, Any]],
        key: str,
        value: Any,
    ) -> List[Dict[str, Any]]:
        return [{**r, key: value} for r in chunk]

    @registry.register(
        "validate_records",
        "Check records for quality: non-null required columns, valid formats, etc.",
        args_schema={"required_columns": "list[str]"},
    )
    def validate_records(
        chunk: List[Dict[str, Any]],
        required_columns: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Validate records and return quality metrics."""
        if not chunk:
            return {"total": 0, "valid": 0, "invalid": 0, "errors": []}

        required = required_columns or []
        valid_count = 0
        errors = []

        for idx, record in enumerate(chunk):
            is_valid = True
            for col in required:
                if col not in record or record[col] is None or str(record[col]).strip() == "":
                    errors.append(f"Row {idx}: Missing required column '{col}'")
                    is_valid = False
                    break
            if is_valid:
                valid_count += 1

        return {
            "total": len(chunk),
            "valid": valid_count,
            "invalid": len(chunk) - valid_count,
            "error_count": len(errors),
            "sample_errors": errors[:5],
        }

    @registry.register(
        "batch_transform",
        "Apply a simple transformation to all records (e.g., convert, rename, normalize fields).",
        args_schema={"operation": "str (uppercase|lowercase|trim|replace)", "column": "str", "replacement": "Any"},
    )
    def batch_transform(
        chunk: List[Dict[str, Any]],
        operation: str,
        column: str,
        replacement: Any = None,
    ) -> List[Dict[str, Any]]:
        """Transform records in batch."""
        result = []
        for record in chunk:
            r_copy = dict(record)
            val = r_copy.get(column)
            if val is not None:
                if operation == "uppercase":
                    r_copy[column] = str(val).upper()
                elif operation == "lowercase":
                    r_copy[column] = str(val).lower()
                elif operation == "trim":
                    r_copy[column] = str(val).strip()
                elif operation == "replace" and replacement is not None:
                    r_copy[column] = replacement
            result.append(r_copy)
        return result

    @registry.register(
        "write_parquet",
        "Append the current chunk to a parquet sink (creates the file on first call).",
        args_schema={"path": "str"},
    )
    def write_parquet(chunk: List[Dict[str, Any]], path: str) -> Dict[str, Any]:
        if not chunk:
            return {"written": 0, "path": path}

        sink = Path(path)
        sink.parent.mkdir(parents=True, exist_ok=True)
        df_new = pd.DataFrame(chunk)

        if sink.exists():
            df_existing = pd.read_parquet(sink)
            df_new = pd.concat([df_existing, df_new], ignore_index=True)

        df_new.to_parquet(sink, index=False)
        return {"written": int(len(chunk)), "path": str(sink)}

    @registry.register(
        "export_sample",
        "Export a sample of current records to JSON for inspection.",
        args_schema={"max_records": "int (default: 10)"},
    )
    def export_sample(
        chunk: List[Dict[str, Any]],
        max_records: int = 10,
    ) -> Dict[str, Any]:
        """Export sample records for inspection."""
        sample = chunk[:max_records]
        return {
            "sample_size": len(sample),
            "total_chunk_size": len(chunk),
            "records": sample,
        }

    return registry


__all__ = ["Tool", "ToolFn", "ToolRegistry", "build_default_registry"]
