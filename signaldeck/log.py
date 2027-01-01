"""One logger for the whole project."""

import sys

from loguru import logger as log

from signaldeck import config

__all__ = ["log"]

log.remove()
log.add(sys.stderr, level=config.LOG_LEVEL, format="{time:HH:mm:ss} {level:<7} {message}")
