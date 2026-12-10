"""Versiones, respuestas HTTP, cancelación y mensajes del verificador."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

import pytest
from PySide6.QtCore import QEvent, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from macronet import __version__
from macronet.ui import about_dialog, update_check
from macronet.updates import REPOSITORY, WindowsRelease, latest_windows_release, version_key

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def release(version, *, draft=False, prerelease=False, installer=True):
    tag = f"windows-v{version}"
    filename = f"MacroNet-Transport-{version}-Windows-x64-Setup.exe"
    return {
        "tag_name": tag, "draft": draft, "prerelease": prerelease,
        "assets": [{
            "name": filename, "size": 100, "state": "uploaded",
            "browser_download_url": f"{REPOSITORY}/releases/download/{tag}/{filename}",
        }] if installer else [],
    }


def test_latest_uses_numeric_versions_and_valid_stable_windows_assets():
    misleading = release("4.0.0")
    misleading["assets"][0]["browser_download_url"] = "https://example.com/setup.exe"
    empty = release("5.0.0")
    empty["assets"][0]["size"] = 0
    other = release("6.0.0")
    other["tag_name"] = "v6.0.0"
    assert latest_windows_release([
        release("3.4.9"), release("3.4.10"), release("9.0.0", draft=True),
        release("8.0.0", prerelease=True), release("7.0.0", installer=False),
        release("10.0.0-preview.1"), misleading, empty, other,
    ]) == WindowsRelease("3.4.10")
    assert version_key("3.4.10") > version_key("3.4.9")
    assert latest_windows_release([release("9.0.0", prerelease=True)]) is None
    assert WindowsRelease("3.4.10").url == f"{REPOSITORY}/releases/tag/windows-v3.4.10"


@pytest.mark.parametrize("bad", [{"message": "Rate limit"}, [None], [{"tag_name": None}]])
def test_unexpected_api_response_is_not_latest_version(bad):
    with pytest.raises(ValueError):
        latest_windows_release(bad)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def server():
    """HTTP de loopback: respuestas controladas sin depender de GitHub ni Internet."""
    responses = {}
    unblock = Event()
    requested = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requested.append(self.path)
            code, body, headers = responses[self.path]
            if body is None:
                unblock.wait(5)
                body = b"[]"
            self.send_response(code)
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

        def log_message(self, *_):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=http.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{http.server_port}/releases", responses, requested
    finally:
        unblock.set()
        http.shutdown()
        http.server_close()
        worker.join(timeout=2)


def wait_for(check, *, cancel_after=None):
    results = []
    loop = QEventLoop()
    check.found.connect(lambda item: (results.append(item), loop.quit()))
    check.failed.connect(lambda item: (results.append(item), loop.quit()))
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(5)
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(loop.quit)
    timeout.start(3000 if cancel_after is None else cancel_after + 150)
    check.start()
    if cancel_after is not None:
        QTimer.singleShot(cancel_after, check.cancel)
    loop.exec()
    timer.stop()
    timeout.stop()
    check.cancel()
    check.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    return results, ticks


def test_network_pagination_and_release_selection(app, server, monkeypatch):
    url, responses, requested = server
    monkeypatch.setattr(update_check, "RELEASES_API", url)
    responses["/releases?per_page=100&page=1"] = (
        200, json.dumps([release("3.4.9")]).encode(), {"Link": '<ignored>; rel="next"'},
    )
    responses["/releases?per_page=100&page=2"] = (
        200, json.dumps([release("3.4.10")]).encode(), {},
    )
    results, _ = wait_for(update_check.UpdateCheck())
    assert results == [WindowsRelease("3.4.10")]
    assert len(requested) == 2


@pytest.mark.parametrize("code,body", [(403, b"{}"), (503, b""), (200, b"not json"), (200, b"[]")])
def test_github_errors(app, server, monkeypatch, code, body):
    url, responses, _ = server
    monkeypatch.setattr(update_check, "RELEASES_API", url)
    responses["/releases?per_page=100&page=1"] = (code, body, {})
    assert wait_for(update_check.UpdateCheck())[0] == [update_check.GITHUB_ERROR]


def test_deadline_responsiveness_and_cancellation(app, server, monkeypatch):
    url, responses, _ = server
    monkeypatch.setattr(update_check, "RELEASES_API", url)
    responses["/releases?per_page=100&page=1"] = (200, None, {})
    check = update_check.UpdateCheck()
    original_start = check.timer.start
    monkeypatch.setattr(check.timer, "start", lambda _: original_start(150))
    results, ticks = wait_for(check)
    assert results == [update_check.CONNECTION_ERROR]
    assert len(ticks) > 3
    results, ticks = wait_for(update_check.UpdateCheck(), cancel_after=50)
    assert not results and ticks


def test_no_connection(app, monkeypatch):
    # Abort before the first HTTP response: simulates a disconnected server.
    monkeypatch.setattr(update_check, "RELEASES_API", "http://127.0.0.1:0/releases")
    assert wait_for(update_check.UpdateCheck())[0] == [update_check.CONNECTION_ERROR]


def test_about_messages_and_browser_action(app, monkeypatch):
    monkeypatch.setattr(about_dialog, "WINDOWS", True)
    dialog = about_dialog.AboutDialog()
    information, warning, opened, messages = [], [], [], []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: information.append(a[-1]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warning.append(a[-1]))
    monkeypatch.setattr(about_dialog.QDesktopServices, "openUrl", lambda url: opened.append(url))
    dialog._update_found(WindowsRelease(__version__))
    assert "última versión" in information[0]
    dialog._update_failed(update_check.CONNECTION_ERROR)
    assert warning == [update_check.CONNECTION_ERROR]

    def choose_download(box):
        messages.append(box.text())
        button = next(b for b in box.buttons() if b.text() == "Ir a la descarga")
        button.click()

    monkeypatch.setattr(QMessageBox, "exec", choose_download)
    dialog._update_found(WindowsRelease("99.0.0"))
    assert __version__ in messages[0] and "99.0.0" in messages[0]
    assert opened[0].toString() == WindowsRelease("99.0.0").url
    dialog.reject()
    dialog.deleteLater()
    monkeypatch.setattr(about_dialog, "WINDOWS", False)
    dialog = about_dialog.AboutDialog()
    assert all(b.text() != "Verificar actualización" for b in dialog.findChildren(QPushButton))
    dialog.deleteLater()
