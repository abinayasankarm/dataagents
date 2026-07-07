from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from ._safe_io import enforce_strict, safe_load_yaml, split_known_unknown


DEFAULT_RETRIEVER_CLI_CONFIG = Path(__file__).resolve().parent / "retriever_cli.yaml"


@dataclass
class RetrieverIOSettings:
    input_parquet: str = ""
    query_text: str = ""
    output_parquet: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RetrieverIOSettings":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="retriever_cli.io")
        return cls(**known)


@dataclass
class RetrieverCLIConfig:
    retriever_config_path: str = ""
    io: RetrieverIOSettings = field(default_factory=RetrieverIOSettings)

    def __post_init__(self) -> None:
        if not self.retriever_config_path:
            raise ValueError("retriever_cli config: 'retriever_config_path' is required")
        if not self.io.input_parquet:
            raise ValueError("retriever_cli config: 'io.input_parquet' is required")
        if not self.io.query_text:
            raise ValueError("retriever_cli config: 'io.query_text' is required")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RetrieverCLIConfig":
        raw = dict(data)
        io_raw = raw.pop("io", {}) or {}
        known, unknown = split_known_unknown(cls, raw)
        enforce_strict(cls, unknown, label="retriever_cli config")
        known["io"] = RetrieverIOSettings.from_dict(io_raw)
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "RetrieverCLIConfig":
        raw = safe_load_yaml(path or DEFAULT_RETRIEVER_CLI_CONFIG, label="retriever_cli config")
        return cls.from_dict(raw)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


__all__ = [
    "DEFAULT_RETRIEVER_CLI_CONFIG",
    "RetrieverCLIConfig",
    "RetrieverIOSettings",
]
