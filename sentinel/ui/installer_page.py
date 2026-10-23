r"""Zakładka priorytetowa: konfigurator i wbudowany instalator.

Układ dwukolumnowy:

* po lewej — decyzje (Defender, UAC, Edge, drukowanie, porządki, aplikacje),
* po prawej — **INSTALACJA**: ocena optymalizacji, lista etapów, ostrzeżenia
  i przycisk uruchamiający zmiany bezpośrednio w systemie.

Playbook nie jest już generowany ani eksportowany. Jest dołączony do
aplikacji jako dane (``assets/playbook``), a instalator czyta go, filtruje
akcje po wyborze użytkownika i wykonuje je bezpośrednio — bez kreatora AME.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import i18n
from ..core import install_state, installer, native_install, settings, system
from . import theme, widgets, workers

if TYPE_CHECKING:
    from .main_window import MainWindow


class _InverseCheck:
    """Adapter stanu dla wariantu ``option_off`` decyzji radiowej."""

    def __init__(self, box: QCheckBox) -> None:
        self._box = box

    def isChecked(self) -> bool:  # noqa: N802 - zgodność z API Qt
        return not self._box.isChecked()

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        self._box.setChecked(not checked)


class ToggleCard(QFrame):
    """Karta jednej decyzji zbudowana z jednolitych kwadracików."""

    def __init__(self, page: installer.InstallerPage, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.page = page
        self.setObjectName("ToggleCard")
        self.setStyleSheet(
            f"QFrame#ToggleCard {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        title = QLabel(page.loc_title)
        title.setStyleSheet(
            f"font-size: {theme.SIZE_SECTION}px; font-weight: 600; color: {theme.DARK.text};"
        )
        layout.addWidget(title)

        description = widgets.dim_label(page.loc_description)
        description.setObjectName("HintText")
        layout.addWidget(description)

        self.checks: dict[str, QCheckBox] = {}
        for toggle in page.toggles:
            box = QCheckBox(toggle.loc_title)
            box.setToolTip(self._tooltip(toggle))
            box.setCursor(Qt.CursorShape.PointingHandCursor)
            box.setChecked(bool(toggle.default))
            box.stateChanged.connect(lambda _state, name=toggle.name: self._on_toggled(name))
            layout.addWidget(box)
            self.checks[toggle.name] = box
            if toggle.risky:
                layout.addWidget(self._risk_note(toggle))

    def _risk_note(self, toggle: installer.InstallerToggle) -> QLabel:
        note = QLabel(toggle.loc_risk_note)
        note.setWordWrap(True)
        note.setStyleSheet(
            f"color: {theme.DARK.warn}; font-size: {theme.SIZE_TINY}px; "
            "padding: 2px 0 4px 22px;"
        )
        return note

    def _tooltip(self, toggle: installer.InstallerToggle) -> str:
        parts = [toggle.loc_description or toggle.loc_title]
        if toggle.risky and toggle.loc_risk_note:
            parts.append(i18n.t("Uwaga: ") + toggle.loc_risk_note)
        if toggle.requires_restart:
            parts.append(i18n.t("Wymaga ponownego uruchomienia komputera."))
        return "\n\n".join(part for part in parts if part)

    def _on_toggled(self, name: str) -> None:
        parent = self.parent()
        while parent is not None and not isinstance(parent, InstallerPage):
            parent = parent.parent()
        if parent is not None:
            parent.selection_changed()

    def states(self) -> dict[str, bool]:
        """Stany przełączników tej strony: ``{nazwa: czy_zaznaczony}``."""

        return {name: bool(box.isChecked()) for name, box in self.checks.items()}

    @property
    def buttons(self) -> dict[str, object]:
        """Widok decyzji w nazwach opcji (``option_on``/``option_off``)."""

        result: dict[str, object] = {}
        for toggle in self.page.toggles:
            box = self.checks[toggle.name]
            if toggle.option_on:
                result[toggle.option_on] = box
            if self.page.kind == "radio" and toggle.option_off:
                result[toggle.option_off] = _InverseCheck(box)
        return result

    def set_busy(self, busy: bool) -> None:
        for box in self.checks.values():
            box.setEnabled(not busy)


class InstallConfirmDialog(QDialog):
    """Potwierdzenie instalacji: ostrzezenia obok przewijanej listy etapow.

    Wczesniej cala lista etapow trafiala do ``QMessageBox.setInformativeText``.
    Przy kilkudziesieciu etapach okno roslo ponad wysokosc ekranu i trzeba bylo
    przewijac samo okno. Tutaj lista ma wlasne pole o ograniczonej wysokosci
    z paskiem przewijania, a ostrzezenia i liczniki zajmuja osobna kolumne.
    """

    def __init__(
        self, plan: native_install.NativePlan, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.plan = plan
        self.setWindowTitle(i18n.t("Uwaga — Project Sentinel modyfikuje system Windows"))
        self.setModal(True)
        self.setSizeGripEnabled(False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 16)
        outer.setSpacing(14)

        columns = QHBoxLayout()
        columns.setSpacing(18)
        columns.addWidget(self._warnings_column(), 0)
        columns.addWidget(self._stages_column(), 1)
        outer.addLayout(columns, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)

        self.cancel_button = widgets.quiet_button(i18n.t("Anuluj"))
        self.cancel_button.setDefault(True)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)

        self.install_button = widgets.primary_button(i18n.t("Instaluj"))
        self.install_button.setAutoDefault(False)
        self.install_button.setDefault(False)
        self.install_button.clicked.connect(self.accept)
        buttons.addWidget(self.install_button)

        outer.addLayout(buttons)

        self._fit_to_screen()

    # ------------------------------------------------------------------ #
    # Kolumna lewa: ostrzezenia i liczby
    # ------------------------------------------------------------------ #

    def _warnings_column(self) -> QWidget:
        column = QWidget()
        column.setFixedWidth(330)

        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        badge = QLabel(theme.severity_label("warn"))
        badge.setStyleSheet(
            f"color: {theme.DARK.warn}; font-size: {theme.SIZE_TINY}px; "
            "font-weight: 700; letter-spacing: 2px;"
        )
        layout.addWidget(badge)

        headline = QLabel(
            i18n.t(
                "Ta operacja mocno zmienia działanie Windows. "
                "Nie jest to zwykłe ustawienie aplikacji."
            )
        )
        headline.setWordWrap(True)
        headline.setStyleSheet(
            f"color: {theme.DARK.text}; font-size: {theme.SIZE_SECTION + 1}px; "
            "font-weight: 600;"
        )
        layout.addWidget(headline)

        summary = QLabel(
            i18n.t(
                "{stages} etapów · {actions} akcji · {risky} ryzykownych · "
                "{restarts} wymaga restartu",
                stages=len(self.plan.stages),
                actions=self.plan.actions,
                risky=len(self.plan.risky),
                restarts=len(self.plan.restarts),
            )
        )
        summary.setWordWrap(True)
        summary.setProperty("class", "dim")
        layout.addWidget(summary)

        if self.plan.risky:
            layout.addWidget(
                self._notice(
                    i18n.t(
                        "W tym {count} zmian ryzykownych. Część z nich trudno cofnąć "
                        "bez ponownej instalacji systemu.",
                        count=len(self.plan.risky),
                    ),
                    theme.DARK.warn,
                )
            )
        # The Defender option intentionally changes protected Windows
        # services/registry keys.  Antivirus and Tamper Protection commonly
        # block these writes; explain this before the user starts instead of
        # making the run look like a mysterious virus or broken installer.
        if "disable-defender" in self.plan.option_names:
            layout.addWidget(
                self._notice(
                    i18n.t(
                        "Wybrano wyłączenie Microsoft Defender. To nie jest komunikat "
                        "o wirusie: aktywny antywirus lub Ochrona przed modyfikacją "
                        "(Tamper Protection) może blokować część akcji. Aby instalacja "
                        "mogła się zakończyć, wyłącz ochronę w czasie instalacji "
                        "(Bezpieczeństwo Windows → Ochrona przed wirusami i "
                        "zagrożeniami → Zarządzaj ustawieniami), a po instalacji "
                        "włącz ją ponownie."
                    ),
                    theme.DARK.warn,
                )
            )
        if self.plan.restarts:
            layout.addWidget(
                self._notice(
                    i18n.t(
                        "Po instalacji wymagane będzie ponowne uruchomienie komputera "
                        "({count} zmian).",
                        count=len(self.plan.restarts),
                    ),
                    theme.DARK.warn,
                )
            )
        layout.addStretch(1)
        layout.addWidget(
            self._notice(
                i18n.t("Przed instalacją zalecany jest punkt przywracania systemu."),
                theme.DARK.text_faint,
            )
        )
        return column

    @staticmethod
    def _notice(text: str, colour: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet(
            f"color: {theme.DARK.text_dim}; font-size: {theme.SIZE_SMALL}px; "
            f"background-color: {theme.DARK.sunken}; padding: 8px 10px; "
            f"border: 1px solid {theme.DARK.border}; border-left: 2px solid {colour};"
        )
        return label

    # ------------------------------------------------------------------ #
    # Kolumna prawa: przewijana lista etapow
    # ------------------------------------------------------------------ #

    def _stages_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        heading = QLabel(i18n.t("Etapy instalacji:"))
        heading.setStyleSheet(
            f"color: {theme.DARK.text_faint}; font-size: {theme.SIZE_TINY}px; "
            "font-weight: 600; letter-spacing: 1.2px;"
        )
        layout.addWidget(heading)

        self.stages_view = QPlainTextEdit()
        self.stages_view.setObjectName("InstallSummary")
        self.stages_view.setReadOnly(True)
        self.stages_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.stages_view.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.stages_view.setMinimumHeight(220)
        self.stages_view.setPlainText(
            "\n".join(
                f"  · {stage.title}  ({stage.actions})" for stage in self.plan.stages
            )
        )
        layout.addWidget(self.stages_view, 1)
        return column

    # ------------------------------------------------------------------ #

    def _fit_to_screen(self) -> None:
        """Dopasowuje wysokosc do ekranu - lista przewija sie wewnatrz okna."""

        height = 460
        screen = self.screen()
        if screen is not None:
            available = screen.availableGeometry()
            height = max(320, min(height, available.height() - 120))
        self.resize(880, height)


# Komunikaty, które rzeczywiście oznaczają blokadę przez ochronę systemu.
_BLOCKED_MARKERS = (
    "odmowa dostępu",
    "brak uprawnie",
    "access is denied",
    "error_access_denied",
    "0x80070005",
    "80070005",
    "tamper",
    "ochrona przed modyfikacją",
    "blokowane przez",
)


def _looks_blocked(detail: str) -> bool:
    """Czy treść błędu wskazuje na blokadę uprawnień/antywirusa."""

    text = (detail or "").lower()
    return any(marker in text for marker in _BLOCKED_MARKERS)


def _antivirus_hint_needed(
    av_sensitive: bool,
    failed: int,
    skipped: int,
    aborted_by_failure: bool,
    blocked: bool = False,
) -> bool:
    """Czy po instalacji pokazać podpowiedź o blokadach antywirusa.

    Sam błąd polecenia (np. ``Invalid start= field``) nie jest dowodem na
    blokadę — wcześniej każdy ``failed`` pokazywał ostrzeżenie o antywirusie,
    co myliło użytkownika. Podpowiedź pojawia się, gdy coś zostało pominięte
    (typowo odmowa dostępu) albo treść błędu wskazuje na blokadę.
    """

    if not av_sensitive:
        return False
    return bool(skipped > 0 or blocked)


class AntivirusNoticeDialog(QDialog):
    """Osobne okno wyjaśniające blokady antywirusa przed instalacją.

    Jest celowo oddzielone od :class:`InstallConfirmDialog`: ostrzeżenie musi
    być widoczne **przed** wysłaniem akcji do systemu, a lista etapów ma
    pozostać czytelna.  Dialog nie wyłącza żadnej ochrony — tylko informuje,
    że część akcji może zostać zablokowana i jak temu zaradzić.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(i18n.t("Antywirus może blokować instalację"))
        self.setModal(True)
        self.setSizeGripEnabled(False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 18)
        outer.setSpacing(14)

        badge = QLabel(theme.severity_label("warn"))
        badge.setStyleSheet(
            f"color: {theme.DARK.warn}; font-size: {theme.SIZE_TINY}px; "
            "font-weight: 700; letter-spacing: 2px;"
        )
        outer.addWidget(badge)

        headline = QLabel(i18n.t("To nie jest wirus — to lokalne narzędzie konfiguracyjne."))
        headline.setWordWrap(True)
        headline.setStyleSheet(
            f"color: {theme.DARK.text}; font-size: {theme.SIZE_SECTION + 2}px; "
            "font-weight: 600;"
        )
        outer.addWidget(headline)

        body = QLabel(
            i18n.t(
                "Project Sentinel zmienia ustawienia Windows: zatrzymuje usługi, "
                "zapisuje wartości w rejestrze i usuwa wybrane elementy systemu. "
                "Dlatego Microsoft Defender lub inny antywirus może uznać te "
                "operacje za podejrzane i je zablokować. W logu pojawią się wtedy "
                "komunikaty „kod wyjścia 1” albo „brak uprawnień do zapisu”."
            )
        )
        body.setWordWrap(True)
        body.setStyleSheet(
            f"color: {theme.DARK.text_dim}; font-size: {theme.SIZE_SMALL}px;"
        )
        outer.addWidget(body)

        steps = QLabel(
            i18n.t(
                "Aby instalacja mogła się zakończyć:\n"
                "1. Tymczasowo wyłącz ochronę w czasie rzeczywistym.\n"
                "2. Wyłącz Ochronę przed modyfikacją (Tamper Protection).\n"
                "3. Dodaj wyjątek dla folderu aplikacji oraz pliku MinSudo.exe.\n"
                "4. Po zakończeniu instalacji włącz ochronę ponownie."
            )
        )
        steps.setWordWrap(True)
        steps.setStyleSheet(
            f"color: {theme.DARK.text_dim}; font-size: {theme.SIZE_SMALL}px; "
            f"background-color: {theme.DARK.sunken}; padding: 12px 14px; "
            f"border: 1px solid {theme.DARK.border}; "
            f"border-left: 2px solid {theme.DARK.warn};"
        )
        outer.addWidget(steps)

        footer = QLabel(
            i18n.t(
                "Program nie wyłącza antywirusa automatycznie i nie wysyła żadnych "
                "danych do internetu. Wszystkie zmiany wykonuje lokalnie na tym "
                "komputerze."
            )
        )
        footer.setWordWrap(True)
        footer.setStyleSheet(
            f"color: {theme.DARK.text_faint}; font-size: {theme.SIZE_SMALL}px;"
        )
        outer.addWidget(footer)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)

        self.cancel_button = widgets.quiet_button(i18n.t("Anuluj"))
        self.cancel_button.setDefault(True)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)

        self.continue_button = widgets.primary_button(i18n.t("Rozumiem, kontynuuj"))
        self.continue_button.setAutoDefault(False)
        self.continue_button.setDefault(False)
        self.continue_button.clicked.connect(self.accept)
        buttons.addWidget(self.continue_button)

        outer.addLayout(buttons)

        self.setMinimumWidth(620)
        self.setMaximumWidth(760)
        height = 420
        screen = self.screen()
        if screen is not None:
            available = screen.availableGeometry()
            height = max(320, min(height, available.height() - 120))
        self.resize(700, height)


