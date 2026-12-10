"""Integración sin alterar la apariencia: edición, proyectos, reportes y contacto."""

import copy
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QDesktopServices, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QFileDialog,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStyle,
    QStyleOptionComboBox,
    QStyleOptionSpinBox,
)

from macronet.application import MainWindow  # noqa: E402
from macronet.domain.fares import SCHEMES, distance_csv  # noqa: E402
from macronet.exporters import build_summary_tex  # noqa: E402
from macronet.project import load_project  # noqa: E402
from macronet.ui.about_dialog import CONTACT_EMAIL, ContactDialog  # noqa: E402
from macronet.ui.fares_dialog import FaresDialog, fill  # noqa: E402
from macronet.ui.project_state import capture_document  # noqa: E402


@pytest.fixture
def window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: pytest.fail(str(a[-1])))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Discard)
    window = MainWindow()
    assert window._load_demonstration()
    yield window
    window._dirty = False
    window.close()
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def test_dialog_preview_and_cancel_do_not_mutate_exercise(window):
    modal = window.centralWidget().widget(3)
    before = capture_document(window.centralWidget())
    dialog = FaresDialog(modal)
    dialog.mode.setCurrentIndex(1)
    dialog.scheme.setCurrentIndex(dialog.scheme.findData("flat"))
    dialog.fixed.setValue(12)
    dialog.source.setCurrentIndex(dialog.source.findData("estimated"))
    dialog.provenance.setText("Medición provisional")
    dialog.distances.item(0, 1).setText("10")
    preview = dialog.preview()
    assert preview.od_results[0][1].alternatives[1].monetary_cost == 12
    dialog.reject()
    assert capture_document(window.centralWidget()) == before
    dialog.deleteLater()


def _wheel_down(widget):
    position = widget.rect().center()
    QApplication.sendEvent(widget, QWheelEvent(
        QPointF(position), QPointF(widget.mapToGlobal(position)), QPoint(), QPoint(0, -120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase,
        False,
    ))


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_fares_mouse_and_keyboard_controls_without_wheel_edits(window, theme):
    window.appearance.set_mode(theme)
    dialog = FaresDialog(window.centralWidget().widget(3))
    dialog.resize(940, 480)
    dialog.show()
    try:
        QApplication.processEvents()
        source = dialog.source
        option = QStyleOptionComboBox()
        source.initStyleOption(option)
        arrow = source.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxArrow, source
        )
        for scheme in SCHEMES:
            dialog.scheme.setCurrentIndex(dialog.scheme.findData(scheme))
            source.setCurrentIndex(source.findData("network"))
            assert source.isEnabled() and dialog.provenance.isEnabled()
            assert dialog.distances.isEnabled()
            QTest.mouseClick(source, Qt.MouseButton.LeftButton, pos=arrow.center())
            assert source.view().isVisible()
            QTest.keyClick(source.view(), Qt.Key.Key_Down)
            QTest.keyClick(source.view(), Qt.Key.Key_Return)
            assert not source.view().isVisible()
            assert source.currentData() == "estimated"

        for spin in (dialog.fixed, dialog.rate):
            assert spin.isEnabled()  # Último esquema: mixta.
            spin.setValue(8)
            option = QStyleOptionSpinBox()
            spin.initStyleOption(option)
            for subcontrol, expected in (
                (QStyle.SubControl.SC_SpinBoxUp, 8.5),
                (QStyle.SubControl.SC_SpinBoxDown, 8),
            ):
                rect = spin.style().subControlRect(
                    QStyle.ComplexControl.CC_SpinBox, option, subcontrol, spin
                )
                assert rect.width() >= 20
                QTest.mouseClick(spin, Qt.MouseButton.LeftButton, pos=rect.center())
                assert spin.value() == expected
            spin.selectAll()
            QTest.keyClicks(spin, "13" + spin.locale().decimalPoint() + "125")
            spin.interpretText()
            assert spin.value() == pytest.approx(13.125)

        scroll = dialog.findChild(QScrollArea).verticalScrollBar()
        for widget, get_value in (
            (dialog.fixed.lineEdit(), dialog.fixed.value), (source, source.currentData)
        ):
            scroll.setValue(0)
            previous = get_value()
            _wheel_down(widget)
            assert get_value() == previous
            assert scroll.value() > 0
    finally:
        dialog.close()
        dialog.deleteLater()


