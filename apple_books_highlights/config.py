from __future__ import annotations

import json
import logging
from pathlib import Path

from .models import AppConfig

APP_DIR_NAME = "apple-books-highlights-to-notes"

APPLE_BOOKS_BASE_DIR = (
    Path.home() / "Library" / "Containers" / "com.apple.iBooksX" / "Data" / "Documents"
)
DEFAULT_ANNOTATIONS_DIR = APPLE_BOOKS_BASE_DIR / "AEAnnotation"
DEFAULT_LIBRARY_DIR = APPLE_BOOKS_BASE_DIR / "BKLibrary"

DEFAULT_CONFIG_DIR = Path.home() / ".config" / APP_DIR_NAME
DEFAULT_CONFIG_PATH = DEFAULT_CONFIG_DIR / "config.json"
DEFAULT_LOG_PATH = DEFAULT_CONFIG_DIR / "app.log"


def configure_logging(
    *,
    verbose: bool = False,
    log_path: Path | None = DEFAULT_LOG_PATH,
) -> logging.Logger:
    """Configure application logging cleanly without duplicating handlers."""
    logger = logging.getLogger("apple_books_highlights")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False

    # Reset existing handlers so repeated invocations (e.g. tests) stay clean.
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s] %(message)s"
    )

    if log_path is not None:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except OSError:
            # Never crash if the log directory is read-only.
            pass

    if verbose:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(logging.DEBUG)
        stream_handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
        logger.addHandler(stream_handler)

    return logger


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> AppConfig | None:
    """Load saved Apple Notes configuration from JSON (with legacy config.conf fallback)."""
    if config_path.exists():
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

        account = str(raw.get("account", "")).strip()
        folder = str(raw.get("folder", "")).strip()
        if account and folder:
            return AppConfig(account=account, folder=folder)
        return None

    # Optional migration from legacy two-line config.conf in the current directory.
    legacy_path = Path.cwd() / "config.conf"
    if legacy_path.exists():
        try:
            lines = [
                line.strip()
                for line in legacy_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        except OSError:
            return None
        if len(lines) >= 2:
            return AppConfig(account=lines[0], folder=lines[1])

    return None


def save_config(config: AppConfig, config_path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Atomically save Apple Notes configuration as JSON."""
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {"account": config.account, "folder": config.folder},
        indent=2,
        ensure_ascii=False,
    )
    tmp_path = config_path.with_suffix(config_path.suffix + ".tmp")
    tmp_path.write_text(payload + "\n", encoding="utf-8")
    tmp_path.replace(config_path)
