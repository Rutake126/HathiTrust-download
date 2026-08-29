"""Download state and task orchestration."""
from __future__ import annotations

import contextlib
import os
import shutil
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from .browser import (
    ActiveDurationTracker,
    check_and_correct_browser_time,
    cleanup_lingering_browser,
    close_browser_page,
    download_image_via_browser,
    find_browser,
    find_free_port,
    format_elapsed,
    test_proxy,
)
from .config import (
    APP_LOGGER,
    BROWSER_PROFILE_DIR,
    DEFAULT_PROXY,
    DEFAULT_SAVE_DIR,
    MANIFEST_NAME,
    MIN_FREE_SPACE_BYTES,
    now_text,
)
from .errors import BrowserAppError
from .manifest import (
    build_manifest,
    failed_pages_from_manifest,
    mark_interrupted_manifests,
    normalize_manifest,
    read_manifest,
    write_manifest,
)
from .parser import (
    book_folder_path,
    build_download_url,
    build_reader_url,
    parse_input_to_config,
    parse_page_range,
    probe_writable_directory,
    safe_book_folder_name,
    validate_save_dir,
)
from .pdf import images_to_pdf
from .settings import load_settings

@dataclass
class DownloadState:
    status: str = "就绪"
    is_downloading: bool = False
    is_paused: bool = False
    should_stop: bool = False
    task_id: str = ""
    parsed_book_id: str | None = None
    current_url: str = ""
    save_dir: str = DEFAULT_SAVE_DIR
    output_folder: str = ""
    progress: float = 0.0
    downloaded: int = 0
    failed: int = 0
    skipped: int = 0
    logs: list[str] = field(default_factory=lambda: ["程序就绪，等待任务。"])
    error: str = ""

    def snapshot(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "is_downloading": self.is_downloading,
            "is_paused": self.is_paused,
            "task_id": self.task_id,
            "parsed_book_id": self.parsed_book_id,
            "current_url": self.current_url,
            "save_dir": self.save_dir,
            "output_folder": self.output_folder,
            "progress": self.progress,
            "downloaded": self.downloaded,
            "failed": self.failed,
            "skipped": self.skipped,
            "logs": self.logs[-800:],
            "error": self.error,
        }


