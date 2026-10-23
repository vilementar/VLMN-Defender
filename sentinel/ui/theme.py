r"""Paleta, typografia i arkusz stylow aplikacji.

Kolorystyka jest celowo oszczedna: jedna barwa akcentu, cztery stany
semantyczne i skala szarosci. Nie ma gradientow, cieni ani przezroczystosci -
to narzedzie administracyjne, nie strona produktowa.

Zamiast emoji uzywamy typografii i koloru: kolumna stanu pokazuje napis
``WLACZONE`` / ``WYLACZONE`` / ``NIEZNANE``, a wskazniki diagnostyczne maja
etykiety tekstowe ``OK`` / ``INFO`` / ``UWAGA`` / ``PROBLEM``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    """Kolory interfejsu."""

    window: str = "#16181a"
    surface: str = "#1c1f22"
    surface_alt: str = "#222629"
    raised: str = "#282c30"
    sunken: str = "#101214"

    border: str = "#2e3337"
    border_strong: str = "#3d444a"

    text: str = "#dfe3e6"
    text_dim: str = "#9aa3ab"
    text_faint: str = "#6b747c"

    accent: str = "#4a9ead"
    accent_bright: str = "#63b8c7"
    accent_dim: str = "#2d5b64"

    ok: str = "#5f9e6e"
    warn: str = "#b8924a"
    bad: str = "#b45f57"
    info: str = "#6b87a8"

    toggle_on: str = "#4a9ead"
    toggle_off: str = "#33383d"
    toggle_knob: str = "#e6e9eb"


DARK = Palette()

FONT_UI = "Segoe UI"
FONT_MONO = "Cascadia Mono"
FONT_MONO_FALLBACK = "Consolas"

SIZE_TITLE = 15  # naglowki sekcji na Pulpicie
SIZE_SECTION = 12
SIZE_BODY = 12
SIZE_SMALL = 11
SIZE_TINY = 10


def font_stack() -> str:
    return f"'{FONT_UI}', 'Segoe UI Variable Text', sans-serif"


def mono_stack() -> str:
    return f"'{FONT_MONO}', '{FONT_MONO_FALLBACK}', monospace"


def stylesheet(palette: Palette = DARK) -> str:
    """Zwraca QSS dla calej aplikacji.

    Selektory oparte sa na ``objectName`` i wlasnosciach dynamicznych
    (``class``), zeby style nie kaskadowaly nieoczekiwanie na widgety potomne.
    W wersji 1.x globalne ``QWidget { font-family }`` i ``QLabel { color }``
    nadpisywaly style ustawiane lokalnie w kodzie, przez co czesc etykiet
    wygladala niezgodnie z zamiarem.
    """

    p = palette
    return f"""
* {{ outline: none; }}

QWidget {{
    background-color: transparent;
    color: {p.text};
    font-family: {font_stack()};
    font-size: {SIZE_BODY}px;
}}

QMainWindow, QDialog {{ background-color: {p.window}; }}

QFrame#RootFrame {{
    background-color: {p.window};
    border: 1px solid {p.border_strong};
}}

QLabel {{ background: transparent; border: none; color: {p.text}; }}

QLabel[class="dim"]    {{ color: {p.text_dim}; }}
QLabel[class="faint"]  {{ color: {p.text_faint}; }}
QLabel[class="accent"] {{ color: {p.accent_bright}; }}
QLabel[class="ok"]     {{ color: {p.ok}; }}
QLabel[class="warn"]   {{ color: {p.warn}; }}
QLabel[class="bad"]    {{ color: {p.bad}; }}
QLabel[class="mono"]   {{ font-family: {mono_stack()}; font-size: {SIZE_SMALL}px; color: {p.text_dim}; }}

QLabel#SectionTitle {{
    font-size: {SIZE_SECTION}px;
    font-weight: 600;
    color: {p.text_dim};
    letter-spacing: 1.1px;
}}

QLabel#GroupTitle {{
    font-size: {SIZE_TINY}px;
    font-weight: 600;
    color: {p.text_faint};
    letter-spacing: 1.2px;
}}

QLabel#DetailText {{
    color: {p.text_dim};
    font-size: {SIZE_SMALL}px;
    padding: 10px 12px;
    background-color: {p.sunken};
    border: 1px solid {p.border};
    border-left: 2px solid {p.accent_dim};
}}

QLabel#HintText {{ color: {p.text_faint}; font-size: {SIZE_SMALL}px; }}

QFrame[class="separator"] {{
    background-color: {p.border};
    min-height: 1px;
    max-height: 1px;
    border: none;
}}

QPushButton {{
    background-color: {p.raised};
    color: {p.text};
    border: 1px solid {p.border_strong};
    padding: 6px 14px;
    font-size: {SIZE_SMALL}px;
}}

QPushButton:hover {{ background-color: {p.surface_alt}; border-color: {p.accent_dim}; }}
QPushButton:pressed {{ background-color: {p.sunken}; }}

QPushButton:disabled {{
    color: {p.text_faint};
    background-color: {p.surface};
    border-color: {p.border};
}}

QPushButton[class="primary"] {{
    background-color: {p.accent_dim};
    border-color: {p.accent};
    color: #eaf4f6;
    font-weight: 600;
}}

QPushButton[class="primary"]:hover {{ background-color: {p.accent}; color: #ffffff; }}

QPushButton[class="primary"]:disabled {{
    background-color: {p.surface};
    border-color: {p.border};
    color: {p.text_faint};
}}

QPushButton[class="danger"]:hover {{ border-color: {p.bad}; color: {p.bad}; }}

QPushButton[class="quiet"] {{
    background: transparent;
    border: 1px solid transparent;
    color: {p.text_dim};
}}

QPushButton[class="quiet"]:hover {{
    color: {p.text};
    border-color: {p.border_strong};
    background-color: {p.surface_alt};
}}

QFrame#NavRail {{ background-color: {p.surface}; border-right: 1px solid {p.border}; }}

QListWidget#NavList {{
    background: transparent;
    border: none;
    font-size: {SIZE_SMALL}px;
    outline: none;
}}

