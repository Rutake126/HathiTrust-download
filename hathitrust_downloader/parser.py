"""HathiTrust URL, book identifier, page range, and path parsing."""
from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from .config import DEFAULT_SAVE_DIR, MAX_PAGE_COUNT

HATHITRUST_HOSTS = {"babel.hathitrust.org"}
BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:$@/+%-]{0,199}$")
WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def validate_book_id(raw: str) -> str:
    book_id = str(raw or "").strip()
    if not BOOK_ID_PATTERN.fullmatch(book_id):
        raise ValueError("Book ID 包含非法字符或长度超过 200")
    if "." not in book_id:
        raise ValueError("Book ID 格式错误")
    if any(part in {"", ".", ".."} for part in book_id.split("/")):
        raise ValueError("Book ID 不能包含空路径段、. 或 ..")
    return book_id


def safe_book_folder_name(book_id: str) -> str:
    book_id = validate_book_id(book_id)
    safe_name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", book_id).rstrip(" .")
    if not safe_name or safe_name in {".", ".."}:
        raise ValueError("Book ID 无法转换为安全目录名")
    if safe_name.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES:
        safe_name = f"_{safe_name}"
    return safe_name


def book_folder_path(save_dir: str, book_id: str) -> Path:
    root = Path(save_dir).resolve(strict=False)
    target = (root / safe_book_folder_name(book_id)).resolve(strict=False)
    if target == root or root not in target.parents:
        raise ValueError("书籍输出目录超出保存目录")
    return target


def _parse_hathitrust_address(url: str):
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or (parsed.hostname or "").lower() not in HATHITRUST_HOSTS:
        raise ValueError("仅支持 babel.hathitrust.org 链接")
    return parsed


def parse_hathitrust_url(url: str) -> dict[str, Any]:
    parsed = _parse_hathitrust_address(url)
    params = parse_qs(parsed.query)
    raw_book_id = params.get("id", [None])[0]
    result = {
        "book_id": validate_book_id(raw_book_id) if raw_book_id else None,
        "seq": None,
        "size": params.get("size", [None])[0],
        "format": params.get("format", [None])[0],
        "attachment": params.get("attachment", [None])[0],
        "tracker": params.get("tracker", [None])[0],
    }
    seq_raw = params.get("seq", [None])[0]
    if seq_raw is not None:
        try:
            result["seq"] = int(seq_raw)
        except ValueError:
            result["seq"] = seq_raw
    return result


def extract_book_id_from_reader_url(url: str) -> str | None:
    parsed = _parse_hathitrust_address(url)
    params = parse_qs(parsed.query)
    raw_book_id = params.get("id", [None])[0]
    return validate_book_id(raw_book_id) if raw_book_id else None


def parse_input_to_config(user_input: str) -> dict[str, Any]:
    user_input = user_input.strip()
    try:
        if user_input.lower().startswith(("http://", "https://")):
            info = parse_hathitrust_url(user_input)
            if info["book_id"]:
                return info
        return {"book_id": validate_book_id(user_input)}
    except ValueError:
        pass
    return {}


def build_download_url(
    book_id: str,
    seq: int,
    size: str = "ppi:300",
    fmt: str = "image/jpeg",
    attachment: int = 0,
) -> str:
    book_id = validate_book_id(book_id)
    base = "https://babel.hathitrust.org/cgi/imgsrv/image"
    params = {
        "id": book_id,
        "attachment": attachment,
        "format": fmt,
        "size": size,
        "seq": seq,
    }
    return f"{base}?{urlencode(params)}"


def build_reader_url(book_id: str, seq: int = 1) -> str:
    book_id = validate_book_id(book_id)
    return f"https://babel.hathitrust.org/cgi/pt?{urlencode({'id': book_id, 'view': '1up', 'seq': seq})}"


def parse_page_range(raw: str) -> tuple[int, int]:
    text = (raw or "").strip().replace(",", "")
    match = re.match(r"^(\d+)\s*[-~到]\s*(\d+)$", text)
    if match:
        start_seq = int(match.group(1))
        end_seq = int(match.group(2))
    elif text.isdigit():
        start_seq = end_seq = int(text)
    else:
        raise ValueError("页码范围格式错误，请使用 1-500 这样的格式")
    if start_seq <= 0 or end_seq <= 0:
        raise ValueError("页码必须大于 0")
    if start_seq > end_seq:
        raise ValueError("起始页码不能大于结束页码")
    if end_seq - start_seq + 1 > MAX_PAGE_COUNT:
        raise ValueError(f"单次任务最多允许 {MAX_PAGE_COUNT} 页，请缩小页码范围")
    return start_seq, end_seq


def validate_save_dir(raw: str) -> str:
    save_dir = (raw or DEFAULT_SAVE_DIR).strip() or DEFAULT_SAVE_DIR
    path = Path(save_dir).expanduser()
    if any(part in {"..", ""} for part in path.parts):
        raise ValueError("保存目录不能包含空路径段或 ..")
    try:
        resolved = path.resolve(strict=False)
        resolved.mkdir(parents=True, exist_ok=True)
        if not resolved.is_dir():
            raise ValueError(f"保存目录不是文件夹: {resolved}")
        probe_writable_directory(resolved)
    except OSError as exc:
        raise ValueError(f"保存目录不可用或不可写: {exc}") from exc
    if len(str(resolved)) > 220:
        raise ValueError("保存目录路径过长，建议换到更短的目录")
    return str(resolved)


def probe_writable_directory(path: Path) -> None:
    probe_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".hathitrust_write_test_",
            dir=path,
            delete=False,
        ) as probe:
            probe_path = Path(probe.name)
            probe.write("ok")
    finally:
        if probe_path is not None:
            probe_path.unlink(missing_ok=True)
