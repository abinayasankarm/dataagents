from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from ..config._safe_io import json_safe
from ..utils.logger import attach_file_handler, detach_file_handler


class RunContext:
    def __init__(
        self,
        output_dir: str | Path,
        *,
        run_name: str = "run",
        save_intermediates: bool = True,
        log_file_name: str = "run.log",
        summary_file_name: str = "run_summary.json",
        intermediate_dir_name: str = "intermediate",
    ) -> None:
        self.output_dir = Path(output_dir)
        self.run_name = run_name
        self.save_intermediates = bool(save_intermediates)
        self.log_file = self.output_dir / log_file_name
        self.summary_file = self.output_dir / summary_file_name
        self.intermediate_dir = self.output_dir / intermediate_dir_name
        self._handler: Optional[logging.Handler] = None
        self._loggers: List[logging.Logger] = []
        self._started_at: Optional[str] = None
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        if self.save_intermediates:
            self.intermediate_dir.mkdir(parents=True, exist_ok=True)

    def attach_loggers(self, loggers: Iterable[logging.Logger]) -> None:
        loggers_list = [l for l in loggers if isinstance(l, logging.Logger)]
        if not loggers_list:
            return
        self._loggers.extend(loggers_list)
        if self._handler is None:
            self._handler = attach_file_handler(loggers_list, self.log_file)
        else:
            for logger in loggers_list:
                if self._handler not in logger.handlers:
                    logger.addHandler(self._handler)

    def detach_loggers(self) -> None:
        if self._handler is None:
            return
        detach_file_handler(self._loggers, self._handler)
        self._handler = None
        self._loggers = []

    def start(self) -> None:
        self._started_at = _utc_now()

    def write_intermediate(self, name: str, payload: Any) -> Optional[Path]:
        if not self.save_intermediates:
            return None
        self.intermediate_dir.mkdir(parents=True, exist_ok=True)
        path = self.intermediate_dir / f"{name}.json"
        with path.open("w", encoding="utf-8") as fp:
            json.dump(json_safe(payload), fp, ensure_ascii=False, indent=2, default=str)
        return path

    def write_iteration(self, iteration: int, payload: Any) -> Optional[Path]:
        return self.write_intermediate(f"iter_{iteration:05d}", payload)

    def path(self, filename: str) -> Path:
        return self.output_dir / filename

    def write_json(self, filename: str, payload: Any) -> Path:
        target = self.output_dir / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fp:
            json.dump(json_safe(payload), fp, ensure_ascii=False, indent=2, default=str)
        return target

    def write_summary(self, summary: Mapping[str, Any]) -> Path:
        finished_at = _utc_now()
        payload: Dict[str, Any] = {
            "run_name": self.run_name,
            "started_at": self._started_at,
            "finished_at": finished_at,
            "output_dir": str(self.output_dir),
            "log_file": str(self.log_file),
            **dict(summary),
        }
        with self.summary_file.open("w", encoding="utf-8") as fp:
            json.dump(json_safe(payload), fp, ensure_ascii=False, indent=2, default=str)
        return self.summary_file

    def close(self, summary: Optional[Mapping[str, Any]] = None) -> None:
        if summary is not None:
            self.write_summary(summary)
        self.detach_loggers()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


__all__ = ["RunContext"]
