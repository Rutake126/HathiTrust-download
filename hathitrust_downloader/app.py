"""Desktop application bootstrap."""
from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer

from . import server as server_module
from .browser import find_free_port
from .config import BOOTSTRAP_TOKEN, HTML_PATH
from .server import AppHandler

def main() -> None:
    if not HTML_PATH.exists():
        raise FileNotFoundError(f"未找到前端文件: {HTML_PATH}")

    try:
        import webview
    except ImportError as exc:
        raise RuntimeError("缺少 pywebview，请先安装: pip install pywebview") from exc

    port = find_free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    url = f"http://127.0.0.1:{port}/?session={BOOTSTRAP_TOKEN}"
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    print(f"HathiTrust Downloader 本地界面已启动: {url}")
    try:
        server_module.WEBVIEW_WINDOW = webview.create_window(
            "HathiTrust Downloader",
            url,
            width=1180,
            height=720,
            x=120,
            y=80,
            resizable=True,
            fullscreen=False,
            min_size=(960, 600),
            frameless=False,
            easy_drag=False,
            on_top=False,
        )
        webview.start(debug=False)
    except KeyboardInterrupt:
        print("\n正在退出...")
    finally:
        server.shutdown()
        server.server_close()
