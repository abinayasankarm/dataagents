from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from ._safe_io import json_safe


@dataclass
class TestingResult:
    filename: str
    verbose: bool

    @classmethod
    def from_config(cls, config: Any) -> "TestingResult":
        return cls(filename=str(config.filename), verbose=bool(config.verbose))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        return (
            "=" * 60
            + "\nTESTING PIPELINE\n"
            + "=" * 60
            + f"\nFilename : {self.filename}"
            + f"\nVerbose  : {self.verbose}\n"
            + "=" * 60
        )


@dataclass
class RetrieverRunResult:
    input_parquet: str
    query_text: str
    output_parquet: Optional[str]
    match_count: int
    matches: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_run(
        cls,
        input_parquet: str,
        query_text: str,
        output_parquet: Optional[str],
        matches: List[Dict[str, Any]],
    ) -> "RetrieverRunResult":
        return cls(
            input_parquet=input_parquet,
            query_text=query_text,
            output_parquet=output_parquet,
            match_count=len(matches),
            matches=list(matches),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        header = "=" * 60 + "\nRETRIEVER PIPELINE RESULTS\n" + "=" * 60
        body = (
            f"Input parquet  : {self.input_parquet}"
            f"\nQuery text     : {self.query_text}"
            f"\nOutput parquet : {self.output_parquet or '(none)'}"
            f"\nMatches        : {self.match_count}"
        )
        preview_lines = []
        for i, m in enumerate(self.matches[:5], 1):
            snippet = str(json_safe(m))
            if len(snippet) > 240:
                snippet = snippet[:240] + "..."
            preview_lines.append(f"  {i}. {snippet}")
        preview = "\n".join(preview_lines)
        return f"{header}\n{body}\n{'-' * 60}\n{preview}\n{'=' * 60}"


@dataclass
class DataAgentRunResult:
    iterations: int
    cursor: int
    total_rows: int
    stop_reason: str
    partial_results_count: int
    sink_path: Optional[str]

    @classmethod
    def from_state(cls, state: Mapping[str, Any]) -> "DataAgentRunResult":
        return cls(
            iterations=int(state.get("iteration") or 0),
            cursor=int(state.get("cursor") or 0),
            total_rows=int(state.get("total_rows") or 0),
            stop_reason=str(state.get("stop_reason") or ""),
            partial_results_count=len(state.get("partial_results", []) or []),
            sink_path=state.get("sink_path"),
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
            + f"\nSink            : {self.sink_path or '(none)'}\n"
            + "=" * 60
        )


@dataclass
class FixedPipelineIndexResult:
    collection: str
    embedding_model: str
    rows_written: int
    source_parquet: str

    @classmethod
    def from_run(
        cls,
        collection: str,
        embedding_model: str,
        rows_written: int,
        source_parquet: str,
    ) -> "FixedPipelineIndexResult":
        return cls(
            collection=collection,
            embedding_model=embedding_model,
            rows_written=int(rows_written),
            source_parquet=source_parquet,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        return (
            "=" * 60
            + "\nFIXED PIPELINE - KB INDEXING\n"
            + "=" * 60
            + f"\nCollection      : {self.collection}"
            + f"\nEmbedding model : {self.embedding_model}"
            + f"\nRows written    : {self.rows_written}"
            + f"\nSource parquet  : {self.source_parquet}\n"
            + "=" * 60
        )


@dataclass
class FixedPipelinePredictionResult:
    rows_processed: int
    characteristics: List[str]
    top_k: int
    model_name: str
    output_parquet: Optional[str]
    sample_row: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_run(
        cls,
        rows_processed: int,
        characteristics: List[str],
        top_k: int,
        model_name: str,
        output_parquet: Optional[str],
        sample_row: Optional[Dict[str, Any]] = None,
    ) -> "FixedPipelinePredictionResult":
        safe_sample = json_safe(dict(sample_row or {}))
        return cls(
            rows_processed=int(rows_processed),
            characteristics=list(characteristics),
            top_k=int(top_k),
            model_name=model_name,
            output_parquet=output_parquet,
            sample_row=safe_sample if isinstance(safe_sample, dict) else {},
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        return (
            "=" * 60
            + "\nFIXED PIPELINE - PREDICTION\n"
            + "=" * 60
            + f"\nRows processed  : {self.rows_processed}"
            + f"\nCharacteristics : {self.characteristics}"
            + f"\nTop-K           : {self.top_k}"
            + f"\nModel           : {self.model_name}"
            + f"\nOutput parquet  : {self.output_parquet or '(none)'}"
            + f"\nSample row      : {self.sample_row}\n"
            + "=" * 60
        )


@dataclass
class KBIngestRunResult:
    collection: str
    rows_written: int
    input_parquet: str
    preview: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_run(
        cls,
        collection: str,
        rows_written: int,
        input_parquet: str,
        preview: Optional[List[Dict[str, Any]]] = None,
    ) -> "KBIngestRunResult":
        return cls(
            collection=collection,
            rows_written=int(rows_written),
            input_parquet=input_parquet,
            preview=[dict(json_safe(r) or {}) if isinstance(r, dict) else {} for r in (preview or [])],
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def render(self) -> str:
        header = "=" * 60 + "\nKB INGEST\n" + "=" * 60
        body = (
            f"Collection     : {self.collection}"
            f"\nRows written   : {self.rows_written}"
            f"\nInput parquet  : {self.input_parquet}"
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
    output_parquet: Optional[str]
    match_count: int
    matches: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_run(
        cls,
        collection: str,
        query_text: str,
        characteristic: str,
        top_k: int,
        output_parquet: Optional[str],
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
            output_parquet=output_parquet,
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
            f"\nOutput parquet : {self.output_parquet or '(none)'}"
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
    "FixedPipelineIndexResult",
    "FixedPipelinePredictionResult",
    "KBIngestRunResult",
    "KBQueryRunResult",
    "RetrieverRunResult",
    "TestingResult",
]
