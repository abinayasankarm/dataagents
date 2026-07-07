from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Mapping

from ._safe_io import enforce_strict, safe_load_yaml, split_known_unknown


DEFAULT_TESTING_CONFIG = Path(__file__).resolve().parent / "testing.yaml"


@dataclass
class TestingConfig:
    filename: str
    verbose: bool = False

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TestingConfig":
        known, unknown = split_known_unknown(cls, data)
        enforce_strict(cls, unknown, label="testing config")
        if not known.get("filename"):
            raise ValueError("testing config: 'filename' is required")
        return cls(**known)

    @classmethod
    def from_yaml(cls, path: Path | str | None = None) -> "TestingConfig":
        raw = safe_load_yaml(path or DEFAULT_TESTING_CONFIG, label="testing config")
        return cls.from_dict(raw)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


__all__ = ["DEFAULT_TESTING_CONFIG", "TestingConfig"]