def test_optional_distances_csv_and_mnet_roundtrip(window, monkeypatch, tmp_path):
    modal = window.centralWidget().widget(3)
    original = modal.current_result

    def edit(dialog):
        dialog.mode.setCurrentIndex(1)
        csv_path = tmp_path / "distancias.csv"
        rows = [["1", "2", "10", ""], *([[""] * 4] * 3)]
        csv_path.write_text(distance_csv(dialog.names, rows), encoding="utf-8")
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(csv_path), ""))
        dialog._import_distances()  # También se pueden capturar datos en cálculo actual.
        exported = tmp_path / "exportadas.csv"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(exported), ""))
        dialog._export_distances()
        assert exported.read_text(encoding="utf-8-sig") == distance_csv(dialog.names, rows)
        dialog.source.setCurrentIndex(dialog.source.findData("estimated"))
        dialog.provenance.setText("Estimación a partir de centroides")
        assert dialog.preview() == original
        dialog.scheme.setCurrentIndex(dialog.scheme.findData("flat"))
        dialog.fixed.setValue(8)
        dialog.mode.setCurrentIndex(0)
        dialog.distances.item(0, 1).setText("77")
        dialog.mode.setCurrentIndex(1)
        assert dialog.distances.item(0, 1).text() == "2"
        assert dialog.distances.item(0, 2).text() == "10"
        assert dialog.provenance.text() == "Estimación a partir de centroides"
        preview = dialog.preview()
        assert [od.alternatives[1].monetary_cost for od in preview.od_results[0]] == [8] * 4
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(FaresDialog, "exec", edit)
    modal._edit_fares()
    path = tmp_path / "distancias.mnet"
    assert window._write_project(path)
    expected = capture_document(window.centralWidget())
    assert window.open_project_path(path)
    assert capture_document(window.centralWidget()) == expected
    profiles = window.centralWidget().widget(3).fare_profiles
    assert profiles[0]["distances"][0][1] == "77"
    assert profiles[1]["distances"][0] == ["1", "2", "10", ""]
    assert profiles[1]["distance_source"] == "estimated"


def apply_tariff(modal, monkeypatch):
    def edit(dialog):
        dialog.mode.setCurrentIndex(1)
        dialog.scheme.setCurrentIndex(dialog.scheme.findData("bands"))
        fill(dialog.bands, [["5", "8"], ["10", "12"], ["", "25"]])
        dialog.source.setCurrentIndex(dialog.source.findData("network"))
        dialog.provenance.setText("Red & medición 2026")
        fill(dialog.distances, [["1", "7.5", "11", "4"] for _ in range(4)])
        dialog.preview()
        inputs = dialog.snapshot()
        dialog.scenarios = [dict(name="Base & tarifa", inputs=inputs)]
        more = copy.deepcopy(inputs)
        more["fare_profiles"][1]["scheme"] = "flat"
        more["fare_profiles"][1]["fixed"] = 20
        dialog.scenarios.append(dict(name="Plana 20", inputs=more))
        return FaresDialog.DialogCode.Accepted

    monkeypatch.setattr(FaresDialog, "exec", edit)
    modal._edit_fares()


def test_apply_roundtrip_report_and_scenarios_preserve_inputs(window, monkeypatch, tmp_path):
    tabs = window.centralWidget()
    modal = tabs.widget(3)
    original_modes = modal.fare_snapshot()["modes"]
    original_total = modal.current_result.total_trips
    apply_tariff(modal, monkeypatch)
    assert modal.fare_snapshot()["modes"] == original_modes
    assert modal.current_result.total_trips == original_total
    assert modal.current_result.od_results[0][1].alternatives[1].monetary_cost == 12
    assert window._dirty
    expected = capture_document(tabs)
    path = tmp_path / "tariffs.mnet"
    assert window._write_project(path)
    assert window.open_project_path(path)
    assert capture_document(window.centralWidget()) == expected
    summary = window.centralWidget().widget(5)
    tex = build_summary_tex(
        summary.generation_result,
        summary.distribution_result,
        summary.mode_choice_result,
        summary.assignment_result,
        summary.assigned_mode,
        "Héctor",
        fare_scenarios=expected["fare_scenarios"],
    )
    assert "Tarifas y costos de viaje" in tex and "Distancia (km)" in tex
    assert "Red \\& medición 2026" in tex and "Base \\& tarifa" in tex
    assert "letterpaper" in tex and "fontenc" not in tex
    (tmp_path / "fares-report.tex").write_text(tex, encoding="utf-8")