class DownloadManager:
    def __init__(self) -> None:
        self.state = DownloadState()
        settings = load_settings()
        self.state.save_dir = settings["default_save_dir"]
        self.lock = threading.RLock()
        self.thread: threading.Thread | None = None
        interrupted = mark_interrupted_manifests(settings["default_save_dir"])
        if interrupted:
            self.log(f"发现 {interrupted} 个上次异常中断的任务，可在下载记录中继续处理。")

    def log(self, message: str, level: str = "info", **fields: Any) -> None:
        with self.lock:
            self.state.logs.append(message)
            self.state.logs = self.state.logs[-1000:]
            task_id = self.state.task_id or "-"
            book_id = self.state.parsed_book_id or "-"
        field_text = " ".join(f"{key}={value}" for key, value in fields.items() if value is not None)
        log_line = f"task_id={task_id} book_id={book_id} {field_text} message={message}"
        getattr(APP_LOGGER, level if level in {"debug", "info", "warning", "error"} else "info")(log_line)

    def set_status(self, status: str) -> None:
        with self.lock:
            self.state.status = status

    def set_progress(self, value: float) -> None:
        with self.lock:
            self.state.progress = max(0.0, min(1.0, value))

    def parse(self, user_input: str) -> dict[str, Any]:
        config = parse_input_to_config(user_input)
        if not config.get("book_id"):
            raise ValueError("无法从输入中提取 Book ID，请检查链接格式")
        with self.lock:
            self.state.parsed_book_id = config["book_id"]
            self.state.current_url = user_input.strip()
            self.state.error = ""
        self.log(f"已解析 Book ID: {config['book_id']}")
        return {"book_id": config["book_id"]}

    def start(self, params: dict[str, Any]) -> None:
        with self.lock:
            if self.state.is_downloading:
                raise RuntimeError("已有下载任务正在运行")
            if not self.state.parsed_book_id:
                config = parse_input_to_config(params.get("url", ""))
                if not config.get("book_id"):
                    raise ValueError("请先输入有效链接或 Book ID")
                self.state.parsed_book_id = config["book_id"]
                self.state.current_url = params.get("url", "").strip()
            task_params = self._validate_params(params)

        self._preflight(task_params)

        with self.lock:
            if self.state.is_downloading:
                raise RuntimeError("已有下载任务正在运行")
            self.state.is_downloading = True
            self.state.is_paused = False
            self.state.should_stop = False
            self.state.progress = 0.0
            self.state.downloaded = 0
            self.state.failed = 0
            self.state.skipped = 0
            self.state.logs = []
            self.state.error = ""
            self.state.status = "下载中"
            self.state.task_id = task_params["task_id"]

        self.thread = threading.Thread(target=self._download_worker, args=(task_params,), daemon=True)
        self.thread.start()

    def pause_toggle(self) -> str:
        with self.lock:
            if not self.state.is_downloading:
                return self.state.status
            self.state.is_paused = not self.state.is_paused
            self.state.status = "已暂停" if self.state.is_paused else "下载中"
            status = self.state.status
        self.log("已暂停" if status == "已暂停" else "继续下载")
        return status

    def stop(self) -> None:
        with self.lock:
            if self.state.is_downloading:
                self.state.should_stop = True
                self.state.is_paused = False
                self.state.status = "正在停止"
                self.log("已请求停止任务")
            else:
                self.log("当前没有正在运行的任务")

    def clear_state(self) -> None:
        with self.lock:
            save_dir = self.state.save_dir
            if self.state.is_downloading:
                raise RuntimeError("任务运行中，不能清空状态，请先停止任务")
            self.state = DownloadState(save_dir=save_dir)
        self.log("已清空当前任务状态")

    def reset(self) -> None:
        if self.snapshot().get("is_downloading"):
            self.stop()
        else:
            self.clear_state()

    def clear_logs(self) -> None:
        with self.lock:
            self.state.logs = ["日志已清空，系统待命。"]

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return self.state.snapshot()

    def _validate_params(self, params: dict[str, Any]) -> dict[str, Any]:
        book_id = self.state.parsed_book_id
        if not book_id:
            raise ValueError("缺少 Book ID")

        start_seq, end_seq = parse_page_range(str(params.get("range", "1-500")))

        quality = str(params.get("quality", "300")).strip()
        if quality not in {"300", "600"}:
            quality = "300"
        size = f"ppi:{quality}"

        save_format = str(params.get("format", "pdf")).strip().lower()
        if save_format not in {"pdf", "jpg", "png"}:
            save_format = "pdf"
        request_fmt = "image/jpeg" if save_format in {"pdf", "jpg"} else "image/png"
        merge_pdf = save_format == "pdf" and bool(params.get("merge_pdf", True))

        save_dir = validate_save_dir(str(params.get("save_dir") or DEFAULT_SAVE_DIR))
        retry_failed_only = bool(params.get("retry_failed_only"))
        target_seqs: list[int] | None = None
        previous_manifest: dict[str, Any] | None = None

        if retry_failed_only:
            manifest_path = str(book_folder_path(save_dir, book_id) / MANIFEST_NAME)
            previous_manifest = read_manifest(manifest_path)
            if previous_manifest.get("book_id") != book_id:
                raise ValueError("下载记录与当前 Book ID 不一致")

            target_seqs = failed_pages_from_manifest(previous_manifest)
            if not target_seqs:
                raise ValueError("下载记录中没有失败页，无需重试")

            start_seq = int(previous_manifest.get("start_seq") or min(target_seqs))
            end_seq = int(previous_manifest.get("end_seq") or max(target_seqs))
            save_format = str(previous_manifest.get("save_format") or save_format).lower()
            if save_format not in {"pdf", "jpg", "png"}:
                save_format = "pdf"
            size = str(previous_manifest.get("quality") or size)
            request_fmt = "image/jpeg" if save_format in {"pdf", "jpg"} else "image/png"
            merge_pdf = save_format == "pdf" and bool(previous_manifest.get("merge_pdf", merge_pdf))

        try:
            interval = float(params.get("interval", 1))
        except (TypeError, ValueError):
            interval = 1.0
        interval = max(0.0, interval)

        try:
            retry_count = int(params.get("retry_count", 3))
        except (TypeError, ValueError):
            retry_count = 3
        retry_count = max(0, min(15, retry_count))

        try:
            retry_interval = float(params.get("retry_interval", 5))
        except (TypeError, ValueError):
            retry_interval = 5.0
        retry_interval = max(0.0, retry_interval)

        proxy = None
        if params.get("proxy_enabled"):
            proxy = str(params.get("proxy") or DEFAULT_PROXY).strip() or DEFAULT_PROXY
        settings = load_settings()
        proxy_type = str(params.get("proxy_type") or settings.get("proxy_type") or "HTTP").upper()
        if proxy_type not in {"HTTP", "SOCKS5"}:
            proxy_type = "HTTP"
        auto_open_folder = bool(params.get("auto_open_folder", settings.get("auto_open_folder", False)))

        with self.lock:
            self.state.save_dir = save_dir

        return {
            "task_id": uuid4().hex,
            "book_id": book_id,
            "start_seq": start_seq,
            "end_seq": end_seq,
            "size": size,
            "proxy": proxy,
            "proxy_type": proxy_type,
            "save_dir": save_dir,
            "interval": interval,
            "retry_count": retry_count,
            "retry_interval": retry_interval,
            "save_format": save_format,
            "request_fmt": request_fmt,
            "merge_pdf": merge_pdf,
            "retry_failed_only": retry_failed_only,
            "target_seqs": target_seqs,
            "previous_manifest": previous_manifest,
            "auto_open_folder": auto_open_folder,
            "proxy_prechecked": False,
        }

    def _preflight(self, params: dict[str, Any]) -> None:
        save_dir = validate_save_dir(params["save_dir"])
        if not find_browser():
            raise RuntimeError("未找到 Chrome 或 Edge 浏览器，请先安装或配置浏览器")

        book_folder = book_folder_path(save_dir, params["book_id"])
        if book_folder.exists() and not book_folder.is_dir():
            raise RuntimeError(f"路径已被同名文件占用: {book_folder}")
        book_folder.mkdir(parents=True, exist_ok=True)
        probe_writable_directory(book_folder)

        target_count = len(params.get("target_seqs") or range(params["start_seq"], params["end_seq"] + 1))
        required = max(MIN_FREE_SPACE_BYTES, target_count * 3 * 1024 * 1024)
        free = shutil.disk_usage(str(book_folder)).free
        if free < required:
            raise RuntimeError(f"磁盘空间不足，剩余 {free // 1024 // 1024} MB，建议至少保留 {required // 1024 // 1024} MB")

        if params["proxy"] and params.get("proxy_type") != "SOCKS5":
            ok, msg = test_proxy(params["proxy"])
            if not ok:
                raise RuntimeError(f"代理测试失败: {msg}")
            params["proxy_prechecked"] = True

    def _wait_for_hathitrust_access(
        self,
        page: Any,
        reader_url: str,
        timeout: float = 120.0,
        force_navigation: bool = False,
    ) -> None:
        current_url = ""
        with contextlib.suppress(Exception):
            current_url = str(page.url or "")
        if force_navigation or current_url.rstrip("/") != reader_url.rstrip("/"):
            page.get(reader_url)
        deadline = time.monotonic() + timeout
        announced = False
        challenge_markers = ("just a moment", "verify you are human", "cf-chl-", "challenges.cloudflare.com")

        while time.monotonic() < deadline:
            with self.lock:
                if self.state.should_stop:
                    raise RuntimeError("用户已停止任务")

            title = ""
            html = ""
            with contextlib.suppress(Exception):
                title = str(page.title or "")
            with contextlib.suppress(Exception):
                html = str(page.html or "")
            challenge_text = f"{title}\n{html[:12000]}".lower()
            is_challenge = any(marker in challenge_text for marker in challenge_markers)

            if not is_challenge and title:
                with contextlib.suppress(Exception):
                    page.wait.doc_loaded(timeout=10)
                if announced:
                    self.log("HathiTrust 浏览器验证已完成")
                return

            if is_challenge and not announced:
                announced = True
                self.set_status("等待浏览器验证")
                self.log("检测到 HathiTrust Cloudflare 验证，请在弹出的 Chrome 窗口中完成验证。")
            time.sleep(1)

        if announced:
            raise BrowserAppError("等待 HathiTrust 浏览器验证超时，请完成验证后重新开始下载")
        raise BrowserAppError("HathiTrust 阅读页面加载超时，请检查网络或代理")

    def _download_worker(self, params: dict[str, Any]) -> None:
        downloaded = failed = skipped = 0
        start_time = time.time()
        page = None

        try:
            book_id = params["book_id"]
            start_seq = params["start_seq"]
            end_seq = params["end_seq"]
            target_seqs = params.get("target_seqs") or list(range(start_seq, end_seq + 1))
            total = len(target_seqs)
            save_format = params["save_format"]
            request_fmt = params["request_fmt"]
            merge_pdf = params["merge_pdf"]
            proxy = params["proxy"]
            proxy_type = params["proxy_type"]
            retry_failed_only = params["retry_failed_only"]
            reader_url = build_reader_url(book_id)

            safe_book_id = safe_book_folder_name(book_id)
            book_folder = str(book_folder_path(params["save_dir"], book_id))
            with self.lock:
                self.state.output_folder = book_folder

            if os.path.exists(book_folder) and not os.path.isdir(book_folder):
                raise RuntimeError(f"路径已被同名文件占用: {book_folder}")
            os.makedirs(book_folder, exist_ok=True)
            manifest_path = os.path.join(book_folder, MANIFEST_NAME)
            previous_manifest = params.get("previous_manifest")
            if retry_failed_only and isinstance(previous_manifest, dict):
                manifest = normalize_manifest(previous_manifest)
                manifest.setdefault("pages", {})
                manifest["status"] = "retrying_failed"
                manifest["retry_task_id"] = params["task_id"]
                manifest["retry_started_at"] = now_text()
                pages = manifest.get("pages", {})
                if isinstance(pages, dict):
                    downloaded = sum(1 for item in pages.values() if isinstance(item, dict) and item.get("status") == "downloaded")
                    skipped = sum(1 for item in pages.values() if isinstance(item, dict) and item.get("status") == "skipped")
                    failed = len(target_seqs)
            else:
                manifest = build_manifest(params, safe_book_id)
            write_manifest(manifest_path, manifest)
            self._set_counts(downloaded, failed, skipped)

            template_url = build_download_url(book_id, 1, params["size"], request_fmt, 0)
            self.log(f"模板: {template_url.replace('seq=1', 'seq=%PAGE%')}")
            self.log(f"Book ID: {book_id}")
            self.log(f"保存至: {book_folder}")
            if retry_failed_only:
                self.log(f"仅重试失败页: {', '.join(str(seq) for seq in target_seqs)}")
            else:
                self.log(f"范围: {start_seq} - {end_seq} (共 {total} 页)")
            if save_format == "pdf":
                format_label = "PDF 合成" if merge_pdf else "JPG 图片（不合成 PDF）"
            else:
                format_label = save_format.upper()
            self.log(f"格式: {format_label} | 质量: {params['size']}")
            self.log(f"代理: {proxy or '直连'}")
            self.log(f"下载间隔: {params['interval']}s | 重试: {params['retry_count']} 次 x {params['retry_interval']}s")

            if proxy and not params.get("proxy_prechecked"):
                self.set_status("测试代理")
                self.log(f"正在测试代理 {proxy} ...")
                ok, msg = test_proxy(proxy)
                if not ok:
                    raise RuntimeError(f"代理测试失败: {msg}")
                self.log(f"代理可用 ({msg})")
            elif proxy:
                self.log(f"代理可用: {proxy}")

            cleanup_lingering_browser(BROWSER_PROFILE_DIR)

            def ensure_browser_page():
                nonlocal page
                if page is not None:
                    try:
                        page.url
                        return page
                    except Exception:
                        close_browser_page(page)
                        page = None

                cleanup_lingering_browser(BROWSER_PROFILE_DIR)
                time.sleep(0.2)

                from DrissionPage import ChromiumOptions, ChromiumPage

                browser_path = find_browser()
                if not browser_path:
                    raise RuntimeError("未找到 Chrome 或 Edge 浏览器")

                self.set_status("启动浏览器")
                self.log(f"启动浏览器: {browser_path}")
                browser_port = find_free_port(19222)
                user_data_dir = str(BROWSER_PROFILE_DIR)
                os.makedirs(user_data_dir, exist_ok=True)

                options = ChromiumOptions()
                options.set_browser_path(browser_path)
                options.set_argument(f"--user-data-dir={user_data_dir}")
                options.set_local_port(browser_port)
                if proxy:
                    proxy_scheme = "socks5" if proxy_type == "SOCKS5" else "http"
                    options.set_argument(f"--proxy-server={proxy_scheme}://{proxy}")
                options.headless(False)
                options.set_pref("download.default_directory", book_folder)
                options.set_pref("download.prompt_for_download", False)

                page = ChromiumPage(options)
                try:
                    time_status, time_skew, time_source = check_and_correct_browser_time(page)
                    if time_status == "corrected":
                        self.log(
                            f"浏览器时间已通过 {time_source} 校正，原时间偏差约 {time_skew:+.1f} 秒"
                        )
                    elif time_status == "normal":
                        self.log(
                            f"浏览器时间正常（偏差 {time_skew:+.1f} 秒），无需校正"
                        )
                    else:
                        self.log("网络校时不可用，将使用设备时间", level="warning")
                except Exception as exc:
                    self.log(f"浏览器网络校时失败，将使用设备时间: {exc}", level="warning")
                self._wait_for_hathitrust_access(page, reader_url)
                self.log("浏览器会话就绪")
                return page

            tracker = ActiveDurationTracker()
            page = ensure_browser_page()
            tracker.resume()
            self.set_status("下载中")

            for index, seq in enumerate(target_seqs, start=1):
                while True:
                    with self.lock:
                        paused = self.state.is_paused
                        should_stop = self.state.should_stop
                    if should_stop:
                        self.log("用户停止")
                        return
                    if not paused:
                        tracker.resume()
                        break
                    tracker.pause()
                    time.sleep(0.3)

                file_ext = "jpg" if save_format == "pdf" else save_format
                filename = f"seq{seq:04d}.{file_ext}"
                filepath = os.path.join(book_folder, filename)
                url = build_download_url(book_id, seq, params["size"], request_fmt, 0)
                self.set_progress(min(0.99, max(0.0, (index - 1) / total)))
                self.set_status(f"{index}/{total} {filename}")

                if self._valid_existing_file(filepath, file_ext):
                    existing_size = os.path.getsize(filepath)
                    skipped += 1
                    if retry_failed_only and failed > 0:
                        failed -= 1
                    self._set_counts(downloaded, failed, skipped)
                    manifest["pages"][str(seq)] = {
                        "status": "skipped",
                        "file": filename,
                        "bytes": existing_size,
                        "updated_at": now_text(),
                    }
                    manifest["updated_at"] = now_text()
                    write_manifest(manifest_path, manifest)
                    self.set_progress(min(0.99, index / total))
                    self.log(f"跳过 {filename}，已存在 ({existing_size // 1024} KB)")
                    tracker.tick(max_increment=1.0)
                    continue

                success = False
                last_error = ""
                challenge_recovered = False
                for attempt in range(params["retry_count"] + 1):
                    with self.lock:
                        if self.state.should_stop:
                            return
                    with contextlib.suppress(OSError):
                        if os.path.exists(filepath):
                            os.remove(filepath)

                    try:
                        page = ensure_browser_page()
                        tracker.resume()
                        ok, msg, size_bytes = download_image_via_browser(
                            page,
                            url,
                            filepath,
                            timeout=max(45.0, params["retry_interval"] + 30.0),
                            save_format=file_ext,
                        )
                        tracker.tick(max_increment=5.0)
                    except Exception as exc:
                        tracker.pause()
                        ok, msg, size_bytes = False, f"上下文丢失: {exc}", 0
                        close_browser_page(page)
                        page = None

                    if ok:
                        downloaded += 1
                        if retry_failed_only and failed > 0:
                            failed -= 1
                        manifest["pages"][str(seq)] = {
                            "status": "downloaded",
                            "file": filename,
                            "bytes": size_bytes,
                            "updated_at": now_text(),
                        }
                        manifest["updated_at"] = now_text()
                        write_manifest(manifest_path, manifest)
                        self.set_progress(min(0.99, index / total))
                        self.log(f"完成 {filename} ({size_bytes // 1024} KB)")
                        success = True
                        break

                    last_error = msg
                    if msg == "CLOUDFLARE_CHALLENGE":
                        if challenge_recovered:
                            raise BrowserAppError(
                                "Cloudflare 验证未生效，已停止自动重试，请稍后重新开始下载"
                            )
                        challenge_recovered = True
                        self.log(f"{filename} 请求被 Cloudflare 验证拦截，正在恢复浏览器会话", level="warning")
                        self._wait_for_hathitrust_access(page, reader_url, force_navigation=True)
                        last_error = "浏览器验证后需要重试"
                    if attempt < params["retry_count"]:
                        self.log(f"{filename} 第 {attempt + 1} 次失败: {last_error}，稍后重试")
                        tracker.sleep_active(params["retry_interval"])

                if not success:
                    if not retry_failed_only:
                        failed += 1
                    manifest["pages"][str(seq)] = {
                        "status": "failed",
                        "file": filename,
                        "error": last_error,
                        "updated_at": now_text(),
                    }
                    manifest["updated_at"] = now_text()
                    write_manifest(manifest_path, manifest)
                    self.set_progress(min(0.99, index / total))
                    self.log(f"{filename} 重试后仍失败: {last_error}")

                self._set_counts(downloaded, failed, skipped)
                tracker.sleep_active(params["interval"])

            if save_format == "pdf" and merge_pdf:
                remaining_failed = len(failed_pages_from_manifest(manifest))
                if remaining_failed > 0:
                    self.log(f"存在 {remaining_failed} 页失败，不进行 PDF 合成")
                elif downloaded > 0 or skipped > 0:
                    self.set_progress(0.99)
                    self.set_status("生成 PDF")
                    merged_path = os.path.join(book_folder, f"{safe_book_id}.pdf")
                    try:
                        images_to_pdf(book_folder, start_seq, end_seq, merged_path)
                        tracker.tick(max_increment=10.0)
                    except Exception:
                        manifest["status"] = "pdf_failed"
                        manifest["updated_at"] = now_text()
                        write_manifest(manifest_path, manifest)
                        raise
                    self.log(f"已生成 PDF: {os.path.basename(merged_path)} ({os.path.getsize(merged_path) // 1024} KB)")

            elapsed = tracker.format_elapsed()
            manifest["status"] = "completed"
            manifest["elapsed"] = elapsed
            manifest["summary"] = {"downloaded": downloaded, "failed": failed, "skipped": skipped}
            if retry_failed_only:
                manifest["last_retry_finished_at"] = now_text()
            manifest["updated_at"] = now_text()
            write_manifest(manifest_path, manifest)
            self.set_progress(1.0)
            self.set_status("下载完成")
            self.log(f"完成! 成功 {downloaded}, 失败 {failed}, 跳过 {skipped}, 耗时 {elapsed}")
            if params.get("auto_open_folder"):
                with contextlib.suppress(Exception):
                    os.startfile(book_folder)

        except Exception as exc:
            with self.lock:
                self.state.error = str(exc)
            APP_LOGGER.error("task_failed task_id=%s book_id=%s\n%s", params.get("task_id"), params.get("book_id"), traceback.format_exc())
            if "manifest_path" in locals() and "manifest" in locals():
                with contextlib.suppress(Exception):
                    if manifest.get("status") != "pdf_failed":
                        manifest["status"] = "error"
                    manifest["error"] = str(exc)
                    manifest["updated_at"] = now_text()
                    write_manifest(manifest_path, manifest)
            self.set_status("出错了")
            self.log(f"错误: {exc}", level="error")
        finally:
            if page is not None:
                close_browser_page(page)
                page = None
            else:
                cleanup_lingering_browser(BROWSER_PROFILE_DIR)
            with self.lock:
                stopped = self.state.should_stop and self.state.status not in {"出错了", "下载完成"}
                self.state.is_downloading = False
                self.state.is_paused = False
                self.state.should_stop = False
                if stopped:
                    self.state.status = "已停止"
            if "manifest_path" in locals() and "manifest" in locals():
                with contextlib.suppress(Exception):
                    if stopped:
                        manifest["status"] = "stopped"
                        manifest["updated_at"] = now_text()
                        write_manifest(manifest_path, manifest)
    def _valid_existing_file(self, filepath: str, file_ext: str) -> bool:
        if not os.path.exists(filepath) or os.path.getsize(filepath) <= 0:
            return False
        try:
            with open(filepath, "rb") as file:
                header = file.read(8)
            return (file_ext == "jpg" and header[:3] == b"\xff\xd8\xff") or (
                file_ext == "png" and header[:8] == b"\x89PNG\r\n\x1a\n"
            )
        except OSError:
            return False

    def _set_counts(self, downloaded: int, failed: int, skipped: int) -> None:
        with self.lock:
            self.state.downloaded = downloaded
            self.state.failed = failed
            self.state.skipped = skipped