QListWidget#NavList::item {{
    color: {p.text_dim};
    padding: 9px 14px;
    border: none;
    border-left: 2px solid transparent;
}}

QListWidget#NavList::item:hover {{ color: {p.text}; background-color: {p.surface_alt}; }}

QListWidget#NavList::item:selected {{
    color: {p.text};
    background-color: {p.raised};
    border-left: 2px solid {p.accent};
}}

QStackedWidget#Pages {{ background-color: {p.window}; border: none; }}

QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background-color: {p.sunken};
    border: 1px solid {p.border_strong};
    color: {p.text};
    padding: 5px 8px;
    font-size: {SIZE_SMALL}px;
    selection-background-color: {p.accent_dim};
    selection-color: {p.text};
}}

QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {p.accent}; }}

QLineEdit:disabled, QComboBox:disabled {{ color: {p.text_faint}; background-color: {p.surface}; }}

QComboBox::drop-down {{ border: none; width: 22px; }}

QComboBox QAbstractItemView {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border_strong};
    color: {p.text};
    selection-background-color: {p.accent_dim};
    outline: none;
}}

QPlainTextEdit#Console, QTextEdit#Console {{
    background-color: {p.sunken};
    border: 1px solid {p.border};
    font-family: {mono_stack()};
    font-size: {SIZE_SMALL}px;
    color: {p.text_dim};
    padding: 8px;
}}

QTableView, QTreeView, QTableWidget {{
    background-color: {p.sunken};
    alternate-background-color: {p.surface};
    border: 1px solid {p.border};
    gridline-color: {p.border};
    font-size: {SIZE_SMALL}px;
    selection-background-color: {p.accent_dim};
    selection-color: {p.text};
}}

QHeaderView::section {{
    background-color: {p.surface_alt};
    color: {p.text_faint};
    border: none;
    border-right: 1px solid {p.border};
    border-bottom: 1px solid {p.border_strong};
    padding: 6px 8px;
    font-size: {SIZE_TINY}px;
    font-weight: 600;
    letter-spacing: 0.8px;
}}

QTableView::item, QTableWidget::item {{ padding: 4px 6px; border: none; }}

QTableView::item:selected, QTableWidget::item:selected {{
    background-color: {p.accent_dim};
    color: {p.text};
}}

QScrollArea {{ background: transparent; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; border: none; }}

QScrollBar::handle:vertical {{
    background: {p.border_strong};
    min-height: 32px;
    border: 2px solid transparent;
}}

QScrollBar::handle:vertical:hover {{ background: {p.accent_dim}; }}

QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; border: none; }}

QScrollBar::handle:horizontal {{
    background: {p.border_strong};
    min-width: 32px;
    border: 2px solid transparent;
}}

QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QCheckBox {{
    color: {p.text_dim};
    spacing: 8px;
    font-size: {SIZE_SMALL}px;
    background: transparent;
    border: none;
}}

QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {p.border_strong};
    background-color: {p.sunken};
}}

QCheckBox::indicator:hover {{ border-color: {p.accent}; }}

QCheckBox::indicator:checked {{ background-color: {p.accent}; border-color: {p.accent}; }}
QCheckBox:disabled {{ color: {p.text_faint}; }}

QToolTip {{
    background-color: {p.surface_alt};
    color: {p.text};
    border: 1px solid {p.border_strong};
    padding: 6px 8px;
    font-size: {SIZE_SMALL}px;
}}

QMenu {{ background-color: {p.surface_alt}; border: 1px solid {p.border_strong}; padding: 4px; }}

QMenu::item {{ padding: 6px 22px 6px 12px; color: {p.text_dim}; font-size: {SIZE_SMALL}px; }}
QMenu::item:selected {{ background-color: {p.accent_dim}; color: {p.text}; }}
QMenu::separator {{ height: 1px; background: {p.border}; margin: 4px 6px; }}

QGroupBox {{
    border: 1px solid {p.border};
    background-color: {p.surface};
    margin-top: 14px;
    padding-top: 6px;
    font-size: {SIZE_TINY}px;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
    color: {p.text_faint};
    letter-spacing: 1.0px;
    background-color: {p.surface};
}}
"""


def severity_color(severity: str, palette: Palette = DARK) -> str:
    """Kolor dla poziomu powagi ustalenia diagnostycznego."""

    return {
        "ok": palette.ok,
        "info": palette.info,
        "warn": palette.warn,
        "bad": palette.bad,
    }.get(severity, palette.text_dim)


def severity_label(severity: str) -> str:
    """Etykieta tekstowa - zastepuje emoji z wersji 1.x."""

    from .. import i18n

    return i18n.t({"ok": "OK", "info": "INFO", "warn": "UWAGA", "bad": "PROBLEM"}.get(severity, "?"))


def state_label(state_value: str) -> str:
    """Etykieta stanu opcji pokazywana w kolumnie tabeli."""

    from .. import i18n

    return i18n.t(
        {"on": "WŁĄCZONE", "off": "WYŁĄCZONE", "unknown": "NIEZNANE"}.get(state_value, "?")
    )


def state_color(state_value: str, palette: Palette = DARK) -> str:
    return {
        "on": palette.ok,
        "off": palette.text_faint,
        "unknown": palette.warn,
    }.get(state_value, palette.text_dim)