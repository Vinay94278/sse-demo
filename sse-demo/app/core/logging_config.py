"""
logging_config.py
-----------------
Configures structured logging for the application.
A single call to setup_logging() is made at startup.
"""

import logging
import sys

from app.core.settings import settings


def setup_logging() -> None:
    log_format = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    logging.basicConfig(
        level=settings.log_level.upper(),
        format=log_format,
        stream=sys.stdout,
    )
    # Suppress noisy third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
