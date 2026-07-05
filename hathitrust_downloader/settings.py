"""Persistent application settings and manifest summary services."""
from __future__ import annotations

import contextlib
import json
import os
from typing import Any

from .config import (
    APP_CONFIG_DIR,
    DEFAULT_PROXY,
    DEFAULT_SAVE_DIR,
    DEFAULT_SETTINGS,
    MANIFEST_NAME,
    SETTINGS_PATH,
)
from .manifest import failed_pages_from_manifest, read_manifest
from .parser import book_folder_path, parse_input_to_config, parse_page_range, validate_save_dir

def load_settings() -> dict[str, Any]:
    settings = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        with contextlib.suppress(Exception):
            loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                settings.update(loaded)
    settings["language"] = settings.get("language") if settings.get("language") in {"zh-CN", "en"} else "zh-CN"
    settings["theme"] = settings.get("theme") if settings.get("theme") in {"light", "dark", "system"} else "light"
    settings["default_save_dir"] = str(settings.get("default_save_dir") or DEFAULT_SAVE_DIR)
    settings["auto_open_folder"] = bool(settings.get("auto_open_folder"))
    settings["proxy_enabled"] = bool(settings.get("proxy_enabled"))
    settings["proxy"] = str(settings.get("proxy") or DEFAULT_PROXY)
    settings["proxy_type"] = str(settings.get("proxy_type") or "HTTP").upper()
    if settings["proxy_type"] not in {"HTTP", "SOCKS5"}:
        settings["proxy_type"] = "HTTP"
    settings["page_range"] = str(settings.get("page_range") or DEFAULT_SETTINGS["page_range"])
    settings["save_format"] = str(settings.get("save_format") or "pdf").lower()
    if settings["save_format"] not in {"pdf", "jpg", "png"}:
        settings["save_format"] = "pdf"
    settings["quality"] = str(settings.get("quality") or "300")
    if settings["quality"] not in {"300", "600"}:
        settings["quality"] = "300"
    try:
        parse_page_range(settings["page_range"])
    except ValueError:
        settings["page_range"] = DEFAULT_SETTINGS["page_range"]
    for key, default, minimum, maximum, cast in (
        ("interval", 3, 0, 60, float),
        ("retry_count", 3, 0, 15, int),
        ("retry_interval", 5, 0, 120, float),
    ):
        try:
            value = cast(settings.get(key, default))
        except (TypeError, ValueError):
            value = default
        settings[key] = max(minimum, min(maximum, value))
    settings["merge_pdf"] = bool(settings.get("merge_pdf"))
    return settings


def save_settings(payload: dict[str, Any]) -> dict[str, Any]:
    current = load_settings()
    if "language" in payload:
        current["language"] = payload.get("language") if payload.get("language") in {"zh-CN", "en"} else "zh-CN"
    if "theme" in payload:
        current["theme"] = payload.get("theme") if payload.get("theme") in {"light", "dark", "system"} else "light"
    if "default_save_dir" in payload:
        current["default_save_dir"] = validate_save_dir(str(payload.get("default_save_dir") or DEFAULT_SAVE_DIR))
    if "auto_open_folder" in payload:
        current["auto_open_folder"] = bool(payload.get("auto_open_folder"))
    if "proxy_enabled" in payload:
        current["proxy_enabled"] = bool(payload.get("proxy_enabled"))
    if "proxy" in payload:
        current["proxy"] = str(payload.get("proxy") or DEFAULT_PROXY).strip() or DEFAULT_PROXY
    if "proxy_type" in payload:
        proxy_type = str(payload.get("proxy_type") or "HTTP").upper()
        current["proxy_type"] = proxy_type if proxy_type in {"HTTP", "SOCKS5"} else "HTTP"
    if "page_range" in payload:
        page_range = str(payload.get("page_range") or DEFAULT_SETTINGS["page_range"]).strip()
        parse_page_range(page_range)
        current["page_range"] = page_range
    if "save_format" in payload:
        save_format = str(payload.get("save_format") or "pdf").lower()
        current["save_format"] = save_format if save_format in {"pdf", "jpg", "png"} else "pdf"
    if "quality" in payload:
        quality = str(payload.get("quality") or "300")
        current["quality"] = quality if quality in {"300", "600"} else "300"
    if "interval" in payload:
        current["interval"] = max(0.0, min(60.0, float(payload.get("interval") or 3)))
    if "retry_count" in payload:
        current["retry_count"] = max(0, min(15, int(payload.get("retry_count") or 3)))
    if "retry_interval" in payload:
        current["retry_interval"] = max(0.0, min(120.0, float(payload.get("retry_interval") or 5)))
    if "merge_pdf" in payload:
        current["merge_pdf"] = bool(payload.get("merge_pdf")) and current.get("save_format") == "pdf"
    APP_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


def manifest_summary(book_id: str, save_dir: str) -> dict[str, Any]:
    if book_id:
        parsed = parse_input_to_config(book_id)
        if parsed.get("book_id"):
            book_id = parsed["book_id"]
        else:
            raise ValueError("Book ID 格式错误")
    if not book_id:
        return {"exists": False, "failed_pages": [], "failed_count": 0, "status": "", "message": "缺少 Book ID"}
    manifest_path = str(book_folder_path(validate_save_dir(save_dir), book_id) / MANIFEST_NAME)
    if not os.path.exists(manifest_path):
        return {"exists": False, "failed_pages": [], "failed_count": 0, "status": "", "message": "未找到下载记录"}
    manifest = read_manifest(manifest_path)
    if manifest.get("book_id") != book_id:
        raise ValueError("下载记录与当前 Book ID 不一致")
    failed_pages = failed_pages_from_manifest(manifest)
    return {
        "exists": True,
        "failed_pages": failed_pages,
        "failed_count": len(failed_pages),
        "status": str(manifest.get("status") or ""),
        "updated_at": str(manifest.get("updated_at") or ""),
        "path": manifest_path,
    }
