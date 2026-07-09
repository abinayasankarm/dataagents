from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable, Optional


__all__ = [
    "attach_file_handler",
    "detach_file_handler",
    "set_logger",
]


def set_logger(name: str, log_file: str, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(level)

    if logger.handlers:
        return logger

    log_path = Path(log_file)
    if log_path.parent:
        log_path.parent.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    fh = logging.FileHandler(str(log_path), encoding="utf-8")
    fh.setLevel(level)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    sh = logging.StreamHandler()
    sh.setLevel(level)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    logger.propagate = False
    return logger


def attach_file_handler(
    loggers: logging.Logger | Iterable[logging.Logger],
    log_file: str | Path,
    level: int = logging.INFO,
    fmt: Optional[str] = None,
) -> logging.FileHandler:
    log_path = Path(log_file)
    if log_path.parent:
        log_path.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        fmt or "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    handler = logging.FileHandler(str(log_path), encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(formatter)

    for logger in _iter_loggers(loggers):
        logger.addHandler(handler)
    return handler


def detach_file_handler(
    loggers: logging.Logger | Iterable[logging.Logger],
    handler: logging.Handler,
) -> None:
    for logger in _iter_loggers(loggers):
        if handler in logger.handlers:
            logger.removeHandler(handler)
    try:
        handler.close()
    except Exception:
        pass


def _iter_loggers(
    loggers: logging.Logger | Iterable[logging.Logger],
) -> Iterable[logging.Logger]:
    if isinstance(loggers, logging.Logger):
        yield loggers
        return
    for item in loggers:
        if isinstance(item, logging.Logger):
            yield item
