from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ..cm_agents_pipeline.cm_pipeline import FixedPipeline
from ..cm_agents_pipeline.llm_predictor import LLMCharacteristicPredictor
from ..cm_agents_pipeline.qdrant_retriever import QdrantKnowledgeBase
from ..cm_agents_pipeline.scrutinizer import CandidateScrutinizer, ScrutinizerConfig
from ._safe_io import (
    enforce_strict,
    mask_secret,
    safe_load_yaml,
    split_known_unknown,
    validate_url_scheme,
)


DEFAULT_PIPELINE_CONFIG = Path(__file__).resolve().parent / "fixed_pipeline.yaml"


@dataclass
class QdrantSettings:
    collection: str = "product_characteristics"
    embedding_model: str = "text-embedding-3-small"
    vector_size: int = 1536
    url: Optional[str] = None
    api_key: Optional[str] = None
    path: Optional[str] = None
    distance: str = "Cosine"

    def __post_init__(self) -> None:
        if self.vector_size < 1:
            raise ValueError("qdrant.vector_size must be >= 1")
        if not self.collection:
            raise ValueError("qdrant.collection is required")
        if not self.embedding_model:
            raise ValueError("qdrant.embedding_model is required")
        validate_url_scheme(self.url, label="qdrant.url")

    def __repr__(self) -> str:
        return (
            f"QdrantSettings(collection={self.collection!r}, "
            f"embedding_model={self.embedding_model!r}, "
            f"vector_size={self.vector_size}, url={self.url!r}, "
            f"api_key={mask_secret(self.api_key)!r}, "
            f"path={self.path!r}, distance={self.distance!r})"
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "QdrantSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="qdrant")
        return cls(**known)

    def to_dict(self, *, redact: bool = True) -> Dict[str, Any]:
        d = asdict(self)
        if redact and d.get("api_key"):
            d["api_key"] = mask_secret(d["api_key"])
        return d


@dataclass
class LLMSettings:
    model_name: str = "gpt-4o-mini"

    def __post_init__(self) -> None:
        if not self.model_name:
            raise ValueError("llm.model_name is required")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LLMSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="llm")
        return cls(**known)


@dataclass
class ScrutinizerSettings:
    min_score: float = 0.0
    max_candidates: int = 5
    dedupe: bool = True
    query_boost: float = 0.05

    def __post_init__(self) -> None:
        if self.max_candidates < 1:
            raise ValueError("scrutinizer.max_candidates must be >= 1")
        if self.query_boost < 0:
            raise ValueError("scrutinizer.query_boost must be >= 0")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ScrutinizerSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="pipeline.scrutinizer")
        return cls(**known)

    def to_scrutinizer_config(self) -> ScrutinizerConfig:
        return ScrutinizerConfig(**asdict(self))


@dataclass
class PipelineSettings:
    characteristics: List[str] = field(default_factory=list)
    top_k: int = 5
    scrutinizer: ScrutinizerSettings = field(default_factory=ScrutinizerSettings)

    def __post_init__(self) -> None:
        if not self.characteristics:
            raise ValueError("pipeline.characteristics must not be empty")
        if self.top_k < 1:
            raise ValueError("pipeline.top_k must be >= 1")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PipelineSettings":
        raw = dict(data)
        scrut = raw.pop("scrutinizer", {}) or {}
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="pipeline")
        known["scrutinizer"] = ScrutinizerSettings.from_dict(scrut)
        return cls(**known)


@dataclass
class CandidateColumns:
    characteristic: str = "characteristic"
    value: str = "value"
    description: Optional[str] = "description"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CandidateColumns":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="io.candidate_columns")
        return cls(**known)


@dataclass
class IOSettings:
    candidates_parquet: Optional[str] = None
    candidate_columns: CandidateColumns = field(default_factory=CandidateColumns)
    input_parquet: Optional[str] = None
    description_col: str = "product_description"
    output_parquet: Optional[str] = None
    prefix: str = "predicted_"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "IOSettings":
        raw = dict(data)
        cols = raw.pop("candidate_columns", {}) or {}
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="io")
        known["candidate_columns"] = CandidateColumns.from_dict(cols)
        return cls(**known)


@dataclass
class FixedPipelineConfig:
    qdrant: QdrantSettings = field(default_factory=QdrantSettings)
    llm: LLMSettings = field(default_factory=LLMSettings)
    pipeline: PipelineSettings = field(
        default_factory=lambda: PipelineSettings(characteristics=["_placeholder"])
    )
    io: IOSettings = field(default_factory=IOSettings)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "FixedPipelineConfig":
        raw = dict(data)
        qdrant_raw = raw.pop("qdrant", {}) or {}
        llm_raw = raw.pop("llm", {}) or {}
        pipeline_raw = raw.pop("pipeline", {}) or {}
        io_raw = raw.pop("io", {}) or {}
        enforce_strict(cls, list(raw.keys()), label="fixed_pipeline config")
        return cls(
            qdrant=QdrantSettings.from_dict(qdrant_raw),
            llm=LLMSettings.from_dict(llm_raw),
            pipeline=PipelineSettings.from_dict(pipeline_raw),
            io=IOSettings.from_dict(io_raw),
        )

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "FixedPipelineConfig":
        raw = safe_load_yaml(path or DEFAULT_PIPELINE_CONFIG, label="fixed_pipeline config")
        return cls.from_dict(raw)

    def to_dict(self, *, redact: bool = True) -> Dict[str, Any]:
        d = asdict(self)
        if redact:
            d["qdrant"] = self.qdrant.to_dict(redact=True)
        return d

    def build_pipeline(self) -> FixedPipeline:
        kb = QdrantKnowledgeBase(
            collection=self.qdrant.collection,
            embedding_model=self.qdrant.embedding_model,
            vector_size=self.qdrant.vector_size,
            url=self.qdrant.url,
            api_key=self.qdrant.api_key,
            path=self.qdrant.path,
            distance=self.qdrant.distance,
        )
        predictor = LLMCharacteristicPredictor(model_name=self.llm.model_name)
        scrutinizer = CandidateScrutinizer(self.pipeline.scrutinizer.to_scrutinizer_config())
        return FixedPipeline(
            knowledge_base=kb,
            predictor=predictor,
            characteristics=list(self.pipeline.characteristics),
            top_k=self.pipeline.top_k,
            scrutinizer=scrutinizer,
        )


def load_fixed_pipeline_config(path: Path | str | None = None) -> FixedPipelineConfig:
    return FixedPipelineConfig.from_yaml(path)


def build_fixed_pipeline(config: FixedPipelineConfig) -> FixedPipeline:
    return config.build_pipeline()


__all__ = [
    "CandidateColumns",
    "DEFAULT_PIPELINE_CONFIG",
    "FixedPipelineConfig",
    "IOSettings",
    "LLMSettings",
    "PipelineSettings",
    "QdrantSettings",
    "ScrutinizerSettings",
    "build_fixed_pipeline",
    "load_fixed_pipeline_config",
]
