"""Authenticated loopback HTTP API and static resource handler."""
from __future__ import annotations

import contextlib
import hmac
import json
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .browser import find_browser, test_network_connectivity
from .clipboard import get_clipboard_text, set_clipboard_text
from .config import (
    API_TOKEN,
    APP_LOGGER,
    APP_LOG_PATH,
    BOOTSTRAP_TOKEN,
    DEFAULT_SETTINGS,
    HTML_PATH,
    now_text,
    resource_path,
)
from .downloader import DownloadManager
from .errors import error_code_for
from .manifest import list_manifests
from .settings import load_settings, manifest_summary, save_settings


WEBVIEW_WINDOW: Any = None
MANAGER = DownloadManager()


def is_window_maximized(window: Any) -> bool:
    if not window:
        return False
    try:
        import webview.platforms.winforms as wf
        import System.Windows.Forms as WinForms
        inst = wf.BrowserView.instances.get(window.uid)
        if inst:
            return inst.WindowState == WinForms.FormWindowState.Maximized
    except Exception:
        pass
    return getattr(window, "_is_maximized", False)


def toggle_window_maximize(window: Any) -> None:
    if not window:
        return
    if is_window_maximized(window):
        window.restore()
        setattr(window, "_is_maximized", False)
        try:
            window.evaluate_js("if (window.updateMaximizeButton) window.updateMaximizeButton(false);")
        except Exception:
            pass
    else:
        window.maximize()
        setattr(window, "_is_maximized", True)
        try:
            window.evaluate_js("if (window.updateMaximizeButton) window.updateMaximizeButton(true);")
        except Exception:
            pass


