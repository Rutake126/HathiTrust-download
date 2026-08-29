"""Browser discovery, proxy checks, browser downloads, and port allocation."""
from __future__ import annotations

import base64
import concurrent.futures
import contextlib
import os
import secrets
import socket
import statistics
import struct
import time
import urllib.error
import urllib.request
from typing import Any

from .config import MAX_IMAGE_BYTES

def find_browser() -> str:
    candidates = (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    )
    for path in candidates:
        if os.path.isfile(path):
            return path
    try:
        import winreg

        keys = (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",
        )
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for key_path in keys:
                with contextlib.suppress(OSError):
                    with winreg.OpenKey(hive, key_path) as key:
                        path = winreg.QueryValueEx(key, "")[0]
                        if os.path.isfile(path):
                            return path
    except ImportError:
        pass
    return ""


def format_elapsed(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}秒"
    if seconds < 3600:
        minutes, secs = divmod(seconds, 60)
        return f"{minutes}分{secs}秒"
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}时{minutes}分{secs}秒"


class ActiveDurationTracker:
    """Accurately tracks active downloading duration, excluding sleep/screen-off/pauses/disconnections."""

    def __init__(self) -> None:
        self.active_seconds = 0.0
        self.last_tick = time.monotonic()
        self._is_paused = False

    def tick(self, max_increment: float = 2.0) -> None:
        now = time.monotonic()
        delta = now - self.last_tick
        self.last_tick = now
        if not self._is_paused:
            if 0 < delta <= max_increment:
                self.active_seconds += delta
            elif delta > max_increment:
                # Execution suspended (computer sleep, screen-off suspend, or clock jump)
                self.active_seconds += max_increment

    def pause(self) -> None:
        self.tick()
        self._is_paused = True

    def resume(self) -> None:
        self.last_tick = time.monotonic()
        self._is_paused = False

    def sleep_active(self, seconds: float, step: float = 0.2) -> None:
        """Sleep while actively measuring duration in small increments to accurately catch sleep/screen-off."""
        remaining = seconds
        while remaining > 0:
            to_sleep = min(remaining, step)
            time.sleep(to_sleep)
            self.tick(max_increment=step * 2.0)
            remaining -= to_sleep

    def format_elapsed(self) -> str:
        return format_elapsed(self.active_seconds)



def test_proxy(proxy: str, timeout: float = 5.0) -> tuple[bool, str]:
    proxy_url = f"http://{proxy}"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    )
    start = time.time()
    try:
        req = urllib.request.Request(
            "https://www.google.com/generate_204",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with opener.open(req, timeout=timeout) as resp:
            elapsed_ms = int((time.time() - start) * 1000)
            if resp.status == 204:
                return True, f"延迟 {elapsed_ms}ms"
            return False, f"目标返回状态码 {resp.status}"
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        return False, f"连接失败: {reason}"
    except socket.timeout:
        return False, f"超时 (>{timeout}s)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def test_network_connectivity(
    proxy: str = "",
    proxy_type: str = "HTTP",
    proxy_enabled: bool = False,
    timeout: float = 6.0,
) -> dict[str, Any]:
    """Test connectivity to Bing (domestic/general) and Google (international/proxy)."""
    import requests

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
    proxies = None
    if proxy_enabled and proxy.strip():
        proxy_clean = proxy.strip()
        scheme = "socks5" if proxy_type.upper() == "SOCKS5" else "http"
        proxies = {
            "http": f"{scheme}://{proxy_clean}",
            "https": f"{scheme}://{proxy_clean}",
        }

    results: dict[str, Any] = {
        "proxy_enabled": proxy_enabled,
        "proxy": proxy if proxy_enabled else "",
        "proxy_type": proxy_type,
        "bing": {"ok": False, "elapsed_ms": 0, "message": ""},
        "google": {"ok": False, "elapsed_ms": 0, "message": ""},
    }

    # 1. Test Bing
    try:
        start = time.time()
        resp = requests.get("https://www.bing.com", headers=headers, proxies=proxies, timeout=timeout)
        elapsed = int((time.time() - start) * 1000)
        results["bing"] = {
            "ok": resp.status_code < 400,
            "elapsed_ms": elapsed,
            "status_code": resp.status_code,
            "message": f"连接正常 (HTTP {resp.status_code}, 耗时 {elapsed}ms)",
        }
    except Exception as exc:
        results["bing"] = {
            "ok": False,
            "elapsed_ms": 0,
            "message": f"连接失败 ({exc})",
        }

    # 2. Test Google
    try:
        start = time.time()
        resp = requests.get("https://www.google.com/generate_204", headers=headers, proxies=proxies, timeout=timeout)
        elapsed = int((time.time() - start) * 1000)
        proxy_note = " [代理生效中]" if proxy_enabled and proxy else ""
        results["google"] = {
            "ok": resp.status_code in (200, 204),
            "elapsed_ms": elapsed,
            "status_code": resp.status_code,
            "message": f"连接正常 (HTTP {resp.status_code}, 耗时 {elapsed}ms{proxy_note})",
        }
    except Exception as exc:
        advice = " [请检查代理软件端口及节点是否可用]" if proxy_enabled and proxy else " [直连网络受阻，请在设置中开启网络代理]"
        results["google"] = {
            "ok": False,
            "elapsed_ms": 0,
            "message": f"连接失败 ({exc}){advice}",
        }

    return results



