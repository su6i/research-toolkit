"""
Shared logger for research-toolkit.
Level controlled via RESEARCH_TOOLKIT_LOG_LEVEL env var (default: INFO).
"""
import logging
import os
import sys


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    level_name = os.getenv("RESEARCH_TOOLKIT_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(level)
    handler.setFormatter(
        logging.Formatter("%(levelname)s  %(name)s — %(message)s")
    )

    logger.setLevel(level)
    logger.addHandler(handler)
    logger.propagate = False
    return logger
