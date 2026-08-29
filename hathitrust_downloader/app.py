"""Desktop application bootstrap."""
from __future__ import annotations

import threading
import time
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

    # 设置 Windows 任务栏应用组 ID
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HathiTrust.Downloader.v3")
    except Exception:
        pass

    port = find_free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    url = f"http://127.0.0.1:{port}/?session={BOOTSTRAP_TOKEN}"
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    print(f"HathiTrust Downloader 本地界面已启动: {url}")
    def _apply_window_icon() -> None:
        try:
            from .config import resource_path
            ico_path = resource_path("assets/app.ico")
            if not ico_path.exists():
                return
            import webview.platforms.winforms as wf
            import System.Drawing
            icon_obj = System.Drawing.Icon(str(ico_path))
            for instance in wf.BrowserView.instances.values():
                instance.Icon = icon_obj
        except Exception:
            pass

    class WindowApi:
        def minimize(self) -> None:
            if server_module.WEBVIEW_WINDOW:
                server_module.WEBVIEW_WINDOW.minimize()

        def maximize(self) -> None:
            if server_module.WEBVIEW_WINDOW:
                server_module.toggle_window_maximize(server_module.WEBVIEW_WINDOW)

        def close(self) -> None:
            if server_module.WEBVIEW_WINDOW:
                server_module.WEBVIEW_WINDOW.destroy()

    try:
        server_module.WEBVIEW_WINDOW = webview.create_window(
            "HathiTrust Downloader",
            url,
            js_api=WindowApi(),
            width=1180,
            height=720,
            x=120,
            y=80,
            resizable=True,
            fullscreen=False,
            min_size=(960, 600),
            frameless=True,
            easy_drag=False,
            on_top=False,
        )
        server_module.WEBVIEW_WINDOW.events.before_show += _apply_window_icon

        def _on_maximized() -> None:
            setattr(server_module.WEBVIEW_WINDOW, "_is_maximized", True)
            try:
                server_module.WEBVIEW_WINDOW.evaluate_js("if (window.updateMaximizeButton) window.updateMaximizeButton(true);")
            except Exception:
                pass

        def _on_restored() -> None:
            setattr(server_module.WEBVIEW_WINDOW, "_is_maximized", False)
            try:
                server_module.WEBVIEW_WINDOW.evaluate_js("if (window.updateMaximizeButton) window.updateMaximizeButton(false);")
            except Exception:
                pass

        server_module.WEBVIEW_WINDOW.events.maximized += _on_maximized
        server_module.WEBVIEW_WINDOW.events.restored += _on_restored
        webview.start(debug=False, private_mode=True)
    except KeyboardInterrupt:
        print("\n正在退出...")
    finally:
        server.shutdown()
        server.server_close()