def download_image_via_browser(
    page: Any,
    url: str,
    filepath: str,
    timeout: float = 60.0,
    save_format: str = "jpg",
) -> tuple[bool, str, int]:
    tmp_path = filepath + ".part"
    js = """
    const url = arguments[0];
    const maxBytes = arguments[1];
    return (async () => {
        try {
            const r = await fetch(url, {credentials: 'include', cache: 'no-store'});
            const declaredSize = Number(r.headers.get('content-length') || 0);
            if (declaredSize > maxBytes) {
                return {ok: false, msg: 'IMAGE_TOO_LARGE', size: declaredSize};
            }
            if (!r.ok) {
                const text = await r.text();
                const challenge = /just a moment|cf-chl-|challenges\.cloudflare\.com/i.test(text);
                return {
                    ok: false,
                    msg: challenge ? 'CLOUDFLARE_CHALLENGE' : ('HTTP ' + r.status),
                    status: r.status,
                    type: r.headers.get('content-type') || ''
                };
            }
            const chunks = [];
            let totalSize = 0;
            if (r.body && r.body.getReader) {
                const reader = r.body.getReader();
                while (true) {
                    const part = await reader.read();
                    if (part.done) break;
                    totalSize += part.value.byteLength;
                    if (totalSize > maxBytes) {
                        await reader.cancel();
                        return {ok: false, msg: 'IMAGE_TOO_LARGE', size: totalSize};
                    }
                    chunks.push(part.value);
                }
            } else {
                const buffer = await r.arrayBuffer();
                totalSize = buffer.byteLength;
                if (totalSize > maxBytes) {
                    return {ok: false, msg: 'IMAGE_TOO_LARGE', size: totalSize};
                }
                chunks.push(buffer);
            }
            const blob = new Blob(chunks, {type: r.headers.get('content-type') || ''});
            const dataUrl = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () => resolve(reader.result);
                reader.onerror = () => reject(reader.error || new Error('FileReader failed'));
                reader.readAsDataURL(blob);
            });
            return {
                ok: true,
                type: blob.type || '',
                size: blob.size || 0,
                data: String(dataUrl).split(',', 2)[1] || ''
            };
        } catch (e) {
            return {ok: false, msg: e && e.message ? e.message : String(e)};
        }
    })();
    """
    try:
        result = page.run_js(js, url, MAX_IMAGE_BYTES, timeout=timeout)
        if not isinstance(result, dict) or not result.get("ok"):
            message = (result or {}).get("msg", "浏览器未返回图片数据")
            if message == "IMAGE_TOO_LARGE":
                return False, f"图片超过单页大小上限 ({MAX_IMAGE_BYTES // 1024 // 1024} MB)", 0
            return False, message, 0

        encoded = result.get("data") or ""
        max_encoded_size = ((MAX_IMAGE_BYTES + 2) // 3) * 4
        if not isinstance(encoded, str) or len(encoded) > max_encoded_size:
            return False, f"图片超过单页大小上限 ({MAX_IMAGE_BYTES // 1024 // 1024} MB)", 0
        data = base64.b64decode(encoded, validate=True)
        if len(data) > MAX_IMAGE_BYTES:
            return False, f"图片超过单页大小上限 ({MAX_IMAGE_BYTES // 1024 // 1024} MB)", 0
        if not data:
            return False, "浏览器返回空数据", 0
        if save_format == "jpg" and data[:3] != b"\xff\xd8\xff":
            return False, f"非 JPEG 数据 ({len(data)} 字节, {result.get('type')})", 0
        if save_format == "png" and data[:8] != b"\x89PNG\r\n\x1a\n":
            return False, f"非 PNG 数据 ({len(data)} 字节, {result.get('type')})", 0

        with open(tmp_path, "wb") as file:
            file.write(data)
        os.replace(tmp_path, filepath)
        return True, "ok", len(data)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}", 0
    finally:
        if os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.remove(tmp_path)


