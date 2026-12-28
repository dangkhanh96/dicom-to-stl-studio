#!/usr/bin/env python3
"""
DICOM -> STL Studio — Native Offline Windows Desktop Application.

Bundles static/index.html (100% offline, zero CDN/internet required) inside a native
Windows Edge WebView2 window using pywebview, served over an internal 127.0.0.1
ephemeral loopback server, with a native Windows "Save As..." dialog bridge for
Binary .STL meshes and .ctproj.json session files.
"""

from __future__ import annotations

import base64
import functools
import http.server
import os
import socketserver
import sys
import threading
from pathlib import Path
from typing import Any

import webview


def resource_root() -> Path:
    """Resolve bundled resources both in PyInstaller --onefile and in source runs."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


class QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    """Serve local offline static assets without noisy stderr logs."""

    def log_message(self, format: str, *args: Any) -> None:
        return


class LoopbackServer:
    """Zero-config local HTTP server strictly bound to 127.0.0.1 on a free port."""

    def __init__(self, directory: Path) -> None:
        handler = functools.partial(QuietStaticHandler, directory=str(directory))
        self._httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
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


class DesktopApi:
    """JS-to-Python bridge exposed as window.pywebview.api inside the WebView."""

    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._last_dir: str = str(Path.home() / "Desktop")
        if not os.path.isdir(self._last_dir):
            self._last_dir = str(Path.home())

    def attach_window(self, window: webview.Window) -> None:
        self._window = window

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
    root = resource_root()
    static_dir = root / "static"
    if not (static_dir / "index.html").is_file():
        raise FileNotFoundError(f"Không tìm thấy static/index.html tại {static_dir}")

    server = LoopbackServer(static_dir)
    server.start()

    api = DesktopApi()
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
        # On Windows 10/11, edgechromium (WebView2) is built-in and supports full WebGL2 + DecompressionStream
        gui_backend = "edgechromium" if sys.platform.startswith("win") else None
        webview.start(gui=gui_backend, debug=False)
    finally:
        server.stop()


if __name__ == "__main__":
    main()
