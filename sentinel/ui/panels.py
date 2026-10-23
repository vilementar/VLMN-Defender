r"""Pulpit: stan systemu, problemy i operacje zbiorcze.

Diagnostyka nie jest osobną zakładką — jej najważniejsze elementy (raport,
lista problemów, tryb audytu ASR, eksport raportu) są tutaj. Dzięki temu po
uruchomieniu aplikacji użytkownik od razu widzi:

* wskaźniki stanu,
* **dwie kolumny problemów** (do naprawy oraz uwagi i stan),
* przycisk uruchamiający analizę na dole,
* operacje zbiorcze i panele systemowe.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import i18n
from ..core import catalog, report as report_mod, settings, shell_ops, system
from ..core.actions import TriState
from . import theme, widgets, workers

if TYPE_CHECKING:
    from .main_window import MainWindow


class MetricCard(QFrame):
    """Kompaktowy kafel wskaźnika (liczba + podpis), bez gradientów i cieni."""

    def __init__(self, title: str, value: str = "—", tone: str = "text", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MetricCard")
        self.setStyleSheet(
            f"QFrame#MetricCard {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        self.title = QLabel(title.upper())
        self.title.setStyleSheet(
            f"color: {theme.DARK.text_faint}; font-size: {theme.SIZE_TINY}px; "
            "font-weight: 600; letter-spacing: 1.0px;"
        )
        layout.addWidget(self.title)

        self.value = QLabel(value)
        self.value.setStyleSheet("font-size: 22px; font-weight: 600;")
        layout.addWidget(self.value)
        self.set_tone(tone)

    def set_value(self, value: str, tone: str = "text") -> None:
        self.value.setText(value)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        color = {
            "text": theme.DARK.text,
            "ok": theme.DARK.ok,
            "warn": theme.DARK.warn,
            "bad": theme.DARK.bad,
            "accent": theme.DARK.accent_bright,
            "dim": theme.DARK.text_dim,
        }.get(tone, theme.DARK.text)
        self.value.setStyleSheet(f"color: {color}; font-size: 22px; font-weight: 600;")


class FindingRow(QFrame):
    """Pojedynczy problem na liście z przyciskiem prowadzącym do opcji."""

    def __init__(self, finding: object, window: "MainWindow", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        severity = str(getattr(finding, "severity", ""))
        accent = theme.DARK.bad if severity == report_mod.SEVERITY_BAD else theme.DARK.warn
        self.setStyleSheet(
            f"QFrame {{ background-color: {theme.DARK.sunken}; "
            f"border-left: 2px solid {accent}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(3)

        title = QLabel(
            i18n.t(
                "{area}: {title}",
                area=str(getattr(finding, "area", "")),
                title=str(getattr(finding, "title", "")),
            )
        )
        title.setStyleSheet("font-weight: 600;")
        title.setWordWrap(True)
        layout.addWidget(title)

        detail = widgets.faint_label(str(getattr(finding, "detail", "")))
        detail.setWordWrap(True)
        layout.addWidget(detail)

        option_id = str(getattr(finding, "option_id", "") or "")
        if option_id and catalog.get_option(option_id) is not None:
            actions = QHBoxLayout()
            action = QPushButton(i18n.t("Przejdź do opcji"))
            action.setCursor(Qt.CursorShape.PointingHandCursor)
            action.clicked.connect(
                lambda _checked=False, oid=option_id: window.open_category_for_option(oid)
            )
            actions.addWidget(action)
            actions.addStretch(1)
            layout.addLayout(actions)


class FindingsColumn(QFrame):
    """Kolumna problemów: nagłówek, lista i pusty stan."""

    def __init__(self, title: str, hint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FindingsColumn")
        self.setStyleSheet(
            f"QFrame#FindingsColumn {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        label = QLabel(title)
        label.setStyleSheet(f"font-size: {theme.SIZE_SECTION}px; font-weight: 600;")
        header.addWidget(label)
        header.addStretch(1)
        self.count = widgets.faint_label("")
        header.addWidget(self.count)
        layout.addLayout(header)

        self.hint = widgets.faint_label(hint)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.rows_box = QWidget()
        self.rows = QVBoxLayout(self.rows_box)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(6)
        layout.addWidget(self.rows_box)
        self.rows_box.setVisible(False)

        self.empty = widgets.dim_label("")
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        layout.addStretch(1)

    def clear(self) -> None:
        while self.rows.count():
            item = self.rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def set_findings(self, findings: list[object], window: "MainWindow", *, empty: str) -> None:
        self.clear()
        if not findings:
            self.rows_box.setVisible(False)
            self.empty.setText(empty)
            self.empty.setVisible(True)
            self.count.setText("")
            return
        self.empty.setVisible(False)
        self.rows_box.setVisible(True)
        self.count.setText(str(len(findings)))
        for finding in findings:
            self.rows.addWidget(FindingRow(finding, window))


class DashboardPage(QWidget):
    """Strona główna — stan systemu, problemy, presety i panele."""

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self.window = window
        self.settings = window.settings
        self._report: report_mod.SystemReport | None = None
        self._checking = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 8, 0)
        outer.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        self.layout_root = QVBoxLayout(container)
        self.layout_root.setContentsMargins(0, 0, 0, 0)
        self.layout_root.setSpacing(14)
        scroll.setWidget(container)
        outer.addWidget(scroll)

        self._build_header()
        self._build_metrics()
        self._build_findings()
        self._build_diagnostics()
        self._build_presets()
        self._build_panels()
        self._build_maintenance()

        # Analiza startowa: użytkownik od razu widzi problemy. W trybie
        # offscreen (testy) pomijamy ją, żeby nie uruchamiać PowerShell.
        if self.settings.auto_refresh_on_start and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(2500, self.collect_report)

    # ------------------------------------------------------------------ #
    # Nagłówek i wskaźniki
    # ------------------------------------------------------------------ #

    def _build_header(self) -> None:
        header = QFrame()
        header.setObjectName("DashboardHeader")
        header.setStyleSheet(
            f"QFrame#DashboardHeader {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; "
            f"border-left: 3px solid {theme.DARK.accent}; }}"
        )
        layout = QVBoxLayout(header)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(6)

        title = QLabel(i18n.t("Stan systemu"))
        title.setStyleSheet(f"font-size: {theme.SIZE_TITLE}px; font-weight: 700;")
        layout.addWidget(title)

        self.header_sub = widgets.dim_label(
            i18n.t(
                "Rzeczywisty stan ustawień Windows, wykryte problemy i zalecany zestaw "
                "zmian. Każda modyfikacja jest poprzedzona kopią stanu i weryfikowana "
                "odczytem zwrotnym."
            )
        )
        layout.addWidget(self.header_sub)

        info = system.windows_info()
        self.header_os = QLabel(info.label)
        self.header_os.setStyleSheet(
            f"color: {theme.DARK.text_faint}; font-size: {theme.SIZE_SMALL}px; "
            f"font-family: {theme.mono_stack()};"
        )
        self.header_os.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.header_os.setToolTip(
            f"{info.product_name} {info.edition} {info.display_version} (build {info.build})\n"
            + i18n.t(
                "Funkcje Windows 11 dostępne"
                if info.is_windows11
                else "Funkcje wymagające Windows 11 są ukryte"
            )
        )
        layout.addWidget(self.header_os)
        self.layout_root.addWidget(header)

    def _build_metrics(self) -> None:
        self.layout_root.addWidget(widgets.group_title(i18n.t("Wskaźniki")))
        grid = QGridLayout()
        grid.setSpacing(10)
        self.metric_score = MetricCard(i18n.t("Ocena bezpieczeństwa"), "—", "accent")
        self.metric_enabled = MetricCard(i18n.t("Włączone opcje"), "—", "ok")
        self.metric_problems = MetricCard(i18n.t("Znalezione problemy"), "—", "warn")
        self.metric_options = MetricCard(
            i18n.t("Dostępnych opcji"), str(len(catalog.ALL_OPTIONS)), "text"
        )
        for column, card in enumerate(
            (self.metric_score, self.metric_enabled, self.metric_problems, self.metric_options)
        ):
            grid.addWidget(card, 0, column)
        self.layout_root.addLayout(grid)

    # ------------------------------------------------------------------ #
    # Problemy: dwie kolumny
    # ------------------------------------------------------------------ #

    def _build_findings(self) -> None:
        self.layout_root.addWidget(widgets.group_title(i18n.t("Znalezione problemy")))
        row = QHBoxLayout()
        row.setSpacing(12)

        self.problems_column = FindingsColumn(
            i18n.t("Do naprawy"),
            i18n.t("Problemy, które obniżają bezpieczeństwo lub wydajność."),
        )
        self.notes_column = FindingsColumn(
            i18n.t("Uwagi i stan"),
            i18n.t("Informacje, ostrzeżenia i pozycje już zabezpieczone."),
        )
        row.addWidget(self.problems_column, 1)
        row.addWidget(self.notes_column, 1)
        self.layout_root.addLayout(row)

    def _build_diagnostics(self) -> None:
        """Diagnostyka przeniesiona z osobnej zakładki.

        Najważniejsze elementy są widoczne od razu; pełny raport tekstowy
        i eksport są dostępne po rozwinięciu sekcji.
        """

        box = QFrame()
        box.setStyleSheet(
            f"QFrame {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        layout = QVBoxLayout(box)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        self.hint = widgets.faint_label(
            i18n.t(
                "Analiza trwa zwykle 20-40 sekund i działa w tle. "
                "Interfejs pozostaje responsywny."
            )
        )
        self.hint.setObjectName("HintText")
        layout.addWidget(self.hint)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.run_button = widgets.primary_button(i18n.t("Uruchom pełną diagnostykę"))
        self.run_button.setToolTip(
            i18n.t("Odczytuje Defender, zaporę, DNS, dyski, usługi i reguły ASR")
        )
        self.run_button.clicked.connect(self.collect_report)
        buttons.addWidget(self.run_button)

        self.asr_audit = QPushButton(i18n.t("Tryb audytu ASR"))
        self.asr_audit.setToolTip(
            i18n.t(
                "Loguje zdarzenia reguł ASR bez blokowania — bezpieczny test przed włączeniem."
            )
        )
        self.asr_audit.setCursor(Qt.CursorShape.PointingHandCursor)
        self.asr_audit.clicked.connect(self._asr_audit_mode)
        buttons.addWidget(self.asr_audit)

        self.export_button = QPushButton(i18n.t("Zapisz raport"))
        self.export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_button.clicked.connect(self._export_report)
        buttons.addWidget(self.export_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.findings = QPlainTextEdit()
        self.findings.setObjectName("Console")
        self.findings.setReadOnly(True)
        self.findings.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.findings.setMinimumWidth(0)
        self.findings.setMaximumHeight(230)
        self.findings.setPlaceholderText(
            i18n.t("Pełny raport pojawi się tutaj po uruchomieniu analizy.")
        )
        self.findings.setVisible(False)
        layout.addWidget(self.findings)

        self.toggle_report = QPushButton(i18n.t("Pokaż pełny raport"))
        self.toggle_report.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_report.clicked.connect(self._toggle_report)
        layout.addWidget(self.toggle_report, alignment=Qt.AlignmentFlag.AlignLeft)

        self.layout_root.addWidget(box)

    def _toggle_report(self) -> None:
        visible = not self.findings.isVisible()
        self.findings.setVisible(visible)
        self.toggle_report.setText(
            i18n.t("Ukryj pełny raport") if visible else i18n.t("Pokaż pełny raport")
        )

    # ------------------------------------------------------------------ #
    # Presety, panele, konserwacja
    # ------------------------------------------------------------------ #

    def _build_presets(self) -> None:
        self.layout_root.addWidget(widgets.group_title(i18n.t("Operacje zbiorcze")))

        box = QFrame()
        box.setStyleSheet(
            f"QFrame {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        layout = QVBoxLayout(box)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        safe = catalog.preset_options(include_risky=False)
        title = QLabel(i18n.t("Zastosuj zalecany zestaw"))
        title.setStyleSheet(f"font-size: {theme.SIZE_SECTION}px; font-weight: 600;")
        layout.addWidget(title)

        desc = widgets.dim_label(
            i18n.t(
                "Stosuje {count} bezpiecznych opcji: prywatność, DNS AdGuard przez DoH, "
                "podstawowe reguły ASR, ograniczenie telemetrii, optymalizacje dysku i sieci. "
                "Pomija wszystkie opcje oznaczone jako ryzykowne.",
                count=len(safe),
            )
        )
        layout.addWidget(desc)

        self.restore_check = QCheckBox(i18n.t("Utwórz punkt przywracania systemu przed zmianami"))
        self.restore_check.setChecked(self.settings.create_restore_point_before_bulk)
        self.restore_check.setToolTip(
            i18n.t(
                "Punkt przywracania to najprostszy sposób wycofania wszystkich zmian naraz. "
                "Wymaga włączonej ochrony systemu na dysku C:."
            )
        )
        layout.addWidget(self.restore_check)

        self.confirm_check = QCheckBox(i18n.t("Pytaj o potwierdzenie przed operacjami zbiorczymi"))
        self.confirm_check.setChecked(self.settings.confirm_bulk_changes)
        layout.addWidget(self.confirm_check)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.apply_safe = widgets.primary_button(i18n.t("Zastosuj zalecany zestaw"))
        self.apply_safe.setToolTip(i18n.t("{count} opcji bez ryzykownych", count=len(safe)))
        self.apply_safe.clicked.connect(lambda: self._apply_preset(include_risky=False))

        risky = catalog.preset_options(include_risky=True)
        self.apply_all = widgets.danger_button(
            i18n.t("Zastosuj wszystko ({count})", count=len(risky))
        )
        self.apply_all.setToolTip(i18n.t("Obejmuje także opcje ryzykowne — przeczytaj ich opisy"))
        self.apply_all.clicked.connect(lambda: self._apply_preset(include_risky=True))

        buttons.addWidget(self.apply_safe)
        buttons.addWidget(self.apply_all)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.layout_root.addWidget(box)

    def _build_panels(self) -> None:
        self.layout_root.addWidget(widgets.group_title(i18n.t("Panele systemowe")))
        box = QFrame()
        box.setStyleSheet(
            f"QFrame {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        layout = QGridLayout(box)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(6)
        for index, (name, _target) in enumerate(shell_ops.PANELS):
            button = QPushButton(i18n.t(name))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, n=name: self._open_panel(n))
            layout.addWidget(button, index // 3, index % 3)
        self.layout_root.addWidget(box)

    def _build_maintenance(self) -> None:
        self.layout_root.addWidget(widgets.group_title(i18n.t("Konserwacja")))
        box = QFrame()
        box.setStyleSheet(
            f"QFrame {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        layout = QVBoxLayout(box)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.startup_check = QCheckBox(
            i18n.t("Czyść pliki tymczasowe i pamięć DNS przy każdym starcie systemu")
        )
        self.startup_check.setToolTip(
            i18n.t(
                "Tworzy zadanie w Harmonogramie zadań uruchamiane z opóźnieniem po starcie. "
                "Skrypt mieszka w ProgramData, nie w Temp, więc nie zniknie po czyszczeniu dysku."
            )
        )
        self.startup_check.stateChanged.connect(self._on_startup_toggled)
        layout.addWidget(self.startup_check)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.clean_now = QPushButton(i18n.t("Wyczyść pliki tymczasowe teraz"))
        self.clean_now.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clean_now.clicked.connect(self._clean_now)

        self.flush_now = QPushButton(i18n.t("Wyczyść pamięć DNS"))
        self.flush_now.setCursor(Qt.CursorShape.PointingHandCursor)
        self.flush_now.clicked.connect(self._flush_now)

        self.refresh_button = QPushButton(i18n.t("Odśwież stan"))
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.clicked.connect(lambda: self.window.refresh_states())

        actions.addWidget(self.clean_now)
        actions.addWidget(self.flush_now)
        actions.addWidget(self.refresh_button)
        actions.addStretch(1)
        layout.addLayout(actions)
        self.layout_root.addWidget(box)
        self.layout_root.addStretch(1)

        QTimer.singleShot(120, self.refresh_system_info)

    # ------------------------------------------------------------------ #
    # Akcje
    # ------------------------------------------------------------------ #

    def _apply_preset(self, *, include_risky: bool) -> None:
        self.settings.create_restore_point_before_bulk = self.restore_check.isChecked()
        self.settings.confirm_bulk_changes = self.confirm_check.isChecked()
        settings.save(self.settings)
        self.window.apply_preset(
            include_risky=include_risky,
            create_restore_point=self.restore_check.isChecked(),
        )

    def _open_panel(self, name: str) -> None:
        result = shell_ops.open_panel(name)
        pokaz = i18n.t(name)
        self.window.log(
            i18n.t("Otwarto panel: {name}", name=pokaz)
            if result.ok
            else i18n.t(
                "Nie udało się otworzyć {name}: {message}", name=pokaz, message=result.message
            ),
            level="ok" if result.ok else "error",
        )

    def _on_startup_toggled(self, _state: int) -> None:
        enable = self.startup_check.isChecked()
        if enable and not system.is_admin():
            self.window.log(
                i18n.t("Zadanie przy starcie wymaga uprawnień administratora."), level="error"
            )
            self.startup_check.blockSignals(True)
            self.startup_check.setChecked(False)
            self.startup_check.blockSignals(False)
            return
        worker = workers.StartupTaskWorker(enable=enable)
        worker.finished_with_result.connect(self._on_startup_result)
        self.window._threads.append(workers.start(worker))

    def _on_startup_result(self, ok: bool, detail: str) -> None:
        self.window.log(
            i18n.t("Zadanie konserwacji: {detail}", detail=detail),
            level="ok" if ok else "error",
        )
        if not ok:
            self.startup_check.blockSignals(True)
            self.startup_check.setChecked(not self.startup_check.isChecked())
            self.startup_check.blockSignals(False)

    def _clean_now(self) -> None:
        self.window.log(i18n.t("Czyszczenie plików tymczasowych…"))
        worker = workers.ActionWorker(
            i18n.t("czyszczenie"),
            lambda: shell_ops.clean_temporary_files(include_recycle_bin=True),
        )
        worker.finished_with_result.connect(self._on_action_result)
        self.window._threads.append(workers.start(worker))

    def _flush_now(self) -> None:
        worker = workers.ActionWorker("flush DNS", shell_ops.flush_dns)
        worker.finished_with_result.connect(self._on_action_result)
        self.window._threads.append(workers.start(worker))

    def _on_action_result(self, label: str, ok: bool, detail: str) -> None:
        self.window.log(
            i18n.t("{label}: {detail}", label=label, detail=detail),
            level="ok" if ok else "error",
        )

    def set_busy(self, busy: bool) -> None:
        """Blokuje przyciski operacji zbiorczych na czas innej operacji."""

        for widget in (
            self.apply_safe,
            self.apply_all,
            self.restore_check,
            self.confirm_check,
            self.clean_now,
            self.flush_now,
            self.refresh_button,
            self.startup_check,
            self.run_button,
            self.asr_audit,
        ):
            widget.setEnabled(not busy)

    # ------------------------------------------------------------------ #
    # Diagnostyka
    # ------------------------------------------------------------------ #

    def refresh_system_info(self) -> None:
        """Uaktualnia metryki na podstawie stanów trzymanych w oknie głównym."""

        states = self.window._states
        on_count = sum(1 for s in states.values() if s is TriState.ON)
        self.metric_enabled.set_value(f"{on_count}", "ok")

        try:
            active = shell_ops.is_startup_cleanup_active()
        except Exception:
            active = False
        if self.startup_check.isChecked() != active:
            self.startup_check.blockSignals(True)
            self.startup_check.setChecked(active)
            self.startup_check.blockSignals(False)

        if self._report is None:
            unknown = [
                option
                for option in catalog.ALL_OPTIONS
                if states.get(option.id) is TriState.UNKNOWN
            ]
            self.problems_column.set_findings(
                [
                    report_mod.Finding(
                        option.loc_group,
                        i18n.t("Nie udało się odczytać stanu"),
                        option.loc_title,
                        report_mod.SEVERITY_WARN,
                        option.id,
                    )
                    for option in unknown
                ],
                self.window,
                empty=i18n.t("Brak wykrytych problemów. Uruchom pełną diagnostykę."),
            )

    def collect_report(self) -> None:
        if self._checking:
            return
        self._checking = True
        self.run_button.setEnabled(False)
        self.run_button.setText(i18n.t("Analiza w toku…"))
        self.progress.setVisible(True)
        self.hint.setText(i18n.t("Zbieranie raportu… interfejs pozostaje aktywny."))
        self.window.set_status(i18n.t("Zbieranie raportu diagnostycznego…"))

        worker = workers.ReportWorker()
        worker.report_ready.connect(self.set_report)
        worker.failed.connect(self._on_report_failed)
        worker.done.connect(self._on_report_done)
        self.window._threads.append(workers.start(worker))

    def _on_report_done(self) -> None:
        self._checking = False
        self.progress.setVisible(False)
        self.run_button.setEnabled(True)
        self.run_button.setText(i18n.t("Uruchom pełną diagnostykę"))

    def set_report(self, report: object | None) -> None:
        self._report = report  # type: ignore[assignment]
        if report is None:
            self.problems_column.set_findings([], self.window, empty="")
            self.notes_column.set_findings([], self.window, empty="")
            return

        findings = list(getattr(report, "findings", []))
        problems = [
            f
            for f in findings
            if getattr(f, "severity", "") in (report_mod.SEVERITY_BAD, report_mod.SEVERITY_WARN)
        ]
        notes = [
            f
            for f in findings
            if getattr(f, "severity", "") not in (report_mod.SEVERITY_BAD, report_mod.SEVERITY_WARN)
        ]
        self.problems_column.set_findings(
            problems,
            self.window,
            empty=i18n.t("Brak problemów wymagających naprawy."),
        )
        self.notes_column.set_findings(
            notes,
            self.window,
            empty=i18n.t("Brak dodatkowych uwag."),
        )

        score = int(getattr(report, "score", 0))
        self.set_report_score(score, len(problems))
        self.findings.setPlainText(report_mod.format_report(report))
        self.export_button.setEnabled(True)
        self.hint.setText(
            i18n.t(
                "Raport zebrany w {seconds:.1f} s. Ocena: {score}/100, problemy: {problems}.",
                seconds=getattr(report, "duration_seconds", 0.0),
                score=score,
                problems=len(problems),
            )
        )
        self.window.set_status(i18n.t("Raport gotowy"))
        self.window.log(
            i18n.t("Raport diagnostyczny: ocena {score}/100", score=score),
            level="ok",
        )

    def _on_report_failed(self, message: str) -> None:
        self.findings.setPlainText(
            i18n.t("Nie udało się zebrać raportu:\n\n{message}", message=message)
        )
        self.window.log(
            i18n.t("Raport diagnostyczny nie powiódł się: {message}", message=message),
            level="error",
        )
        self.hint.setText(i18n.t("Raport nie został zebrany."))
        self.window.set_status(i18n.t("Błąd raportu"))

    def set_report_score(self, score: int, problems: int) -> None:
        tone = "ok" if score >= 80 else ("warn" if score >= 55 else "bad")
        self.metric_score.set_value(f"{score}/100", tone)
        self.metric_problems.set_value(str(problems), "warn" if problems else "ok")

    def _asr_audit_mode(self) -> None:
        from ..core import defender

        if not system.is_admin():
            self.window.log(
                i18n.t("Tryb audytu ASR wymaga uprawnień administratora."), level="error"
            )
            return
        self.window.log(i18n.t("Przełączanie wszystkich reguł ASR w tryb audytu…"))

        def handler():
            pairs = [(rule.key, defender.AsrAction.AUDIT) for rule in defender.ASR_RULES]
            return defender.set_asr_rules(pairs)

        worker = workers.ActionWorker(i18n.t("tryb audytu ASR"), handler)
        worker.finished_with_result.connect(
            lambda label, ok, detail: self.window.log(
                i18n.t("{label}: {detail}", label=label, detail=detail),
                level="ok" if ok else "error",
            )
        )
        worker.done.connect(lambda: self.window.refresh_states())
        self.window._threads.append(workers.start(worker))

    def _export_report(self) -> None:
        if self._report is None:
            return
        default_name = "sentinel-raport.txt"
        path, _ = QFileDialog.getSaveFileName(
            self,
            i18n.t("Zapisz raport"),
            os.path.join(settings.config_dir(), default_name),
            i18n.t("Plik tekstowy (*.txt)"),
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(report_mod.format_report(self._report))
            self.window.log(i18n.t("Raport zapisany: {path}", path=path), level="ok")
        except OSError as exc:
            self.window.log(
                i18n.t("Nie udało się zapisać raportu: {exc}", exc=exc), level="error"
            )
