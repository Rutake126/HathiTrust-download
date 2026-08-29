"""Run HathiTrust Downloader directly in your default Web Browser."""
from __future__ import annotations

import threading
import webbrowser
from http.server import ThreadingHTTPServer

from hathitrust_downloader.browser import find_free_port
from hathitrust_downloader.config import BOOTSTRAP_TOKEN, HTML_PATH
from hathitrust_downloader.server import AppHandler


def main() -> None:
    if not HTML_PATH.exists():
        raise FileNotFoundError(f"未找到前端文件: {HTML_PATH}")

    port = find_free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    url = f"http://127.0.0.1:{port}/?session={BOOTSTRAP_TOKEN}"
    
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    print("=" * 60)
    print(f"HathiTrust Downloader 服务已启动！")
    print(f"访问地址: {url}")
    print("正在调用系统默认浏览器打开界面...")
    print("提示: 按 Ctrl+C 可以停止服务退出。")
    print("=" * 60)

    # 自动在默认浏览器中打开
    webbrowser.open(url)

    try:
        while True:
            server_thread.join(timeout=1.0)
    except KeyboardInterrupt:
        print("\n正在停止服务并退出...")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
