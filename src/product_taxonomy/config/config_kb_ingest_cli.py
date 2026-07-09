from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ._safe_io import enforce_strict, safe_load_yaml, split_known_unknown


DEFAULT_KB_INGEST_CLI_CONFIG = Path(__file__).resolve().parent / "kb_ingest_cli.yaml"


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
class KBIngestQdrantSettings:
    collection: str = "product_characteristics"
    embedding_model: str = "text-embedding-3-small"
    vector_size: int = 1536
    url: Optional[str] = None
    api_key: Optional[str] = None
    path: Optional[str] = None
    distance: str = "Cosine"

    def __post_init__(self) -> None:
        if not self.collection:
            raise ValueError("kb_ingest_cli.qdrant: 'collection' is required")
        if not self.embedding_model:
            raise ValueError("kb_ingest_cli.qdrant: 'embedding_model' is required")
        if self.vector_size < 1:
            raise ValueError("kb_ingest_cli.qdrant: 'vector_size' must be >= 1")
        if not self.url and not self.path:
            raise ValueError("kb_ingest_cli.qdrant: one of 'url' or 'path' is required")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBIngestQdrantSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="kb_ingest_cli.qdrant")
        return cls(**known)


@dataclass
class KBIngestIOSettings:
    input_parquet: str = ""
    characteristic_col: str = ""
    value_col: str = ""
    description_col: Optional[str] = None
    batch_size: int = 64

    def __post_init__(self) -> None:
        if not self.input_parquet:
            raise ValueError("kb_ingest_cli.io: 'input_parquet' is required")
        if not self.characteristic_col:
            raise ValueError("kb_ingest_cli.io: 'characteristic_col' is required")
        if not self.value_col:
            raise ValueError("kb_ingest_cli.io: 'value_col' is required")
        if self.batch_size < 1:
            raise ValueError("kb_ingest_cli.io: 'batch_size' must be >= 1")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBIngestIOSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="kb_ingest_cli.io")
        return cls(**known)


@dataclass
class KBIngestCLIConfig:
    qdrant: KBIngestQdrantSettings = field(default_factory=KBIngestQdrantSettings)
    io: KBIngestIOSettings = field(default_factory=KBIngestIOSettings)
    output_structure: Optional[OutputStructure] = None

    def __post_init__(self) -> None:
        if not isinstance(self.qdrant, KBIngestQdrantSettings):
            raise TypeError("kb_ingest_cli: 'qdrant' must be KBIngestQdrantSettings")
        if not isinstance(self.io, KBIngestIOSettings):
            raise TypeError("kb_ingest_cli: 'io' must be KBIngestIOSettings")
        if self.output_structure is not None and not isinstance(
            self.output_structure, OutputStructure
        ):
            raise TypeError(
                "kb_ingest_cli: 'output_structure' must be OutputStructure or None"
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBIngestCLIConfig":
        raw = dict(data)
        qdrant_raw = raw.pop("qdrant", {}) or {}
        io_raw = raw.pop("io", {}) or {}
        structure_raw = raw.pop("output_structure", None)
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="kb_ingest_cli config")
        known["qdrant"] = KBIngestQdrantSettings.from_dict(qdrant_raw)
        known["io"] = KBIngestIOSettings.from_dict(io_raw)
        known["output_structure"] = (
            OutputStructure.from_dict(structure_raw)
            if structure_raw is not None
            else None
        )
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "KBIngestCLIConfig":
        raw = safe_load_yaml(
            path or DEFAULT_KB_INGEST_CLI_CONFIG, label="kb_ingest_cli config"
        )
        return cls.from_dict(raw)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_kb_ingest_cli_config(path: Path | str | None = None) -> KBIngestCLIConfig:
    return KBIngestCLIConfig.from_yaml(path)


__all__ = [
    "DEFAULT_KB_INGEST_CLI_CONFIG",
    "KBIngestCLIConfig",
    "KBIngestIOSettings",
    "KBIngestQdrantSettings",
    "OutputField",
    "OutputStructure",
    "load_kb_ingest_cli_config",
]
