from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from ._safe_io import enforce_strict, safe_load_yaml, split_known_unknown
from .config_kb_ingest_cli import OutputField, OutputStructure


DEFAULT_KB_QUERY_CLI_CONFIG = Path(__file__).resolve().parent / "kb_query_cli.yaml"


@dataclass
class KBQueryQdrantSettings:
    collection: str = "product_characteristics"
    embedding_model: str = "text-embedding-3-small"
    vector_size: int = 1536
    url: Optional[str] = None
    api_key: Optional[str] = None
    path: Optional[str] = None
    distance: str = "Cosine"

    def __post_init__(self) -> None:
        if not self.collection:
            raise ValueError("kb_query_cli.qdrant: 'collection' is required")
        if not self.embedding_model:
            raise ValueError("kb_query_cli.qdrant: 'embedding_model' is required")
        if self.vector_size < 1:
            raise ValueError("kb_query_cli.qdrant: 'vector_size' must be >= 1")
        if not self.url and not self.path:
            raise ValueError("kb_query_cli.qdrant: one of 'url' or 'path' is required")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBQueryQdrantSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="kb_query_cli.qdrant")
        return cls(**known)


@dataclass
class KBQueryIOSettings:
    query_text: str = ""
    characteristic: str = ""
    top_k: int = 5
    output_parquet: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.query_text:
            raise ValueError("kb_query_cli.io: 'query_text' is required")
        if not self.characteristic:
            raise ValueError("kb_query_cli.io: 'characteristic' is required")
        if self.top_k < 1:
            raise ValueError("kb_query_cli.io: 'top_k' must be >= 1")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBQueryIOSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="kb_query_cli.io")
        return cls(**known)


@dataclass
class KBQueryCLIConfig:
    qdrant: KBQueryQdrantSettings = field(default_factory=KBQueryQdrantSettings)
    io: KBQueryIOSettings = field(default_factory=KBQueryIOSettings)
    output_structure: Optional[OutputStructure] = None

    def __post_init__(self) -> None:
        if not isinstance(self.qdrant, KBQueryQdrantSettings):
            raise TypeError("kb_query_cli: 'qdrant' must be KBQueryQdrantSettings")
        if not isinstance(self.io, KBQueryIOSettings):
            raise TypeError("kb_query_cli: 'io' must be KBQueryIOSettings")
        if self.output_structure is not None and not isinstance(
            self.output_structure, OutputStructure
        ):
            raise TypeError(
                "kb_query_cli: 'output_structure' must be OutputStructure or None"
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KBQueryCLIConfig":
        raw = dict(data)
        qdrant_raw = raw.pop("qdrant", {}) or {}
        io_raw = raw.pop("io", {}) or {}
        structure_raw = raw.pop("output_structure", None)
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="kb_query_cli config")
        known["qdrant"] = KBQueryQdrantSettings.from_dict(qdrant_raw)
        known["io"] = KBQueryIOSettings.from_dict(io_raw)
        known["output_structure"] = (
            OutputStructure.from_dict(structure_raw)
            if structure_raw is not None
            else None
        )
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "KBQueryCLIConfig":
        raw = safe_load_yaml(
            path or DEFAULT_KB_QUERY_CLI_CONFIG, label="kb_query_cli config"
        )
        return cls.from_dict(raw)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_kb_query_cli_config(path: Path | str | None = None) -> KBQueryCLIConfig:
    return KBQueryCLIConfig.from_yaml(path)


__all__ = [
    "DEFAULT_KB_QUERY_CLI_CONFIG",
    "KBQueryCLIConfig",
    "KBQueryIOSettings",
    "KBQueryQdrantSettings",
    "OutputField",
    "OutputStructure",
    "load_kb_query_cli_config",
]
