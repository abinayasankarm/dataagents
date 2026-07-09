from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ._safe_io import enforce_strict, safe_load_yaml, split_known_unknown


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = REPO_ROOT / "config"
DEFAULT_DATA_AGENT_CONFIG = DEFAULT_CONFIG_DIR / "data_agent.yaml"
DEFAULT_KB_INGEST_CONFIG = DEFAULT_CONFIG_DIR / "kb_ingest.yaml"
DEFAULT_KB_QUERY_CONFIG = DEFAULT_CONFIG_DIR / "kb_query.yaml"


@dataclass
class OutputField:
    name: str
    source: str
    default: Any = None

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("output_structure.fields[].name is required")
        if not self.source:
            raise ValueError("output_structure.fields[].source is required")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OutputField":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="output_structure.fields[]")
        return cls(**known)


@dataclass
class OutputStructure:
    fields: List[OutputField] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OutputStructure":
        raw = dict(data)
        raw_fields = raw.pop("fields", []) or []
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="output_structure")
        known["fields"] = [OutputField.from_dict(dict(f)) for f in raw_fields]
        return cls(**known)

    def apply(self, record: Mapping[str, Any]) -> Dict[str, Any]:
        if not self.fields:
            return dict(record)
        return {f.name: record.get(f.source, f.default) for f in self.fields}

    def apply_many(self, records: List[Mapping[str, Any]]) -> List[Dict[str, Any]]:
        return [self.apply(r) for r in records]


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
        if not self.collection:
            raise ValueError("qdrant: 'collection' is required")
        if not self.embedding_model:
            raise ValueError("qdrant: 'embedding_model' is required")
        if self.vector_size < 1:
            raise ValueError("qdrant: 'vector_size' must be >= 1")
        if not self.url and not self.path:
            raise ValueError("qdrant: one of 'url' or 'path' is required")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "QdrantSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="qdrant")
        return cls(**known)


@dataclass
class DataAgentConfig:
    model_name: str
    task: str
    source_path: str
    output_dir: str
    chunk_size: int = 500
    max_iterations: int = 25
    preview_rows: int = 3
    scratchpad_tail: int = 4
    stream: bool = False
    save_intermediates: bool = True

    def __post_init__(self) -> None:
        if not self.model_name:
            raise ValueError("data_agent: 'model_name' is required")
        if not self.task:
            raise ValueError("data_agent: 'task' is required")
        if not self.source_path:
            raise ValueError("data_agent: 'source_path' is required")
        if not self.output_dir:
            raise ValueError("data_agent: 'output_dir' is required")
        if self.chunk_size < 1:
            raise ValueError("data_agent: 'chunk_size' must be >= 1")
        if self.max_iterations < 1:
            raise ValueError("data_agent: 'max_iterations' must be >= 1")
        if self.preview_rows < 0:
            raise ValueError("data_agent: 'preview_rows' must be >= 0")
        if self.scratchpad_tail < 0:
            raise ValueError("data_agent: 'scratchpad_tail' must be >= 0")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DataAgentConfig":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="data_agent")
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "DataAgentConfig":
        raw = safe_load_yaml(path or DEFAULT_DATA_AGENT_CONFIG, label="data_agent")
        return cls.from_dict(raw)

    @property
    def output_root(self) -> Path:
        return Path(self.output_dir)

    @property
    def final_parquet(self) -> Path:
        return self.output_root / "final.parquet"

    @property
    def log_file(self) -> Path:
        return self.output_root / "run.log"

    @property
    def summary_file(self) -> Path:
        return self.output_root / "run_summary.json"

    @property
    def intermediate_dir(self) -> Path:
        return self.output_root / "intermediate"

    def to_agent_kwargs(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "task": self.task,
            "source_path": self.source_path,
            "output_dir": self.output_dir,
            "chunk_size": self.chunk_size,
            "max_iterations": self.max_iterations,
            "preview_rows": self.preview_rows,
            "scratchpad_tail": self.scratchpad_tail,
            "save_intermediates": self.save_intermediates,
        }

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class KBIngestIOSettings:
    input_parquet: str = ""
    characteristic_col: str = ""
    value_col: str = ""
    description_col: Optional[str] = None
    batch_size: int = 64

    def __post_init__(self) -> None:
        if not self.input_parquet:
            raise ValueError("kb_ingest.io: 'input_parquet' is required")
        if not self.characteristic_col:
            raise ValueError("kb_ingest.io: 'characteristic_col' is required")
        if not self.value_col:
            raise ValueError("kb_ingest.io: 'value_col' is required")
        if self.batch_size < 1:
            raise ValueError("kb_ingest.io: 'batch_size' must be >= 1")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBIngestIOSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="kb_ingest.io")
        return cls(**known)


