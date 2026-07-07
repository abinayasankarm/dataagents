from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from ._safe_io import enforce_strict, safe_load_yaml, split_known_unknown


DEFAULT_DATA_AGENT_CONFIG = Path(__file__).resolve().parent / "data_agent.yaml"


@dataclass
class DataAgentConfig:
    model_name: str
    task: str
    source_path: str
    sink_path: Optional[str] = None
    chunk_size: int = 500
    max_iterations: int = 25
    preview_rows: int = 3
    scratchpad_tail: int = 4
    stream: bool = False

    def __post_init__(self) -> None:
        if not self.model_name:
            raise ValueError("data_agent config: 'model_name' is required")
        if not self.task:
            raise ValueError("data_agent config: 'task' is required")
        if not self.source_path:
            raise ValueError("data_agent config: 'source_path' is required")
        if self.chunk_size < 1:
            raise ValueError("data_agent config: 'chunk_size' must be >= 1")
        if self.max_iterations < 1:
            raise ValueError("data_agent config: 'max_iterations' must be >= 1")
        if self.preview_rows < 0:
            raise ValueError("data_agent config: 'preview_rows' must be >= 0")
        if self.scratchpad_tail < 0:
            raise ValueError("data_agent config: 'scratchpad_tail' must be >= 0")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DataAgentConfig":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="data_agent config")
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "DataAgentConfig":
        raw = safe_load_yaml(path or DEFAULT_DATA_AGENT_CONFIG, label="data_agent config")
        return cls.from_dict(raw)

    def to_agent_kwargs(self) -> Dict[str, Any]:
        keys = (
            "model_name",
            "task",
            "source_path",
            "sink_path",
            "chunk_size",
            "max_iterations",
            "preview_rows",
            "scratchpad_tail",
        )
        return {k: getattr(self, k) for k in keys}

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_data_agent_config(path: Path | str | None = None) -> DataAgentConfig:
    return DataAgentConfig.from_yaml(path)


__all__ = ["DataAgentConfig", "DEFAULT_DATA_AGENT_CONFIG", "load_data_agent_config"]
