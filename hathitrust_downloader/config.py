"""Application paths, defaults, logging, and small shared utilities."""
from __future__ import annotations

import logging
import os
import secrets
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent.parent


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", APP_DIR))
    return base / name


HTML_PATH = resource_path("web/index.html")
DEFAULT_PROXY = "127.0.0.1:7897"
DEFAULT_SAVE_DIR = r"C:\Downloads\HathiTrust"
API_TOKEN = secrets.token_urlsafe(32)
BOOTSTRAP_TOKEN = secrets.token_urlsafe(32)
MAX_PAGE_COUNT = 10000
MAX_IMAGE_BYTES = 50 * 1024 * 1024
MANIFEST_NAME = ".hathitrust-task.json"
APP_CONFIG_DIR = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / "HathiTrust Downloader"
SETTINGS_PATH = APP_CONFIG_DIR / "settings.json"
LOG_DIR = APP_CONFIG_DIR / "logs"
APP_LOG_PATH = LOG_DIR / "app.log"
BROWSER_PROFILE_DIR = APP_CONFIG_DIR / "browser-profile"
MIN_FREE_SPACE_BYTES = 200 * 1024 * 1024
WEBVIEW_WINDOW: Any = None
DEFAULT_SETTINGS = {
    "language": "zh-CN",
    "theme": "light",
    "default_save_dir": DEFAULT_SAVE_DIR,
    "auto_open_folder": False,
    "proxy_enabled": True,
    "proxy": DEFAULT_PROXY,
    "proxy_type": "HTTP",
    "page_range": "1-500",
    "save_format": "pdf",
    "quality": "300",
    "interval": 3,
    "retry_count": 3,
    "retry_interval": 5,
    "merge_pdf": True,
}


def setup_file_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("hathitrust_downloader")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(APP_LOG_PATH, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


APP_LOGGER = setup_file_logger()

def now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")
