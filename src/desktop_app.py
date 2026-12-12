"""Desktop launcher for the monitor system dashboard."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import uvicorn
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QMessageBox

from main import app

API_BASE = os.getenv("MONITOR_APP_API_BASE", "http://127.0.0.1:8000").rstrip("/")
APP_URL = f"{API_BASE}/app/"
HEALTH_URL = f"{API_BASE}/healthz"
STARTUP_TIMEOUT_SECONDS = 20
LOG_PATH = Path.home() / "monitor_desktop.log"


def write_log(message: str) -> None:
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"[{timestamp}] {message}\n")
    except OSError:
        pass


def _port_from_url(url: str) -> int:
    parsed = urlparse(url)
    if parsed.port:
        return parsed.port
    return 443 if parsed.scheme == "https" else 80


def _host_from_url(url: str) -> str:
    parsed = urlparse(url)
    return parsed.hostname or "127.0.0.1"


def backend_healthy(url: str = HEALTH_URL, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, ValueError):
        return False


def can_bind_port(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def run_backend_server() -> int:
    write_log("backend child process starting")
    host = _host_from_url(API_BASE)
    port = _port_from_url(API_BASE)
    uvicorn.run(app, host=host, port=port, log_level="warning", access_log=False)
    return 0


class BackendController:
    def __init__(self) -> None:
        self.process: Optional[subprocess.Popen] = None

    def ensure_running(self) -> None:
        write_log("ensure_running called")
        if backend_healthy():
            write_log("backend already healthy")
            return

        host = _host_from_url(API_BASE)
        port = _port_from_url(API_BASE)
        write_log(f"backend not healthy, target={host}:{port}")
        if not can_bind_port(host, port):
            write_log("port bind test failed, skip internal startup")
            return

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        command = [sys.executable]
        if getattr(sys, "frozen", False):
            command.append("--serve")
        else:
            command.extend([str(Path(__file__).resolve()), "--serve"])

        self.process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        write_log(f"backend subprocess started pid={self.process.pid}")

    def poll_failed(self) -> bool:
        if not self.process:
            return False
        failed = self.process.poll() is not None and not backend_healthy()
        if failed:
            write_log(f"backend subprocess exited code={self.process.returncode}")
        return failed

    def stop(self) -> None:
        if not self.process or self.process.poll() is not None:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)


class MonitorDesktopWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.backend = BackendController()
        self.deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        self.web_view: Optional[QWebEngineView] = None

        self.setWindowTitle("内容安全监控系统")
        self.resize(1440, 920)
        self._build_shell()
        self._start_backend_bootstrap()

    def _build_shell(self) -> None:
        placeholder = QLabel("正在启动本地服务并加载桌面应用...", self)
        placeholder.setStyleSheet("font-size: 18px; padding: 32px;")
        placeholder.setWordWrap(True)
        self.setCentralWidget(placeholder)

        toolbar = self.addToolBar("Navigation")
        toolbar.setMovable(False)

        reload_action = QAction("刷新", self)
        reload_action.triggered.connect(self.reload_page)
        toolbar.addAction(reload_action)

        browser_action = QAction("浏览器打开", self)
        browser_action.triggered.connect(self.open_in_browser)
        toolbar.addAction(browser_action)

        self.statusBar().showMessage("准备启动后端服务...")

        self.startup_timer = QTimer(self)
        self.startup_timer.setInterval(500)
        self.startup_timer.timeout.connect(self._await_backend_ready)

    def _start_backend_bootstrap(self) -> None:
        write_log("window bootstrap start")
        self.backend.ensure_running()
        if backend_healthy():
            write_log("backend healthy immediately after ensure_running")
            self._show_web_app()
            return
        self.startup_timer.start()
        write_log("startup timer started")

    def _await_backend_ready(self) -> None:
        if backend_healthy():
            self.startup_timer.stop()
            write_log("backend became healthy")
            self._show_web_app()
            return

        if self.backend.poll_failed():
            self.startup_timer.stop()
            self._show_startup_error("后端进程启动失败，请检查依赖是否已安装。")
            return

        if time.monotonic() >= self.deadline:
            self.startup_timer.stop()
            write_log("startup timeout reached")
            self._show_startup_error("等待后端服务超时，请确认 8000 端口可用。")
            return

        self.statusBar().showMessage("正在等待后端健康检查通过...")

    def _show_web_app(self) -> None:
        self.web_view = QWebEngineView(self)
        settings = self.web_view.settings()
        settings.setAttribute(QWebEngineSettings.Accelerated2dCanvasEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebGLEnabled, True)
        settings.setAttribute(QWebEngineSettings.ScrollAnimatorEnabled, True)
        self.web_view.setUrl(QUrl(APP_URL))
        self.setCentralWidget(self.web_view)
        self.statusBar().showMessage(f"已连接 {APP_URL}")

    def _show_startup_error(self, message: str) -> None:
        self.statusBar().showMessage(message)
        QMessageBox.critical(self, "启动失败", f"{message}\n\n详细日志可查看:\n{LOG_PATH}")

    def reload_page(self) -> None:
        if self.web_view:
            self.web_view.reload()

    def open_in_browser(self) -> None:
        QDesktopServices.openUrl(QUrl(APP_URL))

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.backend.stop()
        super().closeEvent(event)


def main() -> int:
    if "--serve" in sys.argv:
        return run_backend_server()

    if os.getenv("MONITOR_APP_DISABLE_GPU") == "1":
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"

    qt_app = QApplication(sys.argv)
    window = MonitorDesktopWindow()
    window.show()
    return qt_app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