@pytest.mark.parametrize("version", [1, 2, 3])
def test_old_projects_reopen_with_original_modal_costs(window, tmp_path, version):
    document = capture_document(window.centralWidget())
    original = window.centralWidget().widget(3).current_result
    document["format_version"] = version
    document.pop("fare_scenarios")
    for section in ("draft", "calculated"):
        document[section]["modal"].pop("fare_profiles")
    path = tmp_path / f"old-{version}.mnet"
    path.write_text(json.dumps(document), encoding="utf-8")
    assert load_project(path)["format_version"] == 4
    assert window.open_project_path(path)
    assert window.centralWidget().widget(3).current_result == original


def test_contact_uses_confirmed_address_and_only_opens_mail_client(window, monkeypatch):
    urls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: urls.append(url) or True)
    dialog = ContactDialog(window)
    for button in dialog.findChildren(QPushButton):
        if button.text() == "Escribir sugerencia…":
            button.click()
        if button.text() == "Copiar correo":
            button.click()
    assert CONTACT_EMAIL == "prof.benitezgh@gmail.com"
    assert len(urls) == 1 and urls[0].scheme() == "mailto" and urls[0].path() == CONTACT_EMAIL
    assert QApplication.clipboard().text() == CONTACT_EMAIL
    dialog.deleteLater()


def test_summary_displays_indicators_and_labels_old_sumo_results(window):
    summary = window.centralWidget().widget(5)
    assert "Zonas:" in summary.generation_label.text()
    assert "Modo predominante:" in summary.mode_leading.text()
    assert "Tiempo medio interzonal:" in summary.assignment_label.text()
    assert not summary.mode_chart.isHidden()
    assert not summary.congestion_chart.isHidden()
    summary.microsimulation_provider = lambda: {
        "stale": True,
        "last_run": {
            "status": "completed",
            "statistics": {
                "inserted": 10,
                "arrived": 8,
                "running": 1,
                "pending": 1,
                "mean_duration_s": 60.0,
                "mean_waiting_s": None,
                "mean_time_loss_s": 12.0,
            },
        },
    }
    summary.refresh_sumo()
    assert not summary.sumo_group.isHidden()
    assert "Resultado anterior" in summary.sumo_label.text()
    assert "60.00 s" in summary.sumo_label.text()
    assert "sin llegadas" in summary.sumo_label.text()
    summary.microsimulation_provider = lambda: {"last_run": {"status": "prepared"}}
    summary.refresh_sumo()
    assert summary.sumo_group.isHidden()


def test_summary_charts_follow_light_and_dark_appearance(window):
    summary = window.centralWidget().widget(5)
    for theme, expected in (("dark", 0.2), ("light", 0.9)):
        window.appearance.set_mode(theme)
        for chart in (summary.mode_chart, summary.congestion_chart):
            chart.draw()
            red, green, blue, _ = chart.figure.get_facecolor()
            assert (red < expected) if theme == "dark" else (red > expected)
            assert red == pytest.approx(green) == pytest.approx(blue)


def test_saving_only_scenarios_does_not_recalculate_or_change_current_parameters(
    window, monkeypatch
):
    modal = window.centralWidget().widget(3)
    assignment = window.centralWidget().widget(4)
    original_result = modal.current_result
    original_assignment = assignment.current_result
    original_inputs = modal.fare_snapshot()

    def save_only(dialog):
        dialog.scenarios.append(dict(name="Referencia", inputs=dialog.snapshot()))
        return FaresDialog.DialogCode.Accepted

    monkeypatch.setattr(FaresDialog, "exec", save_only)
    modal._edit_fares()
    assert modal.current_result is original_result
    assert assignment.current_result is original_assignment
    assert modal.fare_snapshot() == original_inputs
    assert modal.fare_scenarios[0]["name"] == "Referencia"


def test_cost_preview_is_cleared_when_fare_or_distance_changes(window):
    dialog = FaresDialog(window.centralWidget().widget(3))
    dialog.mode.setCurrentIndex(1)
    dialog.scheme.setCurrentIndex(dialog.scheme.findData("flat"))
    dialog.fixed.setValue(8)
    dialog.preview()
    assert dialog.costs.item(0, 0).text() == "8"
    dialog.fixed.setValue(12)
    assert dialog.costs.item(0, 0) is None
    dialog.deleteLater()
