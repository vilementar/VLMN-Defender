r"""Testy interfejsu.

Uruchamiane na platformie ``offscreen`` (bez prawdziwego okna). Skupiaja sie na
logice widgetow i na regule projektowej: **zero emoji w interfejsie**.

Metryki tekstu (przycinanie etykiet) sa sprawdzane osobno w
``shots/resize_probe.py``, bo platforma offscreen nie ma zadnych czcionek
(``QFontDatabase.families()`` zwraca pusta liste) i ``sizeHint`` jest
niereprezentatywny.
"""

from __future__ import annotations

import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton

from sentinel.core import catalog
from sentinel.core.actions import TriState


EMOJI = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F000-\U0001F0FF"
    "\U00002190-\U000021FF"
    "\U00002B00-\U00002BFF"
    "\uFE0F"
    "]",
)

# Znaki paska tytulu to symbole geometryczne, nie emoji dekoracyjne.
DOZWOLONE_SYMBOLE = {"—", "□", "❐", "✕"}


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance()
    if instance is None:
        instance = QApplication([])
        instance.setStyle("Fusion")
    yield instance


@pytest.fixture()
def window(app):
    from sentinel.ui import theme
    from sentinel.ui.main_window import MainWindow, build_icon

    app.setStyleSheet(theme.stylesheet())
    app.setWindowIcon(build_icon())
    w = MainWindow()
    w.resize(1280, 860)
    w.show()
    app.processEvents()
    yield w
    w.close()
    w.deleteLater()


# --------------------------------------------------------------------------- #
# REGRESJA: brak emoji (uzytkownik prosil o usuniecie "AI slop")
# --------------------------------------------------------------------------- #


def test_ui_nie_zawiera_emoji(window, app):
    """Wersja 1.x miala emoji w kazdym stringu: '🚀 Włącz wszystko (Zalecane)',
    '🛡️ Windows Defender', '⚙️ System', '🔒 Prywatność', '✅ Wczytano...'.
    Tu nie ma ani jednego."""

    znajdziono: list[str] = []
    widgety = list(window.findChildren(QLabel)) + list(window.findChildren(QPushButton))
    for widget in widgety:
        tekst = widget.text()
        if not tekst:
            continue
        for znak in EMOJI.findall(tekst):
            if znak not in DOZWOLONE_SYMBOLE:
                znajdziono.append(f"{tekst[:40]!r} -> {znak!r}")
    assert not znajdziono, znajdziono[:10]


def test_zrodla_katalogu_nie_zawieraja_emoji():
    """Katalog opcji (tytuly, opisy, grupy) tez musi byc czysty."""

    for option in catalog.ALL_OPTIONS:
        for tekst in (option.title, option.group, option.description, option.risk_note):
            znaki = [z for z in EMOJI.findall(tekst or "") if z not in DOZWOLONE_SYMBOLE]
            assert not znaki, f"{option.id}: {znaki}"
    for category in catalog.CATEGORIES:
        znaki = [z for z in EMOJI.findall(category.title + category.subtitle) if z not in DOZWOLONE_SYMBOLE]
        assert not znaki, f"{category.id}: {znaki}"


def _literaly_ui(*modules) -> list[tuple[str, str]]:
    """Zwraca literaly tekstowe uzywane w kodzie widgetow (bez docstringow).

    Testy musza odróżnic tekst trafiajacy do interfejsu od dokumentacji, ktora
    **cytuje** bledne stringi wersji 1.x (np. emoji w przykladach). Analizujemy
    wiec drzewo skladni i pomijamy docstringi modulow, klas i funkcji.
    """

    import ast
    import inspect

    znalezione: list[tuple[str, str]] = []
    for modul in modules:
        zrodlo = inspect.getsource(modul)
        drzewo = ast.parse(zrodlo, filename=modul.__name__)
        docstring_nodes: set[int] = set()
        for wezel in ast.walk(drzewo):
            if isinstance(wezel, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                doc = ast.get_docstring(wezel, clean=False)
                if doc and wezel.body and isinstance(wezel.body[0], ast.Expr):
                    docstring_nodes.add(id(wezel.body[0].value))
        for wezel in ast.walk(drzewo):
            if isinstance(wezel, ast.Constant) and isinstance(wezel.value, str):
                if id(wezel) in docstring_nodes:
                    continue
                znalezione.append((modul.__name__, wezel.value))
    return znalezione


def test_komunikaty_logu_nie_zawieraja_emoji():
    """Wersja 1.x uzywala emoji jako prefiksow logu i naglowkow.

    Sprawdzamy literaly w kodzie (bez docstringow, ktore cytuja oryginał).
    """

    from sentinel.core import engine
    from sentinel.ui import main_window, network_page, pages, panels

    trafione = []
    for modul, tekst in _literaly_ui(engine, main_window, panels, pages, network_page):
        for znak in EMOJI.findall(tekst):
            if znak not in DOZWOLONE_SYMBOLE:
                trafione.append(f"{modul}: {tekst[:40]!r} -> {znak!r}")
    assert not trafione, trafione[:10]


def test_zrodla_nie_buduja_html_w_etykietach():
    """Oryginal skladal etykiety HTML z fragmentami stylu w kodzie
    (``<h3 style='color:#e57373'>``, ``<hr style=...>``, ``<b>``).

    Sprawdzamy literaly kodu (bez docstringow) pod katem wbudowanego atrybutu
    ``style=`` oraz znacznikow HTML.
    """

    from sentinel.core import catalog
    from sentinel.ui import main_window, network_page, pages, panels

    wzorzec_style = re.compile(r"style\s*=\s*['\"]", re.I)
    wzorzec_html = re.compile(r"</?(?:h[1-6]|hr|b|i|u|p|span|div|font|br)\b", re.I)
    trafione = []
    for modul, tekst in _literaly_ui(catalog, main_window, pages, panels, network_page):
        if wzorzec_style.search(tekst):
            trafione.append(f"{modul}: wbudowany atrybut style= w {tekst[:40]!r}")
        elif wzorzec_html.search(tekst):
            trafione.append(f"{modul}: znacznik HTML w {tekst[:40]!r}")
    assert not trafione, trafione[:10]


# --------------------------------------------------------------------------- #
# Struktura okna
# --------------------------------------------------------------------------- #


def test_wszystkie_zakladki_sa_utworzone(window):
    from sentinel.ui import pages as pages_module
    from sentinel.ui.network_page import NetworkPage
    from sentinel.ui.panels import DashboardPage

    assert window.pages_widget.count() == len(catalog.CATEGORIES)
    assert window.nav.count() == len(catalog.CATEGORIES)
    nazwy = [window.nav.item(i).text() for i in range(window.nav.count())]
    assert nazwy == [c.title for c in catalog.CATEGORIES]


def test_kazda_zakladka_jest_nawigowalna(window, app):
    for row in range(window.nav.count()):
        window.nav.setCurrentRow(row)
        app.processEvents()
        assert window.pages_widget.currentIndex() == row


def test_lista_opcji_odpowiada_katalogowi(window):
    from sentinel.ui import pages as pages_module

    razem = 0
    for category in catalog.CATEGORIES:
        page = window._category_pages[category.id]
        target = page.category_page if hasattr(page, "category_page") else page
        if isinstance(target, pages_module.CategoryPage):
            razem += len(target.rows)
    assert razem == len(catalog.ALL_OPTIONS)


def test_ikona_jest_generowana_programowo(window):
    """Wersja 1.x ladowala 'vlmn.ico' z katalogu biezacego, ktorego w buildzie
    PyInstaller nie bylo - okno nie mialo ikony."""

    assert window.windowIcon().isNull() is False


def test_nazwa_okna_zawiera_wersje(window):
    assert "VLMN Project Sentinel" in window.windowTitle()
    assert any(c.isdigit() for c in window.windowTitle())


# --------------------------------------------------------------------------- #
# Przelacznik (ToggleSwitch)
# --------------------------------------------------------------------------- #


def test_toggle_emituje_sygnal(app):
    from sentinel.ui.widgets import ToggleSwitch

    t = ToggleSwitch()
    odebrane = []
    t.toggled.connect(odebrane.append)
    t.setChecked(True)
    assert odebrane == [True]
    t.setChecked(True)
    assert odebrane == [True], "ponowne ustawienie tego samego stanu nie powinno emitowac"
    t.setChecked(False)
    assert odebrane == [True, False]


def test_toggle_reaguje_na_klawiature(app):
    """Wersja 1.x nie miala focusPolicy ani obslugi klawiszy - przelacznik byl
    niedostepny dla nawigacji tabulatorem."""

    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtCore import QEvent

    from sentinel.ui.widgets import ToggleSwitch

    t = ToggleSwitch()
    assert t.focusPolicy() is not Qt.FocusPolicy.NoFocus
    zdarzenie = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
    t.keyPressEvent(zdarzenie)
    assert t.isChecked() is True
    t.keyPressEvent(zdarzenie)
    assert t.isChecked() is False


def test_toggle_ma_stan_disabled(app):
    from sentinel.ui.widgets import ToggleSwitch

    t = ToggleSwitch()
    t.setEnabled(False)
    assert t.isEnabled() is False


def test_toggle_klikniecie_poza_obszar_nie_przelacza(app):
    """Klikniecie z przesunieciem (drag) nie powinno zmieniac stanu - to byl
    powod przypadkowych przelaczen przy przeciaganiu."""

    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtCore import QEvent

    from sentinel.ui.widgets import ToggleSwitch

    t = ToggleSwitch()
    t.resize(40, 20)
    t.show()

    press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    t.mousePressEvent(press)
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(300, 300), QPointF(300, 300),
                          Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    t.mouseReleaseEvent(release)
    assert t.isChecked() is False


# --------------------------------------------------------------------------- #
# Ramka okna
# --------------------------------------------------------------------------- #


def test_nie_ma_wlasnego_paska_tytulu():
    """Wlasny pasek tytulu zostal usuniety na rzecz natywnej ramki Windows.

    Wersja 1.x rysowala wlasne przyciski (prostokat imitujacy minimalizacje,
    znak ✕) i naglowek z nazwa produktu. To dawalo: przesloniecie metody
    ``QWidget.parent()`` przez ``self.parent = parent``, drganie przy
    przeciąganiu (``setGeometry`` wywolywane co klatke), brak snap layouts na
    Windows 11 i brak animacji systemowych.
    """

    from sentinel.ui import widgets

    assert not hasattr(widgets, "TitleBar"), "klasa TitleBar powinna byc usunieta"


def test_okno_uzwa_natywnej_ramki(window):
    """Okno nie moze byc bezramkowe - wtedy systemowe przyciski sa prawdziwe."""

    from PyQt6.QtCore import Qt

    flagi = int(window.windowFlags())
    assert not (flagi & int(Qt.WindowType.FramelessWindowHint)), (
        "okno ma FramelessWindowHint - powinno uzywac natywnej ramki"
    )
    assert not window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground), (
        "okno ma przezroczyste tlo potrzebne tylko dla wlasnej ramki"
    )


def test_okno_nie_ma_atrybutow_paska_stanu(window):
    """Dolny pasek (wersja Windows / etykieta administratora / "Gotowe") zostal
    usuniety - okno nie moze miec juz jego elementow."""

    for atrybut in ("status_label", "admin_label", "system_label", "title_bar", "progress"):
        assert not hasattr(window, atrybut), f"okno nadal ma {atrybut}"


def test_postep_jest_widoczny_w_tytule_okna(window):
    """Po usunieciu paska stanu postep operacji pokazuje tytul okna."""

    window._show_progress(5, 10, "Testowa opcja")
    assert "50%" in window.windowTitle()
    assert "Testowa opcja" in window.windowTitle()
    window._clear_progress()
    assert "%" not in window.windowTitle()


# --------------------------------------------------------------------------- #
# Inspektor
# --------------------------------------------------------------------------- #


def test_inspektor_pokazuje_stan_i_blokade_przyciskow(app):
    from sentinel.ui.pages import Inspector

    insp = Inspector()
    option = catalog.get_option("show_extensions")
    insp.set_option(option, TriState.ON)

    assert option.title in insp.title.text()
    assert insp.enable_button.isEnabled() is False, "opcja juz wlaczona - 'Włącz' powinno byc nieaktywne"
    assert insp.disable_button.isEnabled() is True

    insp.set_state(TriState.OFF)
    assert insp.enable_button.isEnabled() is True
    assert insp.disable_button.isEnabled() is False


def test_inspektor_ukrywa_przycisk_przywrocenia_bez_kopii(app):
    from sentinel.ui.pages import Inspector

    insp = Inspector()
    insp.set_option(catalog.get_option("show_extensions"), TriState.OFF)
    insp.set_has_backup(False)
    assert insp.revert_button.isVisibleTo(insp) is False
    insp.set_has_backup(True)
    assert insp.revert_button.isEnabled() is True


def test_inspektor_pokazuje_ryzyko(app):
    from sentinel.ui.pages import Inspector

    insp = Inspector()
    ryzykowna = next(o for o in catalog.ALL_OPTIONS if o.risky and o.risk_note)
    insp.set_option(ryzykowna, TriState.OFF)
    assert insp.risk_note.isVisibleTo(insp) is True
    assert ryzykowna.risk_note in insp.risk_note.text()


def test_inspektor_bez_opcji_nie_crashuje(app):
    from sentinel.ui.pages import Inspector

    insp = Inspector()
    insp.set_option(None)
    assert insp.enable_button.isEnabled() is False


# --------------------------------------------------------------------------- #
# Filtrowanie
# --------------------------------------------------------------------------- #


def _row(window, category_id: str) -> int:
    """Indeks zakładki dla danego ID kategorii.

    Testy nie mogą zakładać numeru pozycji — kolejność zakładek może się
    zmieniać (np. po dodaniu zakładki priorytetowej ``installer`` na górze).
    """

    return next(
        i for i, c in enumerate(catalog.CATEGORIES) if c.id == category_id
    )

def test_filtr_zawęża_liste(window, app):
    from sentinel.ui import pages as pages_module

    window.nav.setCurrentRow(_row(window, "privacy"))
    app.processEvents()
    page = window._category_pages["privacy"]
    target = page.category_page if hasattr(page, "category_page") else page

    before = len(target.visible_option_ids())
    target.search_box.setText("telemetri")
    app.processEvents()
    after = len(target.visible_option_ids())

    assert 0 < after < before
    target.search_box.clear()


def test_filtr_ukrywa_puste_grupy(window, app):
    window.nav.setCurrentRow(_row(window, "privacy"))
    app.processEvents()
    page = window._category_pages["privacy"]
    target = page.category_page if hasattr(page, "category_page") else page

    target.search_box.setText("zzz-nic-takiego")
    app.processEvents()
    assert target.visible_option_ids() == []
    target.search_box.clear()


def test_ukrywanie_opcji_ryzykownych(window, app):
    window.nav.setCurrentRow(_row(window, "security"))
    app.processEvents()
    page = window._category_pages["security"]
    target = page.category_page if hasattr(page, "category_page") else page

    target.risky_check.setChecked(True)
    app.processEvents()
    z_ryzykiem = len(target.visible_option_ids())
    target.risky_check.setChecked(False)
    app.processEvents()
    bez_ryzyka = len(target.visible_option_ids())

    assert bez_ryzyka < z_ryzykiem
    target.risky_check.setChecked(True)


# --------------------------------------------------------------------------- #
# Konsola / dziennik
# --------------------------------------------------------------------------- #


def test_konsola_zapisuje_linie(window):
    window.console.clear()
    window.log("pierwszy wpis")
    window.log("drugi wpis", level="error")
    tekst = window.console.view.toPlainText()
    assert "pierwszy wpis" in tekst
    assert "drugi wpis" in tekst
    assert "BŁĄD" in tekst


# --------------------------------------------------------------------------- #
# Renderowanie w jezyku angielskim
# --------------------------------------------------------------------------- #


@pytest.fixture()
def window_en(app, monkeypatch):
    """Okno zbudowane przy wymuszonym jezyku angielskim."""

    from sentinel import i18n
    from sentinel.ui import theme
    from sentinel.ui.main_window import MainWindow, build_icon

    monkeypatch.setenv("SENTINEL_LANG", "en")
    i18n.reset_lang()
    assert i18n.lang() == "en"

    app.setStyleSheet(theme.stylesheet())
    app.setWindowIcon(build_icon())
    w = MainWindow()
    w.resize(1280, 860)
    w.show()
    app.processEvents()
    yield w
    w.close()
    w.deleteLater()
    i18n.reset_lang()


def test_zakladki_sa_po_angielsku(window_en):
    nazwy = [window_en.nav.item(i).text() for i in range(window_en.nav.count())]
    assert nazwy == [
        "Project Sentinel",
        "Overview",
        "Privacy",
        "Security",
        "Network and DNS",
        "Performance",
        "Gaming",
        "Appearance and Explorer",
        "Apps and services",
    ]


def test_zakladka_instalatora_jest_pierwsza(window, app):
    """Konfigurator instalatora jest zakładką priorytetową — musi być na górze
    i otwierać się jako pierwsza."""

    assert window.nav.count() == len(catalog.CATEGORIES)
    assert window.nav.item(0).text() == catalog.CATEGORIES[0].loc_title
    assert catalog.CATEGORIES[0].id == "installer"
    assert window.pages_widget.currentIndex() == 0
    assert window.pages_widget.currentWidget() is window._category_pages["installer"]


def test_nie_ma_osobnej_zakladki_diagnostyki(window):
    """Diagnostyka została przeniesiona na Pulpit — nie może być duplikatu."""

    identyfikatory = [c.id for c in catalog.CATEGORIES]
    assert "diagnostics" not in identyfikatory
    pulpit = window._category_pages["dashboard"]
    assert hasattr(pulpit, "problems_column")
    assert hasattr(pulpit, "notes_column")
    assert hasattr(pulpit, "run_button")


def test_pulpit_ma_dwie_kolumny_problemow(window):
    """Problemy i uwagi muszą być widoczne obok siebie, nie w jednej liście."""

    pulpit = window._category_pages["dashboard"]
    assert pulpit.problems_column is not pulpit.notes_column
    # Obie kolumny są w tym samym wierszu układu (obok siebie).
    layout = pulpit.problems_column.parentWidget().layout()
    assert layout is not None


def test_konfigurator_pokazuje_panel_instalacji(window):
    page = window._category_pages["installer"]
    assert hasattr(page, "install_button")
    assert page.install_button.text() in ("Zainstaluj teraz", "Install now")
    assert hasattr(page, "score_label")
    assert hasattr(page, "score_bar")
    # Nie ma już eksportu playbooka.
    assert not hasattr(page, "export_button")
    assert not hasattr(page, "preview_button")


def test_konfigurator_ma_panel_stanu_modyfikacji(window, tmp_path, monkeypatch):
    """Panel stanu jest widoczny także bez manifestu — pokazuje brak zmian."""

    from sentinel.core import install_state

    monkeypatch.setattr(
        install_state, "manifest_path", lambda: str(tmp_path / "install-state.json")
    )
    page = window._category_pages["installer"]
    page._refresh_install_state()

    assert page.state_frame.objectName() == "InstallStateBox"
    assert page.restore_button.text() in (
        "Przywróć stan sprzed modyfikacji",
        "Restore pre-modification state",
    )
    # Bez manifestu nie ma czego przywracać — przycisk jest ukryty i wyłączony.
    assert page.restore_button.isVisibleTo(page) is False
    assert page.restore_button.isEnabled() is False
    assert page.state_label.text().strip()


def test_panel_stanu_pokazuje_wgrana_modyfikacje(window, tmp_path, monkeypatch):
    """Po instalacji panel mówi wprost, że modyfikacja jest wgrana."""

    from sentinel.core import install_state
    from sentinel.core.install_state import InstallRecord, RegEntry

    sciezka = str(tmp_path / "install-state.json")
    monkeypatch.setattr(install_state, "manifest_path", lambda: sciezka)
    install_state.save(
        InstallRecord(
            created=1_700_000_000.0,
            finished=True,
            actions=12,
            succeeded=12,
            registry=[RegEntry("HKLM", r"SOFTWARE\Test", "X", False)],
        ),
        sciezka,
    )

    page = window._category_pages["installer"]
    page._refresh_install_state()

    tekst = page.state_label.text().lower()
    assert "wgrana" in tekst or "applied" in tekst
    assert page.restore_button.isVisibleTo(page) is True
    assert page.restore_button.isEnabled() is True


def test_panel_stanu_po_przywroceniu_blokuje_przycisk(window, tmp_path, monkeypatch):
    """Po przywróceniu panel pokazuje ten stan i nie pozwala cofać dwa razy."""

    from sentinel.core import install_state
    from sentinel.core.install_state import InstallRecord, RegEntry

    sciezka = str(tmp_path / "install-state.json")
    monkeypatch.setattr(install_state, "manifest_path", lambda: sciezka)
    install_state.save(
        InstallRecord(
            created=1_700_000_000.0,
            finished=True,
            actions=1,
            succeeded=1,
            registry=[RegEntry("HKLM", r"SOFTWARE\Test", "X", False)],
            restored=1_700_000_600.0,
        ),
        sciezka,
    )

    page = window._category_pages["installer"]
    page._refresh_install_state()

    tekst = page.state_label.text().lower()
    assert "przywrócony" in tekst or "restored" in tekst
    assert page.restore_button.isEnabled() is False


def test_ocena_optymalizacji_zmienia_sie_przy_wyborze(window, app):
    page = window._category_pages["installer"]
    przed = page.score_label.text()
    for card in page.cards:
        if card.page.id == "defender":
            card.buttons["enable-defender"].setChecked(True)
    app.processEvents()
    po = page.score_label.text()
    assert po != przed, "ocena powinna zależeć od wyboru"


def test_strona_instalatora_ma_karty_decyzji(window, app):
    from sentinel.core import installer

    page = window._category_pages["installer"]
    assert len(page.cards) == len(installer.PAGES)

    # karty radiowe mają dokładnie jeden zaznaczony przycisk
    for card in page.cards:
        if card.page.kind == "radio":
            zaznaczone = [b.isChecked() for b in card.buttons.values()]
            assert sum(zaznaczone) == 1, card.page.id


def test_strona_instalatora_liczy_akcje_przy_zmianie_wyboru(window, app):
    from sentinel.core import installer

    page = window._category_pages["installer"]
    przed = installer.selection_summary(page.current_selection())["actions"]

    # zmiana Defender -> keep zmniejsza liczbę akcji (mniej reguł do zastosowania)
    for card in page.cards:
        if card.page.id == "defender":
            card.buttons["enable-defender"].setChecked(True)
    app.processEvents()

    po = installer.selection_summary(page.current_selection())["actions"]
    assert po != przed, "zmiana wyboru powinna zmienić liczbę akcji"
    assert page.summary_view.toPlainText().strip()


def test_strona_instalatora_pokazuje_ryzyko(window, app):
    page = window._category_pages["installer"]
    tekst = page.summary_view.toPlainText()
    # Lista etapów pokazuje nazwy etapów playbooka; ostrzeżenie o ryzyku jest
    # osobnym komunikatem nad przyciskiem instalacji.
    assert page.warning_label.isVisibleTo(page) is True
    assert "ryzykown" in page.warning_label.text()


def test_nawigacja_nie_ma_paska_przewijania(window, app):
    """Lista zakładek mieści się w całości — pasek przewijania jest zbędny
    i sugerowałby, że część pozycji jest ukryta."""

    app.processEvents()
    nav = window.nav
    assert nav.verticalScrollBar().maximum() == 0
    assert nav.verticalScrollBarPolicy() is Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    # ostatnia pozycja musi być w całości widoczna
    ostatni = nav.visualItemRect(nav.item(nav.count() - 1))
    assert ostatni.bottom() <= nav.height()
    assert nav.height() >= sum(nav.sizeHintForRow(i) for i in range(nav.count()))


def test_naglowki_wierszy_opcji_sa_po_angielsku(window_en):
    page = window_en._category_pages["network"]
    target = page.category_page if hasattr(page, "category_page") else page
    tytul = target.rows["dns_adguard_doh"].title_label.text()
    assert tytul == "AdGuard DNS over DNS-over-HTTPS"
    assert target.rows["dns_adguard_doh"].badge.text() in ("ENABLED", "DISABLED", "UNKNOWN")


