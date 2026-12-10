"""Descripción y contacto del autor, sin envíos automáticos de información."""

import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from macronet import __version__
from macronet.ui.update_check import UpdateCheck
from macronet.updates import version_key

WINDOWS = sys.platform == "win32"
CONTACT_EMAIL = "prof.benitezgh@gmail.com"


def contact_url():
    return QUrl("mailto:" + CONTACT_EMAIL + "?subject=Sugerencias%20sobre%20MacroNet%20Transport")


class ContactDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Contacto")
        layout = QVBoxLayout(self)
        text = QLabel(
            "Héctor Alonso Benítez García\nSugerencias y comentarios sobre MacroNet Transport:"
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        email = QLabel(CONTACT_EMAIL)
        email.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(email)
        write = QPushButton("Escribir sugerencia…")
        write.clicked.connect(lambda: QDesktopServices.openUrl(contact_url()))
        layout.addWidget(write)
        copy = QPushButton("Copiar correo")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(CONTACT_EMAIL))
        layout.addWidget(copy)
        note = QLabel("Se abrirá su aplicación de correo. Revise el mensaje antes de enviarlo.")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Cerrar")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Acerca de MacroNet Transport")
        self.resize(520, 360)
        layout = QVBoxLayout(self)
        description = QLabel(
            f"MacroNet Transport {__version__}\n\n"
            "Modelo educativo de transporte de cuatro etapas para macrosimulación: "
            "generación y atracción, distribución gravitacional, elección modal y asignación "
            "Todo-o-Nada o equilibrio de Wardrop. Incluye calibración estadística, tarifas por "
            "modo, comparación de escenarios y microsimulación opcional con SUMO.\n\n"
            "Autor: Héctor Alonso Benítez García\n"
            "Software libre · GPL-3.0-only\nCopyright © 2026 Héctor Alonso Benítez García"
        )
        description.setWordWrap(True)
        layout.addWidget(description)
        contact = QPushButton("Contacto")
        contact.clicked.connect(self._contact)
        layout.addWidget(contact)
        if WINDOWS:
            self.update_button = QPushButton("Verificar actualización")
            self.update_button.clicked.connect(self._check_update)
            layout.addWidget(self.update_button)
            self.update_check = UpdateCheck(self)
            self.update_check.found.connect(self._update_found)
            self.update_check.failed.connect(self._update_failed)
            self.finished.connect(self.update_check.cancel)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Cerrar")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _contact(self):
        dialog = ContactDialog(self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _check_update(self):
        self.update_button.setEnabled(False)
        self.update_button.setText("Verificando…")
        self.update_check.start()

    def _reset_update_button(self):
        self.update_button.setEnabled(True)
        self.update_button.setText("Verificar actualización")

    def _update_found(self, release):
        self._reset_update_button()
        if version_key(release.version) <= version_key(__version__):
            QMessageBox.information(
                self, "Actualizaciones",
                "Tienes instalada la última versión disponible de MacroNet Transport.",
            )
            return
        message = QMessageBox(self)
        message.setWindowTitle("Actualizaciones")
        message.setText(
            f"Nueva actualización disponible.\n\nVersión instalada: {__version__}\n"
            f"Versión disponible: {release.version}\n\n"
            "Puede instalar la nueva versión sin desinstalar la anterior."
        )
        download = message.addButton("Ir a la descarga", QMessageBox.ButtonRole.AcceptRole)
        close = message.addButton("Cerrar", QMessageBox.ButtonRole.RejectRole)
        message.setDefaultButton(close)
        message.exec()
        if message.clickedButton() is download:
            QDesktopServices.openUrl(QUrl(release.url))

    def _update_failed(self, text):
        self._reset_update_button()
        QMessageBox.warning(self, "Actualizaciones", text)
