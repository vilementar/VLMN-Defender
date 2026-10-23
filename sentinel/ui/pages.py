r"""Strony kategorii: lista opcji, inspektor szczegolow, panel logu.

Uklad jest celowo "gesty" i narzedziowy, w przeciwienstwie do wersji 1.x,
ktora uzywala duzych kolorowych naglowkow HTML z emoji
(``<h3 style='color:#e57373'>🔒 Prywatność & Bezpieczeństwo</h3>``) i grup
``QGroupBox`` z emoji w tytule.

Tu kazda opcja to jeden wiersz: przelacznik, tytul, identyfikator (mono),
kolumna stanu. Wybrany wiersz trafia do inspektora, ktory pokazuje opis,
ostrzezenie o ryzyku, rzeczywisty stan systemu i przyciski akcji -
w tym "Przywróć stan poprzedni", ktorego w wersji 1.x nie bylo wcale.
"""

from __future__ import annotations


from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import i18n
from ..core import catalog
from ..core.actions import TriState
from . import theme, widgets

# Tekst pokazywany w inspektorze, gdy nie wybrano zadnej opcji. Zdefiniowany
# raz, zeby nie rozjechaly sie dwie jego wersje (kiedys roznily sie ostatnim
# zdaniem, przez co tlumaczenie trafialo tylko w jedna z nich).
INSPECTOR_HINT = (
    "Każda opcja pokazuje rzeczywisty stan odczytany z systemu. "
    "Przed zmianą zapisywana jest kopia dotychczasowych wartości, "
    "którą można przywrócić jednym kliknięciem."
)


class OptionRow(QFrame):
    """Jeden wiersz opcji na liscie."""

    selected_id = pyqtSignal(str)
    toggled_id = pyqtSignal(str, bool)

    def __init__(self, option: catalog.Option, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.option = option
        self.setObjectName("OptionRow")
        self.setProperty("selected", False)
        self.setProperty("risky", bool(option.risky))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self._selected = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 12, 6)
        layout.setSpacing(12)

        self.toggle = widgets.ToggleSwitch()
        self.toggle.setToolTip(option.loc_title)
        self.toggle.toggled.connect(lambda checked: self.toggled_id.emit(self.option.id, checked))
        layout.addWidget(self.toggle)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(2)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.title_label = QLabel(option.loc_title)
        self.title_label.setStyleSheet(f"font-size: {theme.SIZE_BODY}px;")
        # Bez jawnego minimumWidth=0 QLabel wymusza szerokosc rowna dlugosci
        # tekstu, przez co cala strona nie dala sie zwezic (okno wymagalo 1300 px).
        self.title_label.setMinimumWidth(0)
        self.title_label.setToolTip(option.loc_title)
        title_row.addWidget(self.title_label, stretch=1)

        if option.risky:
            risky = QLabel("RYZYKO")
            risky.setStyleSheet(
                f"color: {theme.DARK.warn}; font-size: {theme.SIZE_TINY}px; "
                "font-weight: 600; letter-spacing: 0.8px;"
            )
            title_row.addWidget(risky)
        if option.requires_restart:
            restart = QLabel("RESTART")
            restart.setStyleSheet(
                f"color: {theme.DARK.info}; font-size: {theme.SIZE_TINY}px; "
                "font-weight: 600; letter-spacing: 0.8px;"
            )
            title_row.addWidget(restart)
        title_row.addStretch(1)
        text_box.addLayout(title_row)

        self.id_label = QLabel(option.id)
        self.id_label.setStyleSheet(
            f"color: {theme.DARK.text_faint}; font-family: {theme.mono_stack()}; "
            f"font-size: {theme.SIZE_TINY}px;"
        )
        self.id_label.setMinimumWidth(0)
        text_box.addWidget(self.id_label)

        layout.addLayout(text_box, stretch=1)

        self.badge = widgets.StateBadge("unknown")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.badge.setMinimumWidth(96)
        layout.addWidget(self.badge)

        self.set_state(TriState.UNKNOWN)

    # ------------------------------------------------------------------ #

    def set_state(self, state: TriState) -> None:
        self.badge.set_state(state.value)
        self.toggle.blockSignals(True)
        self.toggle.setChecked(state is TriState.ON, animate=False)
        self.toggle.blockSignals(False)
        if state is TriState.UNKNOWN:
            self.toggle.setEnabled(bool(self.option.on))
        else:
            self.toggle.setEnabled(True)

    def set_busy(self, busy: bool) -> None:
        self.toggle.setEnabled(not busy)

    def set_selected(self, selected: bool) -> None:
        if self._selected == selected:
            return
        self._selected = selected
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() is Qt.MouseButton.LeftButton:
            self.selected_id.emit(self.option.id)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        # Malujemy tlo wiersza recznie, bo QSS dla QFrame z wlasnym
        # ``selected`` jest wygodniejszy niz kaskada stylow na potomkach.
        from PyQt6.QtGui import QPainter, QPen

        painter = QPainter(self)
        palette = theme.DARK
        background = palette.surface if self._selected else palette.sunken
        painter.fillRect(self.rect(), QColor(background))
        pen = QPen(QColor(palette.accent if self._selected else palette.border))
        pen.setWidth(1 if not self._selected else 2)
        painter.setPen(pen)
        rect = self.rect().adjusted(0, 0, -1, -1)
        painter.drawRect(rect)
        painter.end()
        super().paintEvent(event)