class AppHandler(BaseHTTPRequestHandler):
    server_version = "HathiTrustDownloader/2.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if not self._trusted_request(parsed.path):
            self._send_error(PermissionError("拒绝非本地来源访问"), status=403)
            return
        if parsed.path in {"/", "/index.html"}:
            session = str(parse_qs(parsed.query).get("session", [""])[0])
            if not hmac.compare_digest(session, BOOTSTRAP_TOKEN):
                self._send_error(PermissionError("无效的启动会话"), status=403)
                return
            self._send_html(HTML_PATH)
            return
        if parsed.path.startswith("/web/"):
            web_name = parsed.path.removeprefix("/web/")
            if web_name in {"app.css", "app.js"}:
                web_path = resource_path(f"web/{web_name}")
                content_type = "text/css; charset=utf-8" if web_name.endswith(".css") else "text/javascript; charset=utf-8"
                self._send_file(web_path, content_type)
                return
        if parsed.path.startswith("/assets/"):
            asset_name = parsed.path.removeprefix("/assets/")
            if "/" not in asset_name and "\\" not in asset_name:
                asset_path = resource_path(f"assets/{asset_name}")
                content_type = "image/svg+xml" if asset_path.suffix.lower() == ".svg" else "application/octet-stream"
                self._send_file(asset_path, content_type)
                return
        if parsed.path.startswith("/api/") and not self._authorized():
            self._send_error(PermissionError("本地接口认证失败"), status=403)
            return
        if parsed.path == "/api/state":
            self._send_json({"ok": True, "state": MANAGER.snapshot()})
            return
        if parsed.path == "/api/bootstrap":
            settings = load_settings()
            self._send_json(
                {
                    "ok": True,
                    "version": "2.1.1",
                    "settings": settings,
                    "defaults": DEFAULT_SETTINGS,
                    "capabilities": {
                        "browser_found": bool(find_browser()),
                        "folder_dialog": WEBVIEW_WINDOW is not None,
                        "log_file": str(APP_LOG_PATH),
                    },
                    "state": MANAGER.snapshot(),
                }
            )
            return
        if parsed.path == "/api/tasks":
            save_dir = str(parse_qs(parsed.query).get("save_dir", [load_settings()["default_save_dir"]])[0])
            self._send_json({"ok": True, "tasks": list_manifests(save_dir)})
            return
        if parsed.path == "/api/settings":
            self._send_json({"ok": True, "settings": load_settings()})
            return
        if parsed.path == "/api/clipboard":
            self._send_json({"ok": True, "text": get_clipboard_text()})
            return
        if parsed.path == "/api/defaults":
            settings = load_settings()
            self._send_json(
                {
                    "ok": True,
                    "defaults": {
                        "save_dir": settings["default_save_dir"],
                        "proxy": settings["proxy"],
                    },
                }
            )
            return
        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if not self._trusted_request(parsed.path):
            self._send_error(PermissionError("拒绝非本地来源访问"), status=403)
            return
        if parsed.path.startswith("/api/") and not self._authorized():
            self._send_error(PermissionError("本地接口认证失败"), status=403)
            return
        try:
            payload = self._read_json()
            if parsed.path == "/api/parse":
                result = MANAGER.parse(str(payload.get("input", "")))
                self._send_json({"ok": True, **result, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/start":
                MANAGER.start(payload)
                self._send_json({"ok": True, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/pause":
                status = MANAGER.pause_toggle()
                self._send_json({"ok": True, "status": status, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/stop":
                MANAGER.stop()
                self._send_json({"ok": True, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/clear-state":
                MANAGER.clear_state()
                self._send_json({"ok": True, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/reset":
                MANAGER.reset()
                self._send_json({"ok": True, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/clear-logs":
                MANAGER.clear_logs()
                self._send_json({"ok": True, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/export-logs":
                path = self._export_logs()
                self._send_json({"ok": True, "path": path})
                return
            if parsed.path == "/api/settings":
                settings = save_settings(payload)
                if "default_save_dir" in settings and not MANAGER.state.is_downloading:
                    MANAGER.state.save_dir = settings["default_save_dir"]
                self._send_json({"ok": True, "settings": settings})
                return
            if parsed.path == "/api/test-network":
                proxy_enabled = bool(payload.get("proxy_enabled", False))
                proxy = str(payload.get("proxy", "")).strip()
                proxy_type = str(payload.get("proxy_type", "HTTP")).strip()

                MANAGER.log("─" * 40)
                MANAGER.log("【网络测试】开始检测网络连通性...")
                if proxy_enabled and proxy:
                    MANAGER.log(f"当前模式: 启用代理 ({proxy_type}://{proxy})")
                else:
                    MANAGER.log("当前模式: 直连 (未启用代理)")

                result = test_network_connectivity(
                    proxy=proxy,
                    proxy_type=proxy_type,
                    proxy_enabled=proxy_enabled,
                )

                bing = result.get("bing", {})
                if bing.get("ok"):
                    MANAGER.log(f"Bing 连通测试 (通用/国内): {bing.get('message')}")
                else:
                    MANAGER.log(f"Bing 连通测试 (通用/国内): {bing.get('message')}", level="warning")

                google = result.get("google", {})
                if google.get("ok"):
                    MANAGER.log(f"Google 连通测试 (国际/代理): {google.get('message')}")
                else:
                    MANAGER.log(f"Google 连通测试 (国际/代理): {google.get('message')}", level="error")

                MANAGER.log("【网络测试】检测完成")
                MANAGER.log("─" * 40)
                self._send_json({"ok": True, "result": result, "state": MANAGER.snapshot()})
                return
            if parsed.path == "/api/clipboard":
                set_clipboard_text(str(payload.get("text") or ""))
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/select-folder":
                folder = self._select_folder(str(payload.get("initial_dir") or load_settings()["default_save_dir"]))
                self._send_json({"ok": True, "path": folder})
                return
            if parsed.path == "/api/manifest-summary":
                book_id = str(payload.get("book_id", "")).strip()
                save_dir = str(payload.get("save_dir") or load_settings()["default_save_dir"]).strip()
                if not book_id:
                    self._send_json({"ok": True, "summary": {"exists": False, "failed_pages": [], "failed_count": 0, "message": "暂无失败页"}})
                    return
                try:
                    summary = manifest_summary(book_id, save_dir)
                    self._send_json({"ok": True, "summary": summary})
                except Exception:
                    self._send_json({"ok": True, "summary": {"exists": False, "failed_pages": [], "failed_count": 0, "message": "暂无失败页"}})
                return
            if parsed.path == "/api/window/minimize":
                if WEBVIEW_WINDOW:
                    WEBVIEW_WINDOW.minimize()
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/window/maximize":
                toggle_window_maximize(WEBVIEW_WINDOW)
                self._send_json({"ok": True})
                return
            if parsed.path == "/api/window/close":
                if WEBVIEW_WINDOW:
                    WEBVIEW_WINDOW.destroy()
                self._send_json({"ok": True})
                return
        except Exception as exc:
            self._send_error(exc, state=MANAGER.snapshot())
            return
        self.send_error(404)

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        if length > 1024 * 1024:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw or "{}")

    def _authorized(self) -> bool:
        return hmac.compare_digest(self.headers.get("X-App-Token", ""), API_TOKEN)

    def _trusted_request(self, path: str) -> bool:
        try:
            host = urlparse(f"//{self.headers.get('Host', '')}")
            expected_port = int(self.server.server_address[1])
            if host.hostname not in {"127.0.0.1", "localhost"} or host.port != expected_port:
                return False
        except (TypeError, ValueError):
            return False

        fetch_site = self.headers.get("Sec-Fetch-Site", "")
        if fetch_site and fetch_site not in {"same-origin", "none"}:
            return False

        origin = self.headers.get("Origin")
        if path.startswith("/api/") and origin:
            try:
                parsed_origin = urlparse(origin)
                if (
                    parsed_origin.scheme != "http"
                    or parsed_origin.hostname not in {"127.0.0.1", "localhost"}
                    or parsed_origin.port != expected_port
                ):
                    return False
            except (TypeError, ValueError):
                return False
        return True

    def _send_json(self, data: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, exc: Exception, status: int = 400, state: dict[str, Any] | None = None) -> None:
        APP_LOGGER.warning("api_error code=%s error=%s", error_code_for(exc), exc)
        payload = {
            "ok": False,
            "code": error_code_for(exc),
            "error": str(exc),
        }
        if state is not None:
            payload["state"] = state
        self._send_json(payload, status=status)

    def _send_html(self, path: Path) -> None:
        if not path.exists():
            self.send_error(404, f"Missing {path.name}")
            return
        now_ts = int(time.time())
        html = (
            path.read_text(encoding="utf-8")
            .replace("__APP_TOKEN_VALUE__", API_TOKEN)
            .replace("/web/app.css", f"/web/app.css?v={now_ts}")
            .replace("/web/app.js", f"/web/app.js?v={now_ts}")
        )
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self._send_security_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self.send_error(404, f"Missing {path.name}")
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self._send_security_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")

    def _select_folder(self, initial_dir: str) -> str:
        global WEBVIEW_WINDOW
        if WEBVIEW_WINDOW is None:
            raise RuntimeError("当前运行环境不支持文件夹选择")
        try:
            import webview
            result = WEBVIEW_WINDOW.create_file_dialog(webview.FOLDER_DIALOG, directory=initial_dir)
        except Exception as exc:
            raise RuntimeError(f"无法打开文件夹选择器: {exc}") from exc
        if not result:
            return ""
        if isinstance(result, (list, tuple)):
            return str(result[0] or "")
        return str(result)

    def _export_logs(self) -> str:
        global WEBVIEW_WINDOW
        if WEBVIEW_WINDOW is None:
            raise RuntimeError("当前运行环境不支持日志导出")
        try:
            import webview
            filename = f"HathiTrust-Downloader-{time.strftime('%Y%m%d-%H%M%S')}.log"
            result = WEBVIEW_WINDOW.create_file_dialog(
                webview.SAVE_DIALOG,
                directory=str(Path.home() / "Desktop"),
                save_filename=filename,
                file_types=("Log files (*.log)", "Text files (*.txt)"),
            )
        except Exception as exc:
            raise RuntimeError(f"无法打开日志保存对话框: {exc}") from exc
        if not result:
            return ""
        path = Path(result[0] if isinstance(result, (list, tuple)) else result)
        snapshot = MANAGER.snapshot()
        gui_logs = "\n".join(str(item) for item in snapshot.get("logs", [])) or "暂无界面日志"
        technical_logs = ""
        with contextlib.suppress(OSError):
            technical_logs = APP_LOG_PATH.read_text(encoding="utf-8")
        content = (
            "HathiTrust Downloader 日志导出\n"
            f"导出时间: {now_text()}\n"
            f"任务 ID: {snapshot.get('task_id') or '-'}\n"
            f"Book ID: {snapshot.get('parsed_book_id') or '-'}\n"
            f"状态: {snapshot.get('status') or '-'}\n"
            "\n===== 界面日志 =====\n"
            f"{gui_logs}\n"
            "\n===== 技术日志 =====\n"
            f"{technical_logs or '暂无技术日志'}\n"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8-sig")
        APP_LOGGER.info("logs_exported path=%s", path)
        return str(path)
