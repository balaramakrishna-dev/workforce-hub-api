import logging
import sys
from datetime import datetime
from pathlib import Path
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from typing import Optional

from app.core.config import settings


class LogConfig:
    """Logging configuration class."""

    # Log format patterns
    CONSOLE_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
    FILE_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s"
    JSON_FORMAT = '{"timestamp": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "function": "%(funcName)s", "line": %(lineno)d, "message": "%(message)s"}'

    # Date format
    DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

    # Log levels mapping
    LEVELS = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    def __init__(
        self,
        log_level: str = "INFO",
        log_dir: str = "logs",
        app_name: str = "app",
        enable_console: bool = True,
        enable_file: bool = True,
        max_bytes: int = 10 * 1024 * 1024,  # 10MB
        backup_count: int = 5,
    ):
        self.log_level = self.LEVELS.get(log_level.upper(), logging.INFO)
        self.log_dir = Path(log_dir)
        self.app_name = app_name
        self.enable_console = enable_console
        self.enable_file = enable_file
        self.max_bytes = max_bytes
        self.backup_count = backup_count

        # Create logs directory
        if self.enable_file:
            self.log_dir.mkdir(parents=True, exist_ok=True)

    def _get_console_handler(self) -> logging.StreamHandler:
        """Create console handler with colored output."""
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(self.log_level)
        handler.setFormatter(logging.Formatter(self.CONSOLE_FORMAT, self.DATE_FORMAT))
        return handler

    def _get_file_handler(self, filename: str) -> RotatingFileHandler:
        """Create rotating file handler."""
        log_file = self.log_dir / filename
        handler = RotatingFileHandler(
            log_file,
            maxBytes=self.max_bytes,
            backupCount=self.backup_count,
            encoding="utf-8",
        )
        handler.setLevel(self.log_level)
        handler.setFormatter(logging.Formatter(self.FILE_FORMAT, self.DATE_FORMAT))
        return handler

    def _get_error_file_handler(self) -> RotatingFileHandler:
        """Create separate error log handler."""
        log_file = self.log_dir / "error.log"
        handler = RotatingFileHandler(
            log_file,
            maxBytes=self.max_bytes,
            backupCount=self.backup_count,
            encoding="utf-8",
        )
        handler.setLevel(logging.ERROR)
        handler.setFormatter(logging.Formatter(self.FILE_FORMAT, self.DATE_FORMAT))
        return handler

    def get_logger(self, name: Optional[str] = None) -> logging.Logger:
        """Get a configured logger instance."""
        logger = logging.getLogger(name or self.app_name)
        logger.setLevel(self.log_level)

        # Avoid duplicate handlers
        if logger.handlers:
            return logger

        if self.enable_console:
            logger.addHandler(self._get_console_handler())

        if self.enable_file:
            logger.addHandler(self._get_file_handler(f"{self.app_name}.log"))
            logger.addHandler(self._get_error_file_handler())

        # Prevent propagation to root logger
        logger.propagate = False

        return logger


def setup_logging() -> logging.Logger:
    """Initialize and configure application logging."""
    log_config = LogConfig(
        log_level=settings.LOG_LEVEL,
        log_dir=settings.LOG_DIR,
        app_name=settings.APP_NAME or "project_management",
        enable_console=True,
        enable_file=settings.LOG_TO_FILE,
    )

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_config.log_level)

    # Clear existing handlers
    root_logger.handlers.clear()

    # Add handlers to root logger
    if log_config.enable_console:
        root_logger.addHandler(log_config._get_console_handler())

    if log_config.enable_file:
        root_logger.addHandler(log_config._get_file_handler("app.log"))
        root_logger.addHandler(log_config._get_error_file_handler())

    # Configure third-party loggers
    _configure_third_party_loggers()

    # Get application logger
    app_logger = log_config.get_logger("app")
    app_logger.info(f"Logging initialized | Level: {settings.LOG_LEVEL} | Environment: {settings.ENVIRONMENT}")

    return app_logger


def _configure_third_party_loggers():
    """Configure logging levels for third-party libraries."""
    # Reduce noise from third-party libraries
    logging.getLogger("uvicorn").setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance for a specific module.

    Usage:
        from app.core.logging import get_logger
        logger = get_logger(__name__)
        logger.info("This is an info message")
    """
    return logging.getLogger(name)
