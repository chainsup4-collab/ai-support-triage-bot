# Structured JSON logging setup
import logging
import sys
import json
from datetime import datetime
from typing import Any, Dict
from pythonjsonlogger import jsonlogger

from app.config import get_settings

settings = get_settings()


class CustomJsonFormatter(jsonlogger.JsonFormatter):
    """Custom JSON formatter with standard fields"""

    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]):
        super().add_fields(log_record, record, message_dict)

        # Standard fields
        log_record["timestamp"] = datetime.utcnow().isoformat() + "Z"
        log_record["level"] = record.levelname
        log_record["logger"] = record.name
        log_record["service"] = settings.APP_NAME
        log_record["version"] = settings.APP_VERSION

        # Move message to standard field
        if "message" in log_record:
            log_record["event"] = log_record.pop("message")


def setup_logging(level: str = "INFO"):
    """Configure structured JSON logging"""
    log_level = getattr(logging, level.upper(), logging.INFO)

    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Clear existing handlers
    root_logger.handlers.clear()

    # Console handler with JSON formatter
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(CustomJsonFormatter())
    root_logger.addHandler(handler)

    # Suppress noisy loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("redis").setLevel(logging.WARNING)
    logging.getLogger("rq.worker").setLevel(logging.INFO)


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance with structured logging helpers"""
    logger = logging.getLogger(name)

    # Add convenience methods for structured logging
    def log_event(event: str, level: int = logging.INFO, **kwargs):
        logger.log(level, event, extra=kwargs)

    logger.log_event = log_event
    logger.info_event = lambda event, **kwargs: log_event(event, logging.INFO, **kwargs)
    logger.warning_event = lambda event, **kwargs: log_event(event, logging.WARNING, **kwargs)
    logger.error_event = lambda event, **kwargs: log_event(event, logging.ERROR, **kwargs)

    return logger