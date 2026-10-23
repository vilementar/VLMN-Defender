"""Konfiguracja wspolna testow."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def jezyk_polski():
    """Wymusza jezyk polski na czas kazdego testu.

    Testy porównuja konkretne komunikaty (np. "przekroczono limit czasu"),
    a warstwa i18n wykrywa jezyk z systemu. Bez tego fixture uruchomienie
    testow na maszynie z angielskim Windows konczyloby sie falszywymi
    bledami. Osobny plik ``test_i18n.py`` sprawdza zachowanie w trybie EN.
    """

    from sentinel import i18n

    poprzedni = i18n.lang()
    i18n.set_lang(i18n.PL)
    try:
        yield
    finally:
        i18n.set_lang(poprzedni)


@pytest.fixture(scope="session")
def catalog_module():
    from sentinel.core import catalog

    return catalog


@pytest.fixture(scope="session")
def dns_module():
    from sentinel.core import dns

    return dns


@pytest.fixture()
def temp_config(tmp_path, monkeypatch):
    """Przekierowuje katalog ustawien do tymczasowego (testy nie ruszaja profilu)."""

    from sentinel.core import settings

    monkeypatch.setattr(settings, "config_dir", lambda: str(tmp_path))
    monkeypatch.setattr(settings, "settings_path", lambda: str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "log_path", lambda: str(tmp_path / "history.jsonl"))
    return tmp_path