r"""Weryfikacja ukladu interfejsu na roznych rozmiarach okna.

Sprawdza trzy rzeczy, ktore latwo przegapic przy zmianach w UI:

* czy zadna etykieta nie jest przycieta (``sizeHint`` > rzeczywista szerokosc),
* czy zaden przycisk nie jest wezszy niz jego tekst,
* czy zaden widget nie wystaje poza prawa krawedz okna.

Przechodzi przez wszystkie zakladki dla kazdego z testowanych rozmiarow.

Uwaga: platforma ``offscreen`` nie udostepnia czcionek
(``QFontDatabase.families()`` zwraca pusta liste), wiec ``sizeHint`` jest tam
niereprezentatywny - skrypt domyslnie uzywa prawdziwej platformy Windows.

Uzycie::

    py -3.14 tools\verify_layout.py
    py -3.14 tools\verify_layout.py --offscreen
"""

from __future__ import annotations

import argparse
import os
import sys

KORZEN = os.path.dirname(os.path.abspath(os.path.dirname(__file__)))
sys.path.insert(0, KORZEN)

ROZMIARY = ((1440, 900), (1280, 860), (1180, 840), (1024, 768), (960, 700), (900, 620))


def main() -> int:
    parser = argparse.ArgumentParser(description="Weryfikacja ukladu interfejsu")
    parser.add_argument("--offscreen", action="store_true", help="uzyj platformy offscreen (bez prawdziwych czcionek)")
    args = parser.parse_args()

    if args.offscreen:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    else:
        os.environ.pop("QT_QPA_PLATFORM", None)

    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QFontDatabase
    from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

    from sentinel.core import catalog
    from sentinel.ui import theme
    from sentinel.ui.main_window import MainWindow, build_icon

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setWindowIcon(build_icon())
    app.setStyleSheet(theme.stylesheet())

    rodziny = len(QFontDatabase.families())
    print(f"platforma: {os.environ.get('QT_QPA_PLATFORM', 'windows')} | rodzin czcionek: {rodziny}")
    if rodziny == 0:
        print("OSTRZEZENIE: brak czcionek - metryki tekstu beda niemiarodajne")

    okno = MainWindow()
    okno.show()

    problemy: list[str] = []

    def sprawdz(rozmiar: tuple[int, int]) -> None:
        okno.resize(*rozmiar)
        for wiersz in range(okno.nav.count()):
            okno.nav.setCurrentRow(wiersz)
            app.processEvents()

        przyciete = 0
        for etykieta in okno.findChildren(QLabel):
            if etykieta.isVisible() and etykieta.text() and not etykieta.wordWrap():
                if etykieta.sizeHint().width() > etykieta.width() + 2:
                    przyciete += 1
                    if przyciete <= 3:
                        problemy.append(f"{rozmiar}: przycieta etykieta {etykieta.text()[:40]!r}")

        waskie = 0
        for przycisk in okno.findChildren(QPushButton):
            if przycisk.isVisible() and przycisk.text():
                if przycisk.sizeHint().width() > przycisk.width() + 2:
                    waskie += 1
                    if waskie <= 3:
                        problemy.append(f"{rozmiar}: zbyt waski przycisk {prycisk.text()[:32]!r}")

        poza = 0
        for widget in okno.findChildren(QWidget):
            if widget.isVisible() and widget.x() + widget.width() > okno.width() + 4:
                poza += 1
                if poza <= 3:
                    problemy.append(f"{rozmiar}: {type(widget).__name__} wystaje poza okno")

        status = "OK" if not (przyciete or waskie or poza) else "PROBLEMY"
        print(f"  {rozmiar[0]}x{rozmiar[1]}: przyciete={przyciete} waskie={waskie} poza={poza}  [{status}]")

    def uruchom() -> None:
        print(f"\nZakladki: {okno.nav.count()} | opcje: {len(catalog.ALL_OPTIONS)}")
        print(f"Okno minimalne: {okno.minimumSizeHint().width()}x{okno.minimumSizeHint().height()}")
        print(f"Ikona: {'ok' if not okno.windowIcon().isNull() else 'BRAK'}\n")
        for rozmiar in ROZMIARY:
            sprawdz(rozmiar)
        app.quit()

    QTimer.singleShot(500, uruchom)
    app.exec()

    print()
    if problemy:
        print(f"ZNaleziono {len(problemy)} problemow:")
        for problem in problemy:
            print(f"  - {problem}")
        return 1
    print("Uklad poprawny dla wszystkich testowanych rozmiarow.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())