#!/usr/bin/env python3
r"""
DICOM -> STL Studio — Native Offline Windows Desktop Application with Auto-Updater.

Features:
- 100% offline operation: serves locally bundled or locally cached static/index.html
  over an ephemeral 127.0.0.1 loopback server (Cache-Control: no-store).
- Native Windows "Save As..." dialog bridge for Binary .STL meshes & .ctproj.json files.
- Fast 2-tier Auto-Updater (runs silently in background when online; skips cleanly when offline):
    1. Instant Hot-Update (~295 KB HTML/JS engine, <1s, SHA-256 verified, zero SmartScreen prompt).
       Saved atomically to %LOCALAPPDATA%\DICOM_STL_Studio\cache\ so it continues working 100% offline.
    2. Full .EXE Self-Updater (only when the native Python desktop wrapper itself upgrades).
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import webview

EXE_VERSION = 1
RELEASE_TAG = "v10-windows"
RELEASE_BASE_URL = f"https://github.com/dangkhanh96/dicom-to-stl-studio/releases/download/{RELEASE_TAG}"
VERSION_JSON_URL = f"{RELEASE_BASE_URL}/version.json"
USER_AGENT = "DICOM-STL-Studio-Updater/1.0"


def resource_root() -> Path:
    """Resolve bundled resources both in PyInstaller --onefile and in source runs."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def cache_dir() -> Path:
    """Persistent per-user offline cache directory for hot-updated app builds."""
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        path = base / "DICOM_STL_Studio" / "cache"
    else:
        path = Path.home() / ".cache" / "dicom_stl_studio"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json_safe(path: Path) -> dict[str, Any]:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def is_valid_studio_html(raw: bytes) -> bool:
    return len(raw) > 50_000 and b"<!DOCTYPE html>" in raw[:256] and b"</html>" in raw[-512:]


class ActiveBundle:
    """Tracks whether we should serve the bundled static/index.html or a newer cached hot-update."""

    def __init__(self, bundled_static: Path) -> None:
        self.bundled_html = bundled_static / "index.html"
        self.bundled_meta_path = bundled_static / "version.json"
        self.cache_root = cache_dir()
        self.cached_html = self.cache_root / "index.html"
        self.cached_meta_path = self.cache_root / "version.json"
        self._lock = threading.Lock()
        self.active_html = self.bundled_html
        self.active_meta: dict[str, Any] = {}
        self.source = "bundled"
        self.refresh()

    def refresh(self) -> None:
        with self._lock:
            bundled_meta = read_json_safe(self.bundled_meta_path)
            cached_meta = read_json_safe(self.cached_meta_path)
            use_cache = False
            if self.cached_html.is_file() and cached_meta:
                try:
                    raw = self.cached_html.read_bytes()
                    if is_valid_studio_html(raw):
                        c_time = str(cached_meta.get("build_time", ""))
                        b_time = str(bundled_meta.get("build_time", ""))
                        if not b_time or c_time >= b_time:
                            use_cache = True
                except Exception:
                    use_cache = False

            if use_cache:
                self.active_html = self.cached_html
                self.active_meta = cached_meta
                self.source = "cache"
            else:
                self.active_html = self.bundled_html
                self.active_meta = bundled_meta
                self.source = "bundled"

    def get_html_path(self) -> Path:
        with self._lock:
            return self.active_html

    def get_info(self) -> dict[str, Any]:
        with self._lock:
            sha = sha256_file(self.active_html) if self.active_html.is_file() else ""
            return {
                "is_desktop": True,
                "exe_version": EXE_VERSION,
                "version": self.active_meta.get("version", "v10"),
                "commit": self.active_meta.get("commit", "local"),
                "build_time": self.active_meta.get("build_time", ""),
                "notes": self.active_meta.get("notes", ""),
                "html_sha256": sha,
                "source": self.source,
            }


def make_handler(bundle: ActiveBundle) -> type[http.server.BaseHTTPRequestHandler]:
    class StudioHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:
            path_only = self.path.split("?", 1)[0]
            if path_only in ("/", "/index.html"):
                html_path = bundle.get_html_path()
                try:
                    data = html_path.read_bytes()
                except Exception as exc:
                    self.send_error(500, f"Cannot read studio HTML: {exc}")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404, "Not found")

    return StudioHandler