def find_free_port(start: int = 8765) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("无法找到可用本地端口")


def get_network_time(timeout: float = 1.2) -> tuple[float | None, str]:
    """Return consensus Unix time without relying on the device wall clock."""
    ntp_epoch = 2_208_988_800
    hosts = (
        "time.cloudflare.com",
        "time.google.com",
        "pool.ntp.org",
        "ntp.aliyun.com",
        "ntp.tencent.com",
    )

    def query(host: str) -> tuple[float, str] | None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        started = time.monotonic()
        try:
            request = bytearray(48)
            request[0] = 0x23  # NTP v4, client mode.
            request_id = secrets.token_bytes(8)
            request[40:48] = request_id
            sock.connect((host, 123))
            sock.send(request)
            payload = sock.recv(512)
            elapsed = time.monotonic() - started
            if len(payload) < 48:
                return None
            leap = payload[0] >> 6
            mode = payload[0] & 0x07
            stratum = payload[1]
            if leap == 3 or mode != 4 or not 1 <= stratum <= 15:
                return None
            if payload[24:32] != request_id:
                return None
            seconds, fraction = struct.unpack("!II", payload[40:48])
            unix_time = seconds - ntp_epoch + fraction / 2**32
            unix_time += elapsed / 2
            if not 1_577_836_800 <= unix_time <= 4_102_444_800:
                return None
            return unix_time, host
        except (OSError, struct.error):
            return None
        finally:
            sock.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts)) as executor:
        results = [result for result in executor.map(query, hosts) if result is not None]

    best_group: list[tuple[float, str]] = []
    for candidate in results:
        group = [result for result in results if abs(result[0] - candidate[0]) <= 2.0]
        if len(group) > len(best_group):
            best_group = group
    if len(best_group) >= 2:
        consensus = statistics.median(result[0] for result in best_group)
        sources = ", ".join(result[1] for result in best_group)
        return consensus, f"NTP 共识 ({sources})"
    return None, ""


def check_and_correct_browser_time(
    page: Any,
    threshold_seconds: float = 30.0,
) -> tuple[str, float, str]:
    """Check Chromium's clock and correct it only when the skew is abnormal."""
    network_time, source = get_network_time()
    if network_time is None:
        return "unavailable", 0.0, ""
    try:
        browser_time = float(page.run_js("return Date.now() / 1000;"))
    except (TypeError, ValueError):
        browser_time = time.time()
    skew = network_time - browser_time
    if abs(skew) <= threshold_seconds:
        return "normal", skew, source

    offset_ms = skew * 1000
    script = f"""
    (() => {{
        const NativeDate = window.Date;
        const offsetMs = {offset_ms!r};
        function NetworkDate(...args) {{
            if (new.target) {{
                const values = args.length ? args : [NativeDate.now() + offsetMs];
                return Reflect.construct(NativeDate, values, new.target);
            }}
            return new NativeDate(NativeDate.now() + offsetMs).toString();
        }}
        Object.setPrototypeOf(NetworkDate, NativeDate);
        NetworkDate.prototype = NativeDate.prototype;
        Object.defineProperty(NetworkDate, 'name', {{value: 'Date'}});
        Object.defineProperty(NetworkDate, 'now', {{
            value: () => NativeDate.now() + offsetMs,
            configurable: true
        }});
        window.Date = NetworkDate;
    }})();
    """
    page.run_cdp("Page.addScriptToEvaluateOnNewDocument", source=script)
    page.run_js(script)
    return "corrected", skew, source


def cleanup_lingering_browser(user_data_dir: str | os.PathLike[str] | None = None) -> None:
    """Terminate lingering browser processes that belong to our app's user-data-dir."""
    if not user_data_dir:
        from .config import BROWSER_PROFILE_DIR
        user_data_dir = BROWSER_PROFILE_DIR
    target_str = os.path.normpath(str(user_data_dir)).lower()

    try:
        import psutil
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if "chrome" in name or "edge" in name or "chromium" in name:
                    cmdline = " ".join(proc.info.get("cmdline") or []).lower()
                    if target_str in cmdline:
                        proc.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
    except Exception:
        pass


def close_browser_page(page: Any) -> None:
    """Gracefully close DrissionPage or terminate its process if disconnected."""
    if page is not None:
        with contextlib.suppress(Exception):
            if hasattr(page, "quit"):
                page.quit()
    cleanup_lingering_browser()

