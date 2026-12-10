"""Consulta puntual de GitHub con red asíncrona de Qt y plazo total."""

import json

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from macronet.updates import RELEASES_API, latest_windows_release

CONNECTION_ERROR = (
    "No fue posible verificar las actualizaciones. Comprueba tu conexión a Internet "
    "e inténtalo nuevamente."
)
GITHUB_ERROR = "No fue posible consultar las versiones disponibles. Inténtalo más tarde."


class UpdateCheck(QObject):
    found = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = QNetworkAccessManager(self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._timeout)
        self.reply = None
        self.releases = []
        self.page = 1

    def start(self):
        if self.reply is not None:
            return
        self.releases = []
        self.page = 1
        self.timer.start(15000)
        self._request_page()

    def _request_page(self):
        request = QNetworkRequest(QUrl(f"{RELEASES_API}?per_page=100&page={self.page}"))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"MacroNet-Transport")
        request.setRawHeader(b"X-GitHub-Api-Version", b"2022-11-28")
        # No enviar credenciales ni aceptar redirecciones a otros destinos.
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        self.reply = self.manager.get(request)
        reply = self.reply
        reply.finished.connect(lambda: self._finished(reply))

    def cancel(self):
        self.timer.stop()
        reply, self.reply = self.reply, None
        if reply is not None:
            reply.abort()
            reply.deleteLater()

    def _timeout(self):
        self.cancel()
        self.failed.emit(CONNECTION_ERROR)

    def _finished(self, reply):
        if reply is not self.reply:
            return
        self.reply = None
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        error = reply.error()
        data = bytes(reply.readAll())
        link = bytes(reply.rawHeader("Link"))
        reply.deleteLater()
        if status != 200 or error != QNetworkReply.NetworkError.NoError:
            self.timer.stop()
            self.failed.emit(GITHUB_ERROR if status is not None else CONNECTION_ERROR)
            return
        try:
            page = json.loads(data)
            if not isinstance(page, list):
                raise ValueError("Respuesta de GitHub no válida.")
            self.releases.extend(page)
            if b'rel="next"' in link:
                self.page += 1
                self._request_page()
                return
            release = latest_windows_release(self.releases)
            if release is None:
                raise ValueError("No hay instaladores estables válidos.")
        except (ValueError, TypeError):
            self.timer.stop()
            self.failed.emit(GITHUB_ERROR)
            return
        self.timer.stop()
        self.found.emit(release)