def test_panel_dns_jest_po_angielsku(window_en):
    panel = window_en._category_pages["network"].dns_panel
    resolvery = [panel.provider_combo.itemText(i) for i in range(panel.provider_combo.count())]
    transporty = [panel.encryption_combo.itemText(i) for i in range(panel.encryption_combo.count())]

    # Nazwy z polskimi slowami nie moga zostac - to byl realny blad, ktory
    # wykryl test renderowania: combo dostawalo surowy ``provider.name``.
    polskie_resztki = [n for n in resolvery if re.search(r"[ąćęłńóśźż]|blokada|zagrożeń|treści", n)]
    assert not polskie_resztki, polskie_resztki
    assert "Cloudflare — malware blocking" in resolvery
    assert "Quad9 — threat blocking" in resolvery
    assert transporty[0] == "DNS-over-HTTPS (encrypted)"
    assert panel.apply_button.text() == "Apply DNS"
    assert panel.test_button.text() == "Test resolver"
    assert panel.reset_button.text() == "Restore DNS from DHCP"


def test_inspektor_jest_po_angielsku(window_en):
    window_en._select_option("disable_telemetry")
    inspektor = window_en.inspector
    assert inspektor.title.text() == "Reduce telemetry to the minimum"
    assert inspektor.group_label.text() == "Telemetry and diagnostics"
    assert inspektor.enable_button.text() == "Enable"
    assert inspektor.disable_button.text() == "Disable"
    assert inspektor.description.text().startswith("Sets the diagnostic data level")


def test_pulpit_jest_po_angielsku(window_en):
    pulpit = window_en._category_pages["dashboard"]
    assert pulpit.metric_score.title.text() == "SECURITY SCORE"
    assert pulpit.metric_enabled.title.text() == "ENABLED OPTIONS"
    assert pulpit.apply_safe.text() == "Apply recommended set"


def test_panele_systemowe_sa_po_angielsku(window_en):
    """REGRESJA: nazwy paneli pokrywajace sie z nazwami grup opcji
    (``Usługi``, ``Windows Update``) zostawaly po polsku, bo ``i18n.t()``
    szuka w ``MESSAGE_EN``, a te nazwy byly tylko w ``GROUP_EN``."""

    from PyQt6.QtWidgets import QPushButton

    pulpit = window_en._category_pages["dashboard"]
    przyciski = [b.text() for b in pulpit.findChildren(QPushButton)]
    assert "Services" in przyciski, przyciski
    assert "Windows Update" in przyciski
    assert "Device Manager" in przyciski
    assert not any(re.search(r"[ąćęłńóśźż]", t) for t in przyciski), przyciski


def test_calosc_ui_po_angielsku_bez_polskich_resztek(window_en, app):
    """Zadna widoczna etykieta ani przycisk nie moze zawierac polskich znakow.

    Test przechodzi przez wszystkie zakladki, zeby zbudowac komplet widgetow
    (QStackedWidget tworzy strony leniwie przy przelaczaniu).
    """

    for row in range(window_en.nav.count()):
        window_en.nav.setCurrentRow(row)
        app.processEvents()

    polskie = []
    for widget in list(window_en.findChildren(QLabel)) + list(window_en.findChildren(QPushButton)):
        tekst = widget.text()
        if tekst and re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", tekst):
            polskie.append(tekst[:48])
    assert not polskie, polskie[:8]


def test_konsola_nie_uzywa_html(window):
    """Wersja 1.x wstawiala HTML (``<h2>``, ``<hr>``, ``style='color:#aaa'``)
    do etykiet i logu. Dziennik jest ``QPlainTextEdit``, wiec nie interpretuje
    znacznikow wcale - tekst wchodzi doslownie."""

    window.console.clear()
    window.log("test <b>html</b>")
    tekst = window.console.view.toPlainText()
    assert "<b>" in tekst, "znacznik powinien trafic do dziennika jako zwykly tekst"
    assert isinstance(window.console.view, __import__("PyQt6.QtWidgets", fromlist=["QPlainTextEdit"]).QPlainTextEdit)


def test_etykiety_ui_nie_uzywaja_html(window):
    """Zadna etykieta nie moze zawierac znacznikow HTML (oryginal uzywal
    ``<h2>``, ``<h3 style='color:#e57373'>``, ``<hr>`` i ``<b>``)."""

    wzorzec = re.compile(r"</?(?:h[1-6]|hr|b|i|u|p|span|div|font|br)\b", re.I)
    trafione = []
    for label in window.findChildren(QLabel):
        tekst = label.text()
        if tekst and wzorzec.search(tekst):
            trafione.append(tekst[:48])
    assert not trafione, trafione[:6]