class LoopbackServer:
    """Zero-config local HTTP server strictly bound to 127.0.0.1 on a free port."""

    def __init__(self, bundle: ActiveBundle) -> None:
        handler_cls = make_handler(bundle)
        self._httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler_cls)
        self._httpd.daemon_threads = True
        self.port: int = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/index.html"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:
            pass


def http_get_bytes(url: str, timeout: float = 8.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


class DesktopApi:
    """JS-to-Python bridge exposed as window.pywebview.api inside the WebView."""

    def __init__(self, bundle: ActiveBundle, server: LoopbackServer) -> None:
        self._bundle = bundle
        self._server = server
        self._window: webview.Window | None = None
        self._last_dir: str = str(Path.home() / "Desktop")
        if not os.path.isdir(self._last_dir):
            self._last_dir = str(Path.home())

    def attach_window(self, window: webview.Window) -> None:
        self._window = window

    def get_app_info(self) -> dict[str, Any]:
        return self._bundle.get_info()

    def check_and_update(self) -> dict[str, Any]:
        """Check GitHub Release version.json and hot-update local cached HTML if newer."""
        local = self._bundle.get_info()
        try:
            raw_meta = http_get_bytes(f"{VERSION_JSON_URL}?t={int(time.time())}", timeout=6.0)
            remote = json.loads(raw_meta.decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError):
            return {"status": "offline", "local": local}
        except Exception as exc:
            return {"status": "error", "error": str(exc), "local": local}

        remote_sha = str(remote.get("html_sha256", "")).strip().lower()
        remote_html_url = str(remote.get("html_url", f"{RELEASE_BASE_URL}/DICOM_STL_Studio_Offline.html"))
        remote_exe_ver = int(remote.get("exe_version", EXE_VERSION))
        local_sha = str(local.get("html_sha256", "")).strip().lower()

        # Check if full native EXE shell also has a newer version
        if remote_exe_ver > EXE_VERSION and getattr(sys, "frozen", False):
            return {
                "status": "exe_update_available",
                "version": remote.get("version", "v10"),
                "commit": remote.get("commit", ""),
                "notes": remote.get("notes", ""),
                "exe_url": remote.get("exe_url", f"{RELEASE_BASE_URL}/DICOM_STL_Studio.exe"),
                "exe_sha256": remote.get("exe_sha256", ""),
                "local": local,
            }

        if not remote_sha or remote_sha == local_sha:
            return {
                "status": "up_to_date",
                "version": remote.get("version", local.get("version", "v10")),
                "commit": remote.get("commit", local.get("commit", "")),
                "local": local,
            }

        # Hot-update the ~295 KB offline HTML/JS bundle atomically into %LOCALAPPDATA% cache!
        try:
            html_bytes = http_get_bytes(f"{remote_html_url}?t={int(time.time())}", timeout=15.0)
            actual_sha = hashlib.sha256(html_bytes).hexdigest().lower()
            if actual_sha != remote_sha:
                return {"status": "error", "error": "Mã kiểm tra SHA-256 không khớp, đã hủy cập nhật để an toàn."}
            if not is_valid_studio_html(html_bytes):
                return {"status": "error", "error": "Gói cập nhật tải về không hợp lệ."}

            tmp_html = self._bundle.cache_root / "index.html.tmp"
            tmp_meta = self._bundle.cache_root / "version.json.tmp"
            tmp_html.write_bytes(html_bytes)
            tmp_meta.write_text(json.dumps(remote, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp_html, self._bundle.cached_html)
            os.replace(tmp_meta, self._bundle.cached_meta_path)
            self._bundle.refresh()

            return {
                "status": "updated_html",
                "version": remote.get("version", "v10"),
                "commit": remote.get("commit", ""),
                "notes": remote.get("notes", ""),
                "size_kb": round(len(html_bytes) / 1024.0, 1),
            }
        except (urllib.error.URLError, TimeoutError, OSError):
            return {"status": "offline", "local": local}
        except Exception as exc:
            return {"status": "error", "error": str(exc), "local": local}

    def reload_app(self) -> dict[str, Any]:
        """Reload WebView immediately to activate the freshly cached hot-update."""
        if self._window is None:
            return {"ok": False}
        self._bundle.refresh()
        self._window.load_url(f"{self._server.url}?v={int(time.time() * 1000)}")
        return {"ok": True}

    def install_exe_update(self, exe_url: str, expected_sha256: str = "") -> dict[str, Any]:
        """Download new Windows .EXE, verify SHA-256, self-replace & relaunch automatically."""
        if not sys.platform.startswith("win") or not getattr(sys, "frozen", False):
            return {"ok": False, "error": "Tự cập nhật file .EXE chỉ chạy trên bản Windows đóng gói."}
        try:
            exe_bytes = http_get_bytes(f"{exe_url}?t={int(time.time())}", timeout=60.0)
            if expected_sha256:
                got = hashlib.sha256(exe_bytes).hexdigest().lower()
                if got != expected_sha256.strip().lower():
                    return {"ok": False, "error": "Mã SHA-256 file .EXE không khớp."}

            current_exe = Path(sys.executable).resolve()
            new_exe = current_exe.with_suffix(".exe.new")
            new_exe.write_bytes(exe_bytes)

            bat_path = Path(tempfile.gettempdir()) / f"update_dicom_stl_{os.getpid()}.bat"
            bat_content = (
                "@echo off\r\n"
                "ping 127.0.0.1 -n 3 >nul\r\n"
                f'move /y "{new_exe}" "{current_exe}" >nul\r\n'
                f'start "" "{current_exe}"\r\n'
                'del "%~f0"\r\n'
            )
            bat_path.write_text(bat_content, encoding="utf-8")
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(["cmd", "/c", str(bat_path)], creationflags=creation_flags, close_fds=True)

            if self._window is not None:
                threading.Timer(0.25, self._window.destroy).start()
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def save_file(self, filename: str, b64_data: str) -> dict[str, Any]:
        """Open native Windows Save As dialog and write STL / project bytes to disk."""
        if self._window is None:
            return {"ok": False, "error": "Cửa sổ ứng dụng chưa sẵn sàng."}

        lower = filename.lower()
        if lower.endswith(".stl"):
            file_types = ("3D STL Mesh (*.stl)", "All files (*.*)")
        elif lower.endswith(".json"):
            file_types = ("CT Studio Project (*.ctproj.json;*.json)", "All files (*.*)")
        else:
            file_types = ("All files (*.*)",)

        try:
            save_dialog_type = getattr(webview, "SAVE_DIALOG", None)
            if save_dialog_type is None and hasattr(webview, "FileDialog"):
                save_dialog_type = webview.FileDialog.SAVE

            result = self._window.create_file_dialog(
                save_dialog_type,
                directory=self._last_dir,
                save_filename=filename,
                file_types=file_types,
            )
            if not result:
                return {"ok": False, "cancelled": True}

            target_path = result[0] if isinstance(result, (list, tuple)) else str(result)
            if not target_path:
                return {"ok": False, "cancelled": True}

            raw = base64.b64decode(b64_data)
            out_path = Path(target_path)
            out_path.write_bytes(raw)
            self._last_dir = str(out_path.parent)
            return {"ok": True, "path": str(out_path), "bytes": len(raw)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


def main() -> None:
    if sys.platform.startswith("win") and not os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"):
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
            "--enable-gpu-rasterization --ignore-gpu-blocklist --enable-webgl --use-angle=d3d11"
        )
    root = resource_root()
    static_dir = root / "static"
    if not (static_dir / "index.html").is_file():
        raise FileNotFoundError(f"Không tìm thấy static/index.html tại {static_dir}")

    bundle = ActiveBundle(static_dir)
    server = LoopbackServer(bundle)
    server.start()

    api = DesktopApi(bundle, server)
    window = webview.create_window(
        title="DICOM → STL Studio (Offline PC)",
        url=server.url,
        js_api=api,
        width=1380,
        height=880,
        min_size=(960, 640),
        background_color="#0b0f17",
        confirm_close=False,
    )
    api.attach_window(window)

    try:
        gui_backend = "edgechromium" if sys.platform.startswith("win") else None
        webview.start(gui=gui_backend, debug=False)
    finally:
        server.stop()


if __name__ == "__main__":
    main()
