"""Prueba integral del ejecutable instalado, sin pytest ni intérprete externo."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def check_installation(parent, previous_project=None):
    import numpy as np
    import pandas as pd
    from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

    from macronet import __version__
    from macronet.application import MainWindow
    from macronet.domain.calibration import fit_generation
    from macronet.exporters import save_assignment_graphml, save_od_csv
    from macronet.project import load_project
    from macronet.sumo.runner import bundled_bin_directory, detect_tools, run_scenario
    from macronet.sumo.scenario import Node, Road, Settings
    from macronet.ui.appearance import FONT_DIRECTORY
    from macronet.ui.fares_dialog import FaresDialog
    from macronet.ui.project_state import capture_document

    parent = Path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    result = {"version": __version__, "python": sys.version, "checks": []}

    def failed_dialog(*args, **kwargs):
        raise RuntimeError(str(args))

    # Un diálogo modal de error haría que la prueba quedara esperando una persona.
    QMessageBox.critical = failed_dialog
    QMessageBox.warning = failed_dialog
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    expected_theme = os.environ.get("MACRONET_EXPECTED_THEME")
    if expected_theme:
        if window.appearance.mode != expected_theme:
            raise RuntimeError("No se conservó la preferencia de apariencia.")
        result["checks"].append("appearance_preference")
    initial_tabs = window.centralWidget()
    if initial_tabs.currentIndex() != 0 or initial_tabs.widget(5).export_button.isEnabled():
        raise RuntimeError("MacroNet debe abrir en Inicio sin calcular un caso ficticio.")
    result["checks"].append("blank_start")
    if sys.platform == "win32":
        from PySide6.QtNetwork import QSslSocket

        from macronet.ui.about_dialog import AboutDialog

        about = AboutDialog(window)
        if about.update_button.text() != "Verificar actualización" or not QSslSocket.supportsSsl():
            raise RuntimeError("El paquete instalado no puede verificar actualizaciones HTTPS.")
        about.deleteLater()
        result["checks"].append("update_checker_tls")

    if previous_project:
        previous = Path(previous_project)
        original = previous.read_bytes()
        if not window.open_project_path(previous):
            raise RuntimeError("No se pudo abrir el ejercicio de la instalación anterior.")
        if previous.read_bytes() != original:
            raise RuntimeError("Se modificó el ejercicio anterior al abrirlo.")
        result["checks"].append("previous_mnet_open")
        window._dirty = False
    if not window._load_demonstration():
        raise RuntimeError("No se pudo cargar el caso demostrativo.")
    window.show()
    app.processEvents()
    tabs = window.centralWidget()
    generation, distribution, modal, assignment = (tabs.widget(i) for i in range(1, 5))
    for widget in (generation, distribution, modal, assignment):
        widget.calculate()
        if widget.current_result is None:
            raise RuntimeError("Una etapa no calculó resultados.")
    result["checks"].append("four_stages_and_qt")
    # El paquete instalado también debe aplicar tarifas y conservarlas en .mnet.
    fares = FaresDialog(modal)
    fares.mode.setCurrentIndex(1)
    fares.scheme.setCurrentIndex(fares.scheme.findData("flat"))
    fares.fixed.setValue(8.50)
    fares.source.setCurrentIndex(fares.source.findData("estimated"))
    fares.distances.item(0, 1).setText("10")
    if fares.preview().od_results[0][1].alternatives[1].monetary_cost != 8.50:
        raise RuntimeError("No se aplicó la tarifa plana.")
    modal.fare_profiles = fares.profiles
    fares.reject()
    fares.deleteLater()
    modal.calculate()
    if modal.current_result.od_results[0][1].alternatives[1].monetary_cost != 8.50:
        raise RuntimeError("La elección modal no recibió la tarifa.")
    result["checks"].append("fares")

    assignment.method_selector.setCurrentIndex(assignment.method_selector.findData("ue"))
    assignment.calculate()
    if assignment.current_result is None:
        raise RuntimeError("Wardrop no produjo resultados.")
    result["checks"].append("wardrop")

    project = parent / "Práctica México.mnet"
    if not window._write_project(project):
        raise RuntimeError("No se guardó el ejercicio.")
    if load_project(project) != capture_document(tabs) or not window.open_project_path(project):
        raise RuntimeError("El ejercicio guardado no se recuperó.")
    result["checks"].append("mnet_roundtrip")
    tabs = window.centralWidget()
    generation, distribution, modal, assignment = (tabs.widget(i) for i in range(1, 5))

    save_od_csv(parent / "matriz.csv", distribution.current_result)
    save_assignment_graphml(
        parent / "red.graphml",
        assignment.current_result,
        assignment.current_result.zone_names,
        assignment.assigned_mode_name,
    )
    # Verifica el mismo recorrido de exportación que utiliza el alumno en Resumen.
    summary = tabs.widget(5)
    report_path = parent / "informe.tex"
    original_text = QInputDialog.getText
    original_filename = QFileDialog.getSaveFileName
    original_information = QMessageBox.information
    try:
        QInputDialog.getText = lambda *_a, **_k: ("Prueba de instalación", True)
        QFileDialog.getSaveFileName = lambda *_a, **_k: (str(report_path), "")
        QMessageBox.information = lambda *_a, **_k: None
        file_menu = window.menuBar().actions()[0].menu()
        export_menu = next(
            action.menu() for action in file_menu.actions() if action.text() == "Exportar"
        )
        export_menu.aboutToShow.emit()
        report_action = next(
            action for action in export_menu.actions() if action.text() == "Informe técnico (.tex)…"
        )
        if not report_action.isEnabled():
            raise RuntimeError("El informe no está disponible en Archivo → Exportar.")
        report_action.trigger()
    finally:
        QInputDialog.getText = original_text
        QFileDialog.getSaveFileName = original_filename
        QMessageBox.information = original_information
    tex = report_path.read_text(encoding="utf-8")
    required = (
        "MacroNet Transport " + __version__,
        r"\usepackage{pgfplots}",
        r"\section{Conclusiones numéricas}",
        r"\section{Matrices y datos de entrada}",
        r"\subsection{Matriz OD distribuida}",
        r"\subsection{Matriz de impedancias de distribución}",
    )
    if r"\usepackage[utf8]{inputenc}" in tex or "{fontenc}" in tex:
        raise RuntimeError("El informe debe omitir inputenc y fontenc.")
    if not all(text in tex for text in required):
        raise RuntimeError("El informe instalado no contiene las mejoras de la versión actual.")
    if tex.count(r"\begin{tikzpicture}") < 2 or r"\includegraphics" in tex:
        raise RuntimeError("El informe debe incluir sus gráficas sin archivos externos.")
    mode_names = [mode.mode_name for mode in modal.current_result.mode_summaries]
    displayed_names = [
        summary.mode_table.item(row, 0).text() for row in range(summary.mode_table.rowCount())
    ]
    if not summary.export_button.isEnabled() or displayed_names != [*mode_names, "Total"]:
        raise RuntimeError("El Resumen no recibió los resultados de las cuatro etapas.")
    tabs.setCurrentIndex(5)
    app.processEvents()
    window.grab().save(str(parent / "resumen.png"))
    result["checks"].append("summary_and_self_contained_report")
    frame = pd.DataFrame({"zona": ["México", "Norte"], "viajes": [12, 7]})
    frame.to_excel(parent / "datos.xlsx", index=False)
    if not pd.read_excel(parent / "datos.xlsx").equals(frame):
        raise RuntimeError("No se recuperó el archivo Excel.")
    result["checks"].append("csv_graphml_tex_excel")

    rng = np.random.default_rng(7)
    x = rng.uniform(1, 20, (40, 2))
    fit = fit_generation(x, 5 + x @ np.array([2, 3]))
    if not np.allclose(list(fit.parameters.values()), [5, 2, 3]):
        raise RuntimeError("Falló la calibración OLS.")
    result["checks"].append("statsmodels_calibration")
    if len(list(FONT_DIRECTORY.glob("*.otf"))) != 4:
        raise RuntimeError("Faltan las fuentes de MacroNet.")
    result["checks"].append("fonts")

    paths, versions = detect_tools()
    if getattr(sys, "frozen", False) and any(
        Path(path).parent != bundled_bin_directory() for path in paths.values()
    ):
        raise RuntimeError("La prueba está usando un SUMO externo.")
    source = dict(
        zone_names=["Centro México", "Norte"],
        centroids=[["Centro México", "A"], ["Norte", "B"]],
        links=[["ab", "A", "B", "1", "1000"], ["ba", "B", "A", "1", "1000"]],
        demand_matrix=[[0, 12], [7, 0]],
        mode_name="Automóvil",
        mode_index=0,
        method="aon",
        alpha=0.15,
        beta=4,
        tolerance=0.0001,
        iterations=100,
        comparison=False,
    )
    simulation_parent = parent / "Escenario México"
    simulation_parent.mkdir(exist_ok=True)
    run = run_scenario(
        simulation_parent,
        source,
        [Node("A", 0, 0), Node("B", 500, 0)],
        [Road("ab", 600, 36, 1), Road("ba", 600, 36, 1)],
        Settings(period_s=60, clearance_s=180, demand_unit="vehicles", confirmed=True),
    )
    stats = run["statistics"]
    if stats["generated"] != 19 or stats["arrived"] != 19 or stats["removed"] != 0:
        raise RuntimeError(f"SUMO no conservó la demanda: {stats}")
    result.update(sumo_paths=paths, sumo_versions=versions, sumo_statistics=stats)
    result["checks"].append("bundled_sumo_19_vehicles")
    # Fuerza un render real de todas las pestañas y de sus lienzos.
    for index in range(tabs.count()):
        window.centralWidget().setCurrentIndex(index)
        app.processEvents()
    window.grab().save(str(parent / "ventana.png"))
    window._dirty = False
    window.close()
    app.processEvents()
    return result
