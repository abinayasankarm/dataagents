from pathlib import Path
import logging

__all__ = ["set_logger"]


def set_logger(name: str, log_file: str, level: int = logging.INFO) -> logging.Logger:
    """
    Create and return a logger writing to log_file and to the console.
    
    - Ensures parent directories for log_file exist.
    - Avoids adding duplicate handlers if called multiple times for same logger.

    Example:
        from product_taxonomy.utils.logger import set_logger
        logger = set_logger("product_taxonomy", "logs/product_taxonomy.log")
        logger.info("started")
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # If handler already exists assume the Handler on Public Dataset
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