@dataclass
class KBIngestConfig:
    output_dir: str = ""
    qdrant: QdrantSettings = field(default_factory=QdrantSettings)
    io: KBIngestIOSettings = field(default_factory=KBIngestIOSettings)
    output_structure: Optional[OutputStructure] = None

    def __post_init__(self) -> None:
        if not self.output_dir:
            raise ValueError("kb_ingest: 'output_dir' is required")
        if not isinstance(self.qdrant, QdrantSettings):
            raise TypeError("kb_ingest: 'qdrant' must be QdrantSettings")
        if not isinstance(self.io, KBIngestIOSettings):
            raise TypeError("kb_ingest: 'io' must be KBIngestIOSettings")
        if self.output_structure is not None and not isinstance(
            self.output_structure, OutputStructure
        ):
            raise TypeError(
                "kb_ingest: 'output_structure' must be OutputStructure or None"
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBIngestConfig":
        raw = dict(data)
        qdrant_raw = raw.pop("qdrant", {}) or {}
        io_raw = raw.pop("io", {}) or {}
        structure_raw = raw.pop("output_structure", None)
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="kb_ingest")
        known["qdrant"] = QdrantSettings.from_dict(qdrant_raw)
        known["io"] = KBIngestIOSettings.from_dict(io_raw)
        known["output_structure"] = (
            OutputStructure.from_dict(structure_raw)
            if structure_raw is not None
            else None
        )
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "KBIngestConfig":
        raw = safe_load_yaml(path or DEFAULT_KB_INGEST_CONFIG, label="kb_ingest")
        return cls.from_dict(raw)

    @property
    def output_root(self) -> Path:
        return Path(self.output_dir)

    @property
    def preview_json(self) -> Path:
        return self.output_root / "preview.json"

    @property
    def log_file(self) -> Path:
        return self.output_root / "run.log"

    @property
    def summary_file(self) -> Path:
        return self.output_root / "run_summary.json"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class KBQueryIOSettings:
    query_text: str = ""
    characteristic: str = ""
    top_k: int = 5

    def __post_init__(self) -> None:
        if not self.query_text:
            raise ValueError("kb_query.io: 'query_text' is required")
        if not self.characteristic:
            raise ValueError("kb_query.io: 'characteristic' is required")
        if self.top_k < 1:
            raise ValueError("kb_query.io: 'top_k' must be >= 1")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBQueryIOSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="kb_query.io")
        return cls(**known)


@dataclass
class KBQueryConfig:
    output_dir: str = ""
    qdrant: QdrantSettings = field(default_factory=QdrantSettings)
    io: KBQueryIOSettings = field(default_factory=KBQueryIOSettings)
    output_structure: Optional[OutputStructure] = None

    def __post_init__(self) -> None:
        if not self.output_dir:
            raise ValueError("kb_query: 'output_dir' is required")
        if not isinstance(self.qdrant, QdrantSettings):
            raise TypeError("kb_query: 'qdrant' must be QdrantSettings")
        if not isinstance(self.io, KBQueryIOSettings):
            raise TypeError("kb_query: 'io' must be KBQueryIOSettings")
        if self.output_structure is not None and not isinstance(
            self.output_structure, OutputStructure
        ):
            raise TypeError(
                "kb_query: 'output_structure' must be OutputStructure or None"
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBQueryConfig":
        raw = dict(data)
        qdrant_raw = raw.pop("qdrant", {}) or {}
        io_raw = raw.pop("io", {}) or {}
        structure_raw = raw.pop("output_structure", None)
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="kb_query")
        known["qdrant"] = QdrantSettings.from_dict(qdrant_raw)
        known["io"] = KBQueryIOSettings.from_dict(io_raw)
        known["output_structure"] = (
            OutputStructure.from_dict(structure_raw)
            if structure_raw is not None
            else None
        )
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "KBQueryConfig":
        raw = safe_load_yaml(path or DEFAULT_KB_QUERY_CONFIG, label="kb_query")
        return cls.from_dict(raw)

    @property
    def output_root(self) -> Path:
        return Path(self.output_dir)

    @property
    def matches_parquet(self) -> Path:
        return self.output_root / "matches.parquet"

    @property
    def log_file(self) -> Path:
        return self.output_root / "run.log"

    @property
    def summary_file(self) -> Path:
        return self.output_root / "run_summary.json"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_data_agent_config(path: Path | str | None = None) -> DataAgentConfig:
    return DataAgentConfig.from_yaml(path)


def load_kb_ingest_config(path: Path | str | None = None) -> KBIngestConfig:
    return KBIngestConfig.from_yaml(path)


def load_kb_query_config(path: Path | str | None = None) -> KBQueryConfig:
    return KBQueryConfig.from_yaml(path)


__all__ = [
    "DEFAULT_CONFIG_DIR",
    "DEFAULT_DATA_AGENT_CONFIG",
    "DEFAULT_KB_INGEST_CONFIG",
    "DEFAULT_KB_QUERY_CONFIG",
    "DataAgentConfig",
    "KBIngestConfig",
    "KBIngestIOSettings",
    "KBQueryConfig",
    "KBQueryIOSettings",
    "OutputField",
    "OutputStructure",
    "QdrantSettings",
    "REPO_ROOT",
    "load_data_agent_config",
    "load_kb_ingest_config",
    "load_kb_query_config",
]
