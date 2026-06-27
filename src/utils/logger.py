"""src/utils/logger.py — Configure and return a project-wide logger."""

import sys
from pathlib import Path

from loguru import logger


def setup_logger(level: str = "INFO", log_file: str | None = None) -> None:
    """Configure loguru with console and optional file sink."""
    logger.remove()
    logger.add(sys.stdout, level=level, colorize=True, format="<green>{time:HH:mm:ss}</green> | <level>{level}</level> | {message}")

    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        logger.add(log_file, level=level, rotation="10 MB", retention="7 days")


def get_logger():
    """Return the configured loguru logger instance."""
    return logger
