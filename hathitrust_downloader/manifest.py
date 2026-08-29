"""Download manifest persistence and recovery helpers."""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from .config import APP_LOGGER, MANIFEST_NAME, now_text
from .errors import ManifestAppError
from .parser import validate_save_dir

import time

def write_manifest(manifest_path: str, data: dict[str, Any]) -> None:
    path = Path(manifest_path)
    data.setdefault("schema_version", 1)
    data.setdefault("task_id", uuid4().hex)
    data["updated_at"] = str(data.get("updated_at") or now_text())
    encoded = json.dumps(data, ensure_ascii=False, indent=2)
    tmp_path = path.with_suffix(path.suffix + ".tmp")

    for attempt in range(5):
        try:
            tmp_path.write_text(encoded, encoding="utf-8")
            os.replace(tmp_path, path)
            return
        except (PermissionError, OSError) as exc:
            time.sleep(0.06 * (attempt + 1))
            if attempt == 4:
                try:
                    path.write_text(encoded, encoding="utf-8")
                    with contextlib.suppress(Exception):
                        if tmp_path.exists():
                            tmp_path.unlink()
                    return
                except Exception as final_exc:
                    APP_LOGGER.warning("write_manifest_failed path=%s error=%s", path, final_exc)
                    return


def read_manifest(manifest_path: str) -> dict[str, Any]:
    path = Path(manifest_path)
    if not path.exists():
        raise FileNotFoundError(f"未找到下载记录: {path}")
    
    data = None
    for attempt in range(5):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            break
        except (PermissionError, OSError, json.JSONDecodeError):
            time.sleep(0.06 * (attempt + 1))

    if data is None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"下载记录文件损坏: {path}") from exc
        except Exception as exc:
            raise ManifestAppError(f"无法读取下载记录: {exc}") from exc

    if not isinstance(data, dict):
        raise ManifestAppError("下载记录格式错误")
    return normalize_manifest(data)


def normalize_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    manifest.setdefault("schema_version", 1)
    manifest.setdefault("task_id", uuid4().hex)
    manifest.setdefault("status", "")
    manifest.setdefault("pages", {})
    if not isinstance(manifest["pages"], dict):
        manifest["pages"] = {}
    return manifest


def build_manifest(params: dict[str, Any], safe_book_id: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "task_id": params["task_id"],
        "book_id": params["book_id"],
        "safe_book_id": safe_book_id,
        "start_seq": params["start_seq"],
        "end_seq": params["end_seq"],
        "quality": params["size"],
        "save_format": params["save_format"],
        "merge_pdf": params["merge_pdf"],
        "params": {
            "interval": params["interval"],
            "retry_count": params["retry_count"],
            "retry_interval": params["retry_interval"],
            "proxy_enabled": bool(params["proxy"]),
            "proxy_type": params["proxy_type"],
        },
        "created_at": now_text(),
        "started_at": now_text(),
        "updated_at": now_text(),
        "status": "running",
        "pages": {},
    }


def task_summary_from_manifest(path: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    pages = manifest.get("pages", {})
    failed_pages = failed_pages_from_manifest(manifest)
    downloaded = sum(1 for item in pages.values() if isinstance(item, dict) and item.get("status") == "downloaded")
    skipped = sum(1 for item in pages.values() if isinstance(item, dict) and item.get("status") == "skipped")
    return {
        "task_id": manifest.get("task_id", ""),
        "book_id": manifest.get("book_id", ""),
        "status": manifest.get("status", ""),
        "path": str(path),
        "updated_at": manifest.get("updated_at", ""),
        "downloaded": downloaded,
        "failed": len(failed_pages),
        "skipped": skipped,
        "failed_pages": failed_pages[:50],
    }


def list_manifests(save_dir: str) -> list[dict[str, Any]]:
    root = Path(validate_save_dir(save_dir))
    tasks = []
    for path in root.glob(f"*/{MANIFEST_NAME}"):
        with contextlib.suppress(Exception):
            tasks.append(task_summary_from_manifest(path, read_manifest(str(path))))
    return sorted(tasks, key=lambda item: item.get("updated_at", ""), reverse=True)


def mark_interrupted_manifests(save_dir: str) -> int:
    changed = 0
    for path in Path(validate_save_dir(save_dir)).glob(f"*/{MANIFEST_NAME}"):
        try:
            manifest = read_manifest(str(path))
            if manifest.get("status") in {"running", "retrying_failed"}:
                manifest["status"] = "interrupted"
                manifest["interrupted_at"] = now_text()
                write_manifest(str(path), manifest)
                changed += 1
        except Exception as exc:
            APP_LOGGER.warning("manifest_scan_failed path=%s error=%s", path, exc)
    return changed


def failed_pages_from_manifest(manifest: dict[str, Any]) -> list[int]:
    pages = manifest.get("pages", {})
    if not isinstance(pages, dict):
        return []
    failed = []
    for seq, item in pages.items():
        if isinstance(item, dict) and item.get("status") == "failed":
            with contextlib.suppress(ValueError):
                failed.append(int(seq))
    return sorted(set(failed))