class InstallerPage(QWidget):
    """Zakładka konfiguratora z wbudowaną instalacją."""

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self.window = window
        self.settings = window.settings
        self.cards: list[ToggleCard] = []
        self._installing = False
        # Czy wybrano opcję, którą antywirus/Tamper Protection może blokować.
        self._av_sensitive = False
        # Czy w trakcie bieżącej instalacji trafiliśmy na odmowę dostępu.
        self._av_blocked = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)
        outer.addWidget(self._build_left_column(), 3)
        outer.addWidget(self._build_right_column(), 2)

        self._load_saved_selection()
        self._refresh_summary()
        self._refresh_install_state()

    # ------------------------------------------------------------------ #
    # Kolumna lewa: decyzje
    # ------------------------------------------------------------------ #

    def _build_left_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        hero = QFrame()
        hero.setObjectName("SentinelHero")
        hero.setStyleSheet(
            f"QFrame#SentinelHero {{ background-color: {theme.DARK.surface_alt}; "
            f"border: 1px solid {theme.DARK.accent_dim}; "
            f"border-left: 4px solid {theme.DARK.accent_bright}; }}"
        )
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(16, 12, 16, 12)
        hero_layout.setSpacing(4)
        hero_title = QLabel(i18n.t("PROJECT SENTINEL"))
        hero_title.setStyleSheet(
            f"font-size: {theme.SIZE_TITLE + 2}px; font-weight: 800; "
            f"letter-spacing: 2px; color: {theme.DARK.accent_bright};"
        )
        hero_layout.addWidget(hero_title)
        hero_sub = widgets.dim_label(
            i18n.t(
                "Konfigurator systemu: wybierz zmiany, sprawdź ocenę i zainstaluj "
                "je bezpośrednio z aplikacji."
            )
        )
        hero_sub.setWordWrap(True)
        hero_layout.addWidget(hero_sub)
        layout.addWidget(hero)

        header = QVBoxLayout()
        header.setSpacing(2)
        title = QLabel(i18n.t("Konfigurator instalatora").upper())
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        subtitle = widgets.faint_label(
            i18n.t(
                "Wybierz zmiany, które mają zostać zastosowane. Po prawej widzisz "
                "ocenę optymalizacji i dokładną listę etapów — instalacja wykonuje "
                "je bezpośrednio, bez plików playbooka."
            )
        )
        subtitle.setObjectName("HintText")
        subtitle.setWordWrap(True)
        header.addWidget(subtitle)
        layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        box = QVBoxLayout(container)
        box.setContentsMargins(0, 0, 8, 0)
        box.setSpacing(10)

        for page in installer.PAGES:
            card = ToggleCard(page)
            self.cards.append(card)
            box.addWidget(card)
        box.addStretch(1)

        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
        return column

    # ------------------------------------------------------------------ #
    # Kolumna prawa: instalacja
    # ------------------------------------------------------------------ #

    def _build_right_column(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        box = QFrame()
        box.setObjectName("InstallBox")
        box.setStyleSheet(
            f"QFrame#InstallBox {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.accent_dim}; }}"
        )
        inner = QVBoxLayout(box)
        inner.setContentsMargins(18, 16, 18, 16)
        inner.setSpacing(10)

        title = QLabel(i18n.t("INSTALACJA"))
        title.setObjectName("InstallTitle")
        title.setStyleSheet(
            f"font-size: {theme.SIZE_TITLE + 1}px; font-weight: 700; "
            f"letter-spacing: 3px; color: {theme.DARK.accent_bright};"
        )
        inner.addWidget(title)

        score_row = QHBoxLayout()
        score_row.setSpacing(12)
        score_caption = QLabel(i18n.t("Ocena optymalizacji"))
        score_caption.setStyleSheet(f"color: {theme.DARK.text_dim};")
        score_row.addWidget(score_caption)
        score_row.addStretch(1)
        self.score_label = QLabel("0/100")
        self.score_label.setStyleSheet(
            f"font-size: 26px; font-weight: 700; color: {theme.DARK.accent_bright};"
        )
        score_row.addWidget(self.score_label)
        inner.addLayout(score_row)

        self.score_bar = QProgressBar()
        self.score_bar.setRange(0, 100)
        self.score_bar.setTextVisible(False)
        self.score_bar.setFixedHeight(6)
        self.score_bar.setStyleSheet(
            f"QProgressBar {{ background-color: {theme.DARK.sunken}; border: none; }}"
            f"QProgressBar::chunk {{ background-color: {theme.DARK.accent}; }}"
        )
        inner.addWidget(self.score_bar)

        self.count_label = widgets.faint_label("")
        self.count_label.setWordWrap(True)
        inner.addWidget(self.count_label)

        self.summary_view = QPlainTextEdit()
        self.summary_view.setObjectName("InstallSummary")
        self.summary_view.setReadOnly(True)
        self.summary_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.summary_view.setMinimumHeight(220)
        inner.addWidget(self.summary_view, 1)

        self.warning_label = QLabel("")
        self.warning_label.setWordWrap(True)
        self.warning_label.setVisible(False)
        self.warning_label.setStyleSheet(
            f"color: {theme.DARK.warn}; font-size: {theme.SIZE_SMALL}px; "
            f"background-color: {theme.DARK.sunken}; padding: 8px; "
            f"border-left: 2px solid {theme.DARK.warn};"
        )
        inner.addWidget(self.warning_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(True)
        self.progress.setVisible(False)
        inner.addWidget(self.progress)

        self.status_label = widgets.faint_label("")
        self.status_label.setWordWrap(True)
        inner.addWidget(self.status_label)

        # --- STAN MODYFIKACJI --------------------------------------------- #
        # Panel pokazuje, czy wybrane zmiany są już wgrane w systemie i daje
        # jedno kliknięcie do przywrócenia stanu sprzed instalacji.
        self.state_frame = QFrame()
        self.state_frame.setObjectName("InstallStateBox")
        self.state_frame.setStyleSheet(
            f"QFrame#InstallStateBox {{ background-color: {theme.DARK.sunken}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )
        state_layout = QVBoxLayout(self.state_frame)
        state_layout.setContentsMargins(12, 10, 12, 10)
        state_layout.setSpacing(6)

        state_title = QLabel(i18n.t("STAN MODYFIKACJI"))
        state_title.setStyleSheet(
            f"font-size: {theme.SIZE_TINY}px; font-weight: 700; "
            f"letter-spacing: 2px; color: {theme.DARK.text_faint}; "
            f"border: none; background: transparent;"
        )
        state_layout.addWidget(state_title)

        self.state_label = QLabel("")
        self.state_label.setWordWrap(True)
        self.state_label.setStyleSheet(
            f"color: {theme.DARK.text_dim}; font-size: {theme.SIZE_SMALL}px; "
            f"border: none; background: transparent;"
        )
        state_layout.addWidget(self.state_label)

        self.restore_button = widgets.danger_button(
            i18n.t("Przywróć stan sprzed modyfikacji")
        )
        self.restore_button.setToolTip(
            i18n.t(
                "Przywraca wartości rejestru, klucze, tryby usług i zadania "
                "harmonogramu zapisane przed instalacją."
            )
        )
        self.restore_button.setEnabled(False)
        self.restore_button.clicked.connect(self.restore_system)
        state_layout.addWidget(self.restore_button)

        inner.addWidget(self.state_frame)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.install_button = widgets.primary_button(i18n.t("Zainstaluj teraz"))
        self.install_button.setToolTip(
            i18n.t("Wykonuje wybrane zmiany bezpośrednio w systemie — bez zewnętrznego kreatora")
        )
        self.install_button.clicked.connect(self.install)
        buttons.addWidget(self.install_button)

        self.save_button = QPushButton(i18n.t("Zapisz wybór"))
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.clicked.connect(self._save_selection)
        buttons.addWidget(self.save_button)
        buttons.addStretch(1)
        inner.addLayout(buttons)

        layout.addWidget(box, 1)
        return column

    # ------------------------------------------------------------------ #
    # Wybór
    # ------------------------------------------------------------------ #

    def current_selection(self) -> dict[str, dict[str, bool]]:
        """Zwraca stany wszystkich przełączników: ``{id strony: {nazwa: bool}}``."""

        return {card.page.id: card.states() for card in self.cards}

    def selection_changed(self) -> None:
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        selection = self.current_selection()
        try:
            plan = native_install.build_plan(selection)
        except Exception as exc:  # pragma: no cover - obrona przed uszkodzonym stanem
            self.summary_view.setPlainText(str(exc))
            return

        self.score_label.setText(f"{plan.score}/100")
        self.score_bar.setValue(plan.score)
        tone = (
            theme.DARK.ok
            if plan.score >= 80
            else (theme.DARK.warn if plan.score >= 50 else theme.DARK.text_dim)
        )
        self.score_label.setStyleSheet(
            f"font-size: 26px; font-weight: 700; color: {tone};"
        )
        self.count_label.setText(
            i18n.t(
                "{stages} etapów · {actions} akcji · {risky} ryzykownych · {restarts} wymaga restartu",
                stages=len(plan.stages),
                actions=plan.actions,
                risky=len(plan.risky),
                restarts=len(plan.restarts),
            )
        )

        lines: list[str] = []
        if plan.stages:
            lines.append(i18n.t("Etapy instalacji:"))
            for stage in plan.stages:
                lines.append(f"  · {stage.title}  ({stage.actions})")
            if plan.option_names:
                lines.extend(["", i18n.t("Wybrane opcje:")])
                for name in plan.option_names:
                    lines.append(f"    {name}")
        else:
            lines.append(
                i18n.t("Nie wybrano żadnych zmian. Zaznacz opcje po lewej stronie.")
            )
        self.summary_view.setPlainText("\n".join(lines))

        if plan.problems:
            self.warning_label.setText(
                i18n.t("Wybór jest niekompletny: ") + "; ".join(str(p) for p in plan.problems)
            )
            self.warning_label.setVisible(True)
        elif plan.risky:
            self.warning_label.setText(
                i18n.t(
                    "Wybrano {count} zmian oznaczonych jako ryzykowne. "
                    "Przeczytaj ich opisy — część jest trudna do cofnięcia.",
                    count=len(plan.risky),
                )
            )
            self.warning_label.setVisible(True)
        else:
            self.warning_label.setVisible(False)

        self.install_button.setEnabled(
            bool(plan.stages) and not plan.problems and not self._installing
        )

    def _save_selection(self) -> None:
        selection = self.current_selection()
        problems = installer.validate_selection(selection)
        if problems:
            self.window.log(
                i18n.t("Nie zapisano wyboru: ") + "; ".join(problems), level="error"
            )
            return
        self.settings.installer_selection = {
            page_id: dict(states) for page_id, states in selection.items()
        }
        if settings.save(self.settings):
            self.window.log(i18n.t("Zapisano wybór konfiguratora."), level="ok")
        else:
            self.window.log(i18n.t("Nie udało się zapisać wyboru."), level="error")

    def _load_saved_selection(self) -> None:
        saved = getattr(self.settings, "installer_selection", None)
        if not isinstance(saved, dict):
            return
        for card in self.cards:
            states = saved.get(card.page.id)
            if not isinstance(states, dict):
                continue
            for name, box in card.checks.items():
                if name in states:
                    box.blockSignals(True)
                    box.setChecked(bool(states[name]))
                    box.blockSignals(False)

    # ------------------------------------------------------------------ #
    # Instalacja
    # ------------------------------------------------------------------ #

    def _confirm(self, plan: native_install.NativePlan) -> bool:
        """Kompaktowe okno ostrzegawcze z przewijaną listą etapów."""

        dialog = InstallConfirmDialog(plan, self)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _antivirus_notice(self) -> bool:
        """Pokazuje okno o blokadach antywirusa; ``True`` = kontynuuj."""

        dialog = AntivirusNoticeDialog(self)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def install(self) -> None:
        if self._installing:
            return
        if not system.is_admin():
            self.window.log(
                i18n.t("Instalacja wymaga uprawnień administratora."), level="error"
            )
            self.window._warn_admin()
            return

        selection = self.current_selection()
        problems = installer.validate_selection(selection)
        if problems:
            self.window.log(
                i18n.t("Instalacja wstrzymana: ") + "; ".join(problems), level="error"
            )
            return

        plan = native_install.build_plan(selection)
        if not plan.stages:
            self.window.log(
                i18n.t("Nie wybrano żadnych zmian do zainstalowania."), level="warn"
            )
            return
        if plan.problems:
            self.window.log(
                i18n.t("Instalacja wstrzymana: ") + "; ".join(plan.problems),
                level="error",
            )
            return
        # Antywirus/Tamper Protection potrafi zablokować akcje Defendera.
        # Ostrzegamy o tym raz, zanim cokolwiek zostanie wykonane.
        if "disable-defender" in plan.option_names and not self._antivirus_notice():
            self.window.log(i18n.t("Instalacja anulowana."), level="warn")
            return
        if not self._confirm(plan):
            self.window.log(i18n.t("Instalacja anulowana."), level="warn")
            return

        self._save_selection()
        self._av_sensitive = "disable-defender" in plan.option_names
        self._av_blocked = False
        self._installing = True
        self.set_busy(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.status_label.setText(i18n.t("Instalacja w toku…"))
        self._refresh_install_state()
        self.window.log(
            i18n.t(
                "Instalacja: {stages} etapów, {actions} akcji.",
                stages=len(plan.stages),
                actions=plan.actions,
            )
        )

        worker = workers.NativeInstallWorker(selection)
        worker.progress.connect(self._on_progress)
        worker.stage.connect(self._on_stage)
        worker.step_failed.connect(self._on_step_failed)
        worker.finished_run.connect(self._on_done)
        worker.failed.connect(lambda message: self.window.log(message, level="error"))
        worker.done.connect(lambda: self.set_busy(False))
        self.window._threads.append(workers.start(worker))

    def _on_progress(self, current: int, total: int, title: str) -> None:
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(current)
        self.status_label.setText(
            i18n.t(
                "Krok {current}/{total}: {title}",
                current=current,
                total=total,
                title=title,
            )
        )

    def _on_stage(self, text: str) -> None:
        if text:
            self.status_label.setText(text)

    def _on_step_failed(self, title: str, detail: str) -> None:
        if _looks_blocked(detail):
            self._av_blocked = True
        self.window.log(
            i18n.t("{title}: {detail}", title=title, detail=detail), level="error"
        )

    def _on_done(
        self,
        succeeded: int,
        failed: int,
        skipped: int,
        cancelled_by_user: bool,
        restart: bool,
        aborted_by_failure: bool = False,
    ) -> None:
        self._installing = False
        self.progress.setVisible(False)

        if cancelled_by_user:
            text = i18n.t("Instalacja przerwana przez użytkownika.")
        elif aborted_by_failure:
            text = i18n.t("Instalacja przerwana z powodu błędu — szczegóły w logu.")
        else:
            text = i18n.t(
                "Instalacja zakończona: {ok} wykonanych, {failed} z błędem, {skipped} pominiętych.",
                ok=succeeded,
                failed=failed,
                skipped=skipped,
            )
        self.status_label.setText(text)
        self.window.log(text, level="warn" if failed or aborted_by_failure else "ok")
        if _antivirus_hint_needed(
            self._av_sensitive, failed, skipped, aborted_by_failure, self._av_blocked
        ):
            # Po instalacji użytkownik musi wiedzieć, że pominięcia są
            # najprawdopodobniej skutkiem aktywnej ochrony, a nie awarii
            # programu ani infekcji.
            self.window.log(
                i18n.t(
                    "Część akcji została pominięta lub zablokowana — najczęściej "
                    "robi to aktywny antywirus albo Ochrona przed modyfikacją "
                    "(Tamper Protection). Wyłącz ją tymczasowo, dodaj wyjątek dla "
                    "folderu aplikacji i uruchom instalację ponownie. Program nie "
                    "jest wirusem."
                ),
                level="warn",
            )
        if restart:
            self.window.log(
                i18n.t("Część zmian wymaga ponownego uruchomienia komputera."),
                level="warn",
            )
        self.window.refresh_states()
        self._refresh_summary()
        self._refresh_install_state()

    # ------------------------------------------------------------------ #
    # Stan modyfikacji i przywracanie
    # ------------------------------------------------------------------ #

    def _refresh_install_state(self) -> None:
        """Odczytuje manifest i odświeża panel „STAN MODYFIKACJI”."""

        record = install_state.load()
        status, text = install_state.describe(record)

        colour = theme.DARK.text_dim
        if status is install_state.Status.APPLIED:
            colour = theme.DARK.ok
        elif status is install_state.Status.PARTIAL:
            colour = theme.DARK.warn

        self.state_label.setStyleSheet(
            f"color: {colour}; font-size: {theme.SIZE_SMALL}px; "
            f"border: none; background: transparent;"
        )

        if record is not None and record.irreversible:
            text = (
                text
                + "\n"
                + i18n.t(
                    "Uwaga: {count} zmian nie da się cofnąć (usunięte pliki, "
                    "pakiety lub usługi).",
                    count=record.irreversible,
                )
            )
        self.state_label.setText(text)

        can_restore = install_state.can_restore(record) and not self._installing
        self.restore_button.setEnabled(can_restore)
        self.restore_button.setVisible(record is not None)

    def restore_system(self) -> None:
        """Przywraca stan sprzed instalacji w tle (rejestr, usługi, zadania)."""

        if self._installing:
            return
        if not system.is_admin():
            self.window.log(
                i18n.t("Przywracanie wymaga uprawnień administratora."), level="error"
            )
            self.window._warn_admin()
            return

        record = install_state.load()
        if record is None:
            self.window.log(i18n.t("brak manifestu instalacji"), level="warn")
            self._refresh_install_state()
            return

        entries = (
            len(record.registry)
            + len(record.keys)
            + len(record.trees)
            + len(record.services)
            + len(record.tasks)
        )
        box = QMessageBox(self.window)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(i18n.t("Przywróć stan sprzed modyfikacji"))
        box.setText(
            i18n.t(
                "Przywrócić system do stanu sprzed instalacji z {when}?",
                when=record.when(),
            )
        )
        details = [
            i18n.t(
                "Przywróconych zostanie {count} wpisów: wartości i klucze rejestru, "
                "tryby usług oraz zadania harmonogramu.",
                count=entries,
            )
        ]
        if record.irreversible:
            details.append(
                i18n.t(
                    "Nieodwracalne: {count} zmian (usunięte pliki, pakiety lub usługi) "
                    "nie zostanie odtworzonych.",
                    count=record.irreversible,
                )
            )
        details.append(
            i18n.t("Zalecany jest punkt przywracania systemu jako dodatkowe zabezpieczenie.")
        )
        box.setInformativeText("\n".join(details))
        confirm = box.addButton(i18n.t("Przywróć"), QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(i18n.t("Anuluj"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() is not confirm:
            return

        self._installing = True
        self.set_busy(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 5)
        self.progress.setValue(0)
        self.status_label.setText(i18n.t("Przywracanie…"))
        self.state_label.setText(i18n.t("Przywracanie…"))
        self.window.log(i18n.t("Przywracanie stanu sprzed instalacji…"))

        worker = workers.RestoreWorker()
        worker.progress.connect(self._on_restore_progress)
        worker.finished_restore.connect(self._on_restored)
        worker.failed.connect(lambda message: self.window.log(message, level="error"))
        worker.done.connect(lambda: self.set_busy(False))
        self.window._threads.append(workers.start(worker))

    def _on_restore_progress(self, step: int, text: str) -> None:
        self.progress.setRange(0, 5)
        self.progress.setValue(max(0, min(5, step)))
        self.status_label.setText(text)
        self.state_label.setText(text)

    def _on_restored(self, ok: bool, message: str) -> None:
        self.progress.setVisible(False)
        self._installing = False
        self.window.log(message, level="ok" if ok else "error")
        self.status_label.setText(message)
        self._refresh_install_state()
        self.window.refresh_states()

    # ------------------------------------------------------------------ #
    # Stan
    # ------------------------------------------------------------------ #

    def set_busy(self, busy: bool) -> None:
        self._installing = busy
        for card in self.cards:
            card.set_busy(busy)
        plan = native_install.build_plan(self.current_selection())
        self.install_button.setEnabled(
            not busy and bool(plan.stages) and not plan.problems
        )
        self.save_button.setEnabled(not busy)
        self.restore_button.setEnabled(
            not busy and install_state.can_restore()
        )


# --------------------------------------------------------------------------- #
# Wykrywanie katalogów playbooka — narzędzie diagnostyczne. Instalator
# korzysta z wbudowanego ``assets/playbook``, więc te funkcje nie są już
# potrzebne w interfejsie, ale zostają dla testów i narzędzi.
# --------------------------------------------------------------------------- #

MAX_SEARCH_DEPTH = 4


def is_playbook_source(path: str) -> bool:
    """Czy katalog ma strukturę playbooka (plik akcji + katalog skryptów)."""

    if not os.path.isdir(path):
        return False
    if not os.path.isfile(os.path.join(path, "Configuration", "custom.yml")):
        return False
    return os.path.isdir(os.path.join(path, "Executables"))


def find_playbook_sources(root: str, *, depth: int = MAX_SEARCH_DEPTH) -> list[str]:
    """Znajduje katalogi o strukturze playbooka pod wskazanym katalogiem."""

    pominiete = {
        ".git",
        ".pytest_cache",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        ".venv",
        "venv",
        "recovered",
    }
    znalezione: list[str] = []
    if not os.path.isdir(root):
        return znalezione

    kolejka: list[tuple[str, int]] = [(os.path.abspath(root), 0)]
    while kolejka:
        biezacy, poziom = kolejka.pop()
        if is_playbook_source(biezacy):
            znalezione.append(biezacy)
            continue
        if poziom >= depth:
            continue
        try:
            wpisy = sorted(os.scandir(biezacy), key=lambda e: e.name)
        except OSError:
            continue
        for wpis in wpisy:
            if not wpis.is_dir() or wpis.name in pominiete:
                continue
            kolejka.append((wpis.path, poziom + 1))
    return znalezione