class CategoryPage(QWidget):
    """Strona jednej kategorii: pasek narzedzi + grupy opcji."""

    option_activated = pyqtSignal(str, bool)
    option_selected = pyqtSignal(str)

    def __init__(self, category: catalog.Category, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.category = category
        self.rows: dict[str, OptionRow] = {}
        self._selected_id: str | None = None
        self._filter_text = ""
        self._show_risky = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        header = QVBoxLayout()
        header.setContentsMargins(2, 0, 2, 0)
        header.setSpacing(2)
        title = QLabel(category.loc_title.upper())
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        subtitle = widgets.faint_label(category.loc_subtitle)
        subtitle.setObjectName("HintText")
        header.addWidget(subtitle)
        layout.addLayout(header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(i18n.t("Filtruj opcje po nazwie, opisie lub identyfikatorze…"))
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setMaximumWidth(420)
        self.search_box.textChanged.connect(self._on_filter_changed)
        toolbar.addWidget(self.search_box)

        self.risky_check = QCheckBox(i18n.t("Pokaż ryzykowne"))
        self.risky_check.setChecked(True)
        self.risky_check.stateChanged.connect(self._on_risky_toggled)
        toolbar.addWidget(self.risky_check)
        toolbar.addStretch(1)

        self.count_label = widgets.faint_label("")
        toolbar.addWidget(self.count_label)
        layout.addLayout(toolbar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(0, 0, 8, 0)
        self.container_layout.setSpacing(10)
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, stretch=1)

        self._build_rows()

    # ------------------------------------------------------------------ #
    # Budowa
    # ------------------------------------------------------------------ #

    def _build_rows(self) -> None:
        groups = catalog.groups_for_category(self.category.id)
        for group_name, options in groups:
            label = widgets.group_title(group_name)
            self.container_layout.addWidget(label)
            for option in options:
                row = OptionRow(option)
                row.selected_id.connect(self._on_row_selected)
                row.toggled_id.connect(self.option_activated)
                self.rows[option.id] = row
                self.container_layout.addWidget(row)
            spacer = QWidget()
            spacer.setFixedHeight(2)
            self.container_layout.addWidget(spacer)
        self.container_layout.addStretch(1)
        self._apply_filter()

    # ------------------------------------------------------------------ #
    # Filtr
    # ------------------------------------------------------------------ #

    def _on_filter_changed(self, text: str) -> None:
        self._filter_text = (text or "").strip().lower()
        self._apply_filter()

    def _on_risky_toggled(self, _state: int) -> None:
        self._show_risky = self.risky_check.isChecked()
        self._apply_filter()

    def _apply_filter(self) -> None:
        visible = 0
        matches = set()
        if self._filter_text:
            for option in catalog.search(self._filter_text):
                matches.add(option.id)
        for option_id, row in self.rows.items():
            show = True
            if self._filter_text and option_id not in matches:
                show = False
            if show and row.option.risky and not self._show_risky:
                show = False
            row.setVisible(show)
            if show:
                visible += 1
        # Naglowki grup bez widocznych wierszy ukrywamy razem z nimi.
        self._update_group_headers()
        self.count_label.setText(
            i18n.t("{visible} z {total} opcji", visible=visible, total=len(self.rows))
        )

    def _update_group_headers(self) -> None:
        current_group: QLabel | None = None
        group_visible = False
        for index in range(self.container_layout.count()):
            item = self.container_layout.itemAt(index)
            if item is None:
                continue
            widget = item.widget()
            if isinstance(widget, QLabel) and widget.objectName() == "GroupTitle":
                if current_group is not None:
                    current_group.setVisible(group_visible)
                current_group = widget
                group_visible = False
            elif isinstance(widget, OptionRow):
                if widget.isVisible():
                    group_visible = True
        if current_group is not None:
            current_group.setVisible(group_visible)

    # ------------------------------------------------------------------ #
    # Stan
    # ------------------------------------------------------------------ #

    def _on_row_selected(self, option_id: str) -> None:
        self.select_option(option_id)
        self.option_selected.emit(option_id)

    def select_option(self, option_id: str) -> None:
        self._selected_id = option_id
        for row_id, row in self.rows.items():
            row.set_selected(row_id == option_id)

    def selected_id(self) -> str | None:
        return self._selected_id

    def set_states(self, states: dict[str, TriState]) -> None:
        for option_id, state in states.items():
            row = self.rows.get(option_id)
            if row is not None:
                row.set_state(state)

    def set_state(self, option_id: str, state: TriState) -> None:
        row = self.rows.get(option_id)
        if row is not None:
            row.set_state(state)

    def set_busy(self, busy: bool) -> None:
        for row in self.rows.values():
            row.set_busy(busy)
        self.search_box.setEnabled(not busy)
        self.risky_check.setEnabled(not busy)

    def option_ids(self) -> list[str]:
        return list(self.rows.keys())

    def visible_option_ids(self) -> list[str]:
        return [option_id for option_id, row in self.rows.items() if row.isVisible()]


class Inspector(QFrame):
    """Panel szczegolow wybranej opcji + przyciski akcji."""

    apply_requested = pyqtSignal(str, bool)
    revert_requested = pyqtSignal(str)
    panel_requested = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Inspector")
        self.setStyleSheet(
            f"QFrame#Inspector {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        self.setMinimumHeight(150)
        self._option: catalog.Option | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        self.title = QLabel(i18n.t("Wybierz opcję z listy"))
        self.title.setStyleSheet(
            f"font-size: {theme.SIZE_SECTION}px; font-weight: 600; color: {theme.DARK.text};"
        )
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(10)
        self.state_label = QLabel("—")
        self.state_label.setStyleSheet(f"font-size: {theme.SIZE_TINY}px; letter-spacing: 0.8px;")
        meta_row.addWidget(self.state_label)
        self.id_label = QLabel("")
        self.id_label.setStyleSheet(
            f"color: {theme.DARK.text_faint}; font-family: {theme.mono_stack()}; "
            f"font-size: {theme.SIZE_TINY}px;"
        )
        self.id_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.id_label.setMinimumWidth(0)
        meta_row.addWidget(self.id_label)
        self.group_label = widgets.faint_label("")
        self.group_label.setMinimumWidth(0)
        meta_row.addWidget(self.group_label)
        meta_row.addStretch(1)
        layout.addLayout(meta_row)

        self.description = QLabel(i18n.t(INSPECTOR_HINT))
        self.description.setObjectName("DetailText")
        self.description.setWordWrap(True)
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.description)

        self.risk_note = QLabel("")
        self.risk_note.setWordWrap(True)
        self.risk_note.setStyleSheet(
            f"color: {theme.DARK.warn}; font-size: {theme.SIZE_SMALL}px; padding: 6px 8px;"
        )
        self.risk_note.setVisible(False)
        layout.addWidget(self.risk_note)

        layout.addStretch(1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.enable_button = widgets.primary_button(i18n.t("Włącz"))
        self.disable_button = QPushButton(i18n.t("Wyłącz"))
        self.revert_button = QPushButton(i18n.t("Przywróć stan poprzedni"))
        self.revert_button.setToolTip(i18n.t("Odtwarza wartości zapisane przed ostatnią zmianą tej opcji"))
        self.enable_button.clicked.connect(lambda: self._emit(True))
        self.disable_button.clicked.connect(lambda: self._emit(False))
        self.revert_button.clicked.connect(self._emit_revert)
        actions.addWidget(self.enable_button)
        actions.addWidget(self.disable_button)
        actions.addWidget(self.revert_button)
        actions.addStretch(1)
        layout.addLayout(actions)

        self._refresh_buttons()

    # ------------------------------------------------------------------ #

    def set_option(self, option: catalog.Option | None, state: TriState = TriState.UNKNOWN) -> None:
        self._option = option
        if option is None:
            self.title.setText(i18n.t("Wybierz opcję z listy"))
            self.state_label.setText("—")
            self.id_label.setText("")
            self.group_label.setText("")
            self.description.setText(i18n.t(INSPECTOR_HINT))
            self.risk_note.setVisible(False)
            self._refresh_buttons()
            return

        self.title.setText(option.loc_title)
        self.id_label.setText(option.id)
        self.group_label.setText(option.loc_group)
        self.description.setText(option.loc_description)
        self.risk_note.setText(option.loc_risk_note if option.risky else "")
        self.risk_note.setVisible(bool(option.risky and option.loc_risk_note))
        self.set_state(state)

    def set_state(self, state: TriState) -> None:
        self._state = state
        text = theme.state_label(state.value)
        color = theme.state_color(state.value)
        self.state_label.setText(i18n.t("STAN: {state}", state=text))
        self.state_label.setStyleSheet(
            f"color: {color}; font-size: {theme.SIZE_TINY}px; font-weight: 600; letter-spacing: 0.8px;"
        )
        self._refresh_buttons()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._refresh_buttons()

    def set_has_backup(self, has_backup: bool) -> None:
        self._has_backup = has_backup
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        option = self._option
        busy = getattr(self, "_busy", False)
        state = getattr(self, "_state", TriState.UNKNOWN)
        has_backup = getattr(self, "_has_backup", False)

        has_actions = bool(option and option.on)
        self.enable_button.setEnabled(has_actions and not busy)
        self.disable_button.setEnabled(bool(option and option.has_off) and not busy)
        self.revert_button.setEnabled(has_backup and not busy)
        self.enable_button.setVisible(has_actions)
        self.disable_button.setVisible(bool(option and option.has_off))
        self.revert_button.setVisible(has_backup)

        if option is not None and not busy:
            if state is TriState.ON:
                self.enable_button.setEnabled(False)
                self.disable_button.setEnabled(bool(option.has_off))
            elif state is TriState.OFF:
                self.enable_button.setEnabled(has_actions)
                self.disable_button.setEnabled(False)

    def _emit(self, enabled: bool) -> None:
        if self._option is not None:
            self.apply_requested.emit(self._option.id, enabled)

    def _emit_revert(self) -> None:
        if self._option is not None:
            self.revert_requested.emit(self._option.id)


class ConsolePanel(QFrame):
    """Dziennik operacji - tekstowy, bez kolorowych emoji."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ConsolePanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(4)

        header = QHBoxLayout()
        self.title_label = widgets.group_title("Dziennik operacji")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.clear_button = widgets.quiet_button(i18n.t("Wyczyść"))
        self.clear_button.clicked.connect(self.clear)
        header.addWidget(self.clear_button)
        layout.addLayout(header)

        self.view = QPlainTextEdit()
        self.view.setObjectName("Console")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(4000)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.view.setMinimumWidth(0)
        layout.addWidget(self.view)

    def append(self, message: str, *, level: str = "info") -> None:
        """Dopisuje linie dziennika z znacznikiem czasu i typem zdarzenia."""

        import time as _time

        prefix = {
            "ok": "OK   ",
            "error": i18n.t("BŁĄD ") + " ",
            "warn": i18n.t("UWAGA"),
            "info": "··   ",
        }.get(level, "··   ")
        stamp = _time.strftime("%H:%M:%S")
        self.view.appendPlainText(f"{stamp}  {prefix}  {message}")
        scrollbar = self.view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def clear(self) -> None:
        self.view.clear()