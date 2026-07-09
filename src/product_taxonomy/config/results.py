from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from ._safe_io import json_safe


@dataclass
class DataAgentRunResult:
    iterations: int
    cursor: int
    total_rows: int
    stop_reason: str
    partial_results_count: int
    sink_path: Optional[str]
    output_dir: Optional[str]

    @classmethod
    def from_state(
        cls,
        state: Mapping[str, Any],
        output_dir: Optional[str] = None,
    ) -> "DataAgentRunResult":
        return cls(
            iterations=int(state.get("iteration") or 0),
            cursor=int(state.get("cursor") or 0),
            total_rows=int(state.get("total_rows") or 0),
            stop_reason=str(state.get("stop_reason") or ""),
            partial_results_count=len(state.get("partial_results", []) or []),
            sink_path=state.get("sink_path"),
            output_dir=output_dir,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        return (
            "=" * 60
            + "\nDATA AGENT RUN\n"
            + "=" * 60
            + f"\nIterations      : {self.iterations}"
            + f"\nCursor          : {self.cursor}"
            + f"\nTotal rows      : {self.total_rows}"
            + f"\nStop reason     : {self.stop_reason}"
            + f"\nPartial results : {self.partial_results_count}"
            + f"\nOutput dir      : {self.output_dir or '(none)'}"
            + f"\nSink parquet    : {self.sink_path or '(none)'}\n"
            + "=" * 60
        )


@dataclass
class KBIngestRunResult:
    collection: str
    rows_written: int
    input_parquet: str
    output_dir: str
    preview_path: Optional[str] = None
    preview: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_run(
        cls,
        collection: str,
        rows_written: int,
        input_parquet: str,
        output_dir: str,
        preview_path: Optional[str] = None,
        preview: Optional[List[Dict[str, Any]]] = None,
    ) -> "KBIngestRunResult":
        return cls(
            collection=collection,
            rows_written=int(rows_written),
            input_parquet=input_parquet,
            output_dir=output_dir,
            preview_path=preview_path,
            preview=[
                dict(json_safe(r) or {}) if isinstance(r, dict) else {}
                for r in (preview or [])
            ],
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        header = "=" * 60 + "\nKB INGEST\n" + "=" * 60
        body = (
            f"Collection     : {self.collection}"
            f"\nRows written   : {self.rows_written}"
            f"\nInput parquet  : {self.input_parquet}"
            f"\nOutput dir     : {self.output_dir}"
            f"\nPreview json   : {self.preview_path or '(none)'}"
            f"\nPreview rows   : {len(self.preview)}"
        )
        preview_lines: List[str] = []
        for i, r in enumerate(self.preview[:5], 1):
            snippet = str(json_safe(r))
            if len(snippet) > 240:
                snippet = snippet[:240] + "..."
            preview_lines.append(f"  {i}. {snippet}")
        preview = "\n".join(preview_lines)
        return f"{header}\n{body}\n{'-' * 60}\n{preview}\n{'=' * 60}"


@dataclass
class KBQueryRunResult:
    collection: str
    query_text: str
    characteristic: str
    top_k: int
    output_dir: str
    matches_parquet: Optional[str]
    match_count: int
    matches: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_run(
        cls,
        collection: str,
        query_text: str,
        characteristic: str,
        top_k: int,
        output_dir: str,
        matches_parquet: Optional[str],
        matches: List[Dict[str, Any]],
    ) -> "KBQueryRunResult":
        safe_matches = [
            dict(json_safe(m) or {}) if isinstance(m, dict) else {}
            for m in (matches or [])
        ]
        return cls(
            collection=collection,
            query_text=query_text,
            characteristic=characteristic,
            top_k=int(top_k),
            output_dir=output_dir,
            matches_parquet=matches_parquet,
            match_count=len(safe_matches),
            matches=safe_matches,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        header = "=" * 60 + "\nKB QUERY\n" + "=" * 60
        body = (
            f"Collection     : {self.collection}"
            f"\nQuery text     : {self.query_text}"
            f"\nCharacteristic : {self.characteristic}"
            f"\nTop-K          : {self.top_k}"
            f"\nOutput dir     : {self.output_dir}"
            f"\nMatches parquet: {self.matches_parquet or '(none)'}"
            f"\nMatches        : {self.match_count}"
        )
        preview_lines: List[str] = []
        for i, m in enumerate(self.matches[:5], 1):
            snippet = str(json_safe(m))
            if len(snippet) > 240:
                snippet = snippet[:240] + "..."
            preview_lines.append(f"  {i}. {snippet}")
        preview = "\n".join(preview_lines)
        return f"{header}\n{body}\n{'-' * 60}\n{preview}\n{'=' * 60}"


__all__ = [
    "DataAgentRunResult",
    "KBIngestRunResult",
    "KBQueryRunResult",
]
