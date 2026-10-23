"""Testy okna potwierdzenia instalacji.

Okno ma byc kompaktowe: ostrzezenia w kolumnie po lewej, lista etapow
w przewijanym polu po prawej. Wczesniej cala lista trafiala do
``QMessageBox.setInformativeText`` i okno roslo ponad ekran.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from sentinel.core import installer, native_install
from sentinel.ui.installer_page import AntivirusNoticeDialog, InstallConfirmDialog


def _app() -> QApplication:
    instance = QApplication.instance()
    if instance is None:
        instance = QApplication([])
    return instance


def _full_plan() -> native_install.NativePlan:
    """Plan z wszystkimi przelacznikami - najdluzsza mozliwa lista etapow."""

    selection = {
        page.id: {toggle.name: True for toggle in page.toggles}
        for page in installer.PAGES
    }
    return native_install.build_plan(selection)


def _dialog() -> tuple[QApplication, InstallConfirmDialog]:
    app = _app()
    dialog = InstallConfirmDialog(_full_plan())
    dialog.show()
    app.processEvents()
    return app, dialog


def test_okno_potwierdzenia_jest_kompaktowe():
    app, dialog = _dialog()
    try:
        assert dialog.height() <= 600, "okno nie moze rosnac wraz z lista etapow"
        assert dialog.width() <= 1000
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_lista_etapow_przewija_sie_wewnatrz_okna():
    app, dialog = _dialog()
    try:
        plan = dialog.plan
        assert len(plan.stages) > 20, "test wymaga dlugiej listy etapow"
        assert (
            len(dialog.stages_view.toPlainText().splitlines()) == len(plan.stages)
        ), "kazdy etap ma wlasny wiersz"
        assert dialog.stages_view.verticalScrollBar().maximum() > 0, (
            "lista musi miec wlasny pasek przewijania"
        )
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_anuluj_jest_domyslne_instaluj_nie():
    app, dialog = _dialog()
    try:
        assert dialog.cancel_button.isDefault()
        assert not dialog.install_button.isDefault()
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


# --------------------------------------------------------------------------- #
# Okno o blokadach antywirusa
# --------------------------------------------------------------------------- #


def test_okno_antywirusa_ma_tytul_i_jest_modalne():
    app = _app()
    dialog = AntivirusNoticeDialog()
    try:
        assert "Antywirus" in dialog.windowTitle()
        assert dialog.isModal()
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_okno_antywirusa_ma_przyciski_i_anuluj_jest_domyslne():
    app = _app()
    dialog = AntivirusNoticeDialog()
    try:
        assert dialog.cancel_button.text() == "Anuluj"
        assert dialog.continue_button.text() == "Rozumiem, kontynuuj"
        assert dialog.cancel_button.isDefault()
        assert not dialog.continue_button.isDefault()
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_okno_antywirusa_wymienia_kroki_i_nie_wylacza_ochrony():
    from PyQt6.QtWidgets import QLabel

    app = _app()
    dialog = AntivirusNoticeDialog()
    try:
        tresc = "\n".join(label.text() for label in dialog.findChildren(QLabel))
        assert "nie jest wirus" in tresc
        assert "Ochronę przed modyfikacją" in tresc
        assert "MinSudo.exe" in tresc
        assert "włącz ochronę ponownie" in tresc
        assert "nie wyłącza antywirusa automatycznie" in tresc
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


def test_okno_potwierdzenia_nie_jest_oknem_antywirusa():
    """Ostrzeżenie o antywirusie jest osobnym oknem, nie częścią listy etapów."""

    app, dialog = _dialog()
    try:
        assert not hasattr(dialog, "continue_button")
        tresc = dialog.stages_view.toPlainText()
        assert "MinSudo.exe" not in tresc
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()


# --------------------------------------------------------------------------- #
# Podpowiedź po instalacji: pominięcia przy wyłączaniu Defendera
# --------------------------------------------------------------------------- #


def test_podpowiedz_o_antywirusie_po_instalacji():
    from sentinel.ui.installer_page import _antivirus_hint_needed

    # Wybrano disable-defender i cokolwiek zostało pominięte albo treść
    # błędu wskazuje na odmowę dostępu / Tamper Protection.
    assert _antivirus_hint_needed(True, 0, 3, False) is True
    assert _antivirus_hint_needed(True, 0, 1, False) is True
    assert _antivirus_hint_needed(True, 1, 0, True, blocked=True) is True
    # Bez opcji Defendera podpowiedź nie ma sensu.
    assert _antivirus_hint_needed(False, 0, 5, True) is False
    # Wszystko wykonane - nie strasz użytkownika.
    assert _antivirus_hint_needed(True, 0, 0, False) is False
    # Zwykły błąd polecenia (np. „Invalid start= field") nie jest blokadą.
    assert _antivirus_hint_needed(True, 1, 0, False) is False
    assert _antivirus_hint_needed(True, 0, 0, True) is False



def test_podpowiedz_o_antywirusie_jest_przetlumaczona():
    from sentinel.i18n.messages_en import MESSAGES_EN

    klucz = (
        "Część akcji została pominięta lub zablokowana — najczęściej "
        "robi to aktywny antywirus albo Ochrona przed modyfikacją "
        "(Tamper Protection). Wyłącz ją tymczasowo, dodaj wyjątek dla "
        "folderu aplikacji i uruchom instalację ponownie. Program nie "
        "jest wirusem."
    )
    tekst = MESSAGES_EN[klucz]
    assert "antivirus" in tekst.lower()
    assert "not a virus" in tekst.lower()


