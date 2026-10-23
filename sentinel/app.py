r"""Punkt wejscia aplikacji.

Kolejnosc startu jest istotna i **odwrotna** niz w wersji 1.x:

1. pojedyncza instancja (mutex),
2. sprawdzenie uprawnien i ewentualne podwyzszenie (restart procesu),
3. dopiero potem ``QApplication`` i okno.

W wersji 1.x ``run_as_admin()`` bylo wywolywane po ``QApplication(sys.argv)``
i ``app.setStyle('Fusion')``; proces zdazyl zainicjowac Qt, po czym wywolywal
``sys.exit(0)``. Na czesci systemow zostawialo to wiszacy proces lub migajace
okno, a argumenty linii polecen nie byly przekazywane do podwyzszonej kopii.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys


def parse_args(argv: list[str]) -> argparse.Namespace:
    from . import i18n

    parser = argparse.ArgumentParser(
        prog="VLMN.Project.Sentinel",
        description=i18n.t("Narzędzie do prywatności, bezpieczeństwa i optymalizacji Windows 10/11."),
    )
    parser.add_argument(
        "--no-elevate",
        action="store_true",
        help=i18n.t("nie próbuj uruchamiać ponownie z uprawnieniami administratora"),
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help=i18n.t("zbierz raport diagnostyczny do pliku i zakończ (tryb bez interfejsu)"),
    )
    parser.add_argument(
        "--report-path",
        default="",
        help=i18n.t("ścieżka zapisu raportu (domyślnie katalog ustawień aplikacji)"),
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help=i18n.t("zbuduj okno, policz elementy interfejsu i zakończ (weryfikacja builda)"),
    )
    parser.add_argument(
        "--smoke-out",
        default="",
        help=i18n.t("ścieżka pliku z wynikiem --smoke-test"),
    )
    return parser.parse_args(argv)


def _acquire_single_instance():
    """Zwraca uchwyt mutexa, gdy to pierwsza instancja, albo ``None``."""

    from . import MUTEX_NAME

    try:
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    except Exception:
        return None
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        try:
            ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            pass
        return None
    return handle


def _write(message: str, stream_name: str = "stdout") -> None:
    """Bezpieczne wypisywanie komunikatu.

    W buildzie PyInstaller z ``console=False`` strumienie ``sys.stdout`` /
    ``sys.stderr`` sa ``None`` (albo atrapami), wiec zwykly ``print`` podnioslby
    ``AttributeError``. Tryb ``--report`` jest wlasnie po to, zeby dzialal bez
    interfejsu graficznego.
    """

    stream = getattr(sys, stream_name, None)
    if stream is None:
        return
    try:
        stream.write(message + "\n")
        stream.flush()
    except (OSError, ValueError):
        pass


def _headless_report(path: str) -> int:
    """Tryb bez interfejsu: zbiera raport i zapisuje do pliku."""

    from .core import report as report_mod, settings

    from . import i18n

    destination = path or os.path.join(settings.config_dir(), "sentinel-report.txt")
    data = report_mod.collect()
    text = report_mod.format_report(data)
    try:
        os.makedirs(os.path.dirname(destination) or ".", exist_ok=True)
        with open(destination, "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError as exc:
        _write(i18n.t("nie udało się zapisać raportu: {exc}", exc=exc), "stderr")
        _write(text)
        return 1
    _write(i18n.t("Raport zapisany: {path}", path=destination))
    return 0


def _smoke_test(out_path: str) -> int:
    """Buduje okno i weryfikuje, czy interfejs jest kompletny.

    Służy do sprawdzenia spakowanego builda PyInstaller: ładowanie Qt6Core
    (wiązanego z systemowym ICU), rysowanie ikony przez QPainter oraz budowa
    wszystkich zakładek i wierszy opcji. Wypisuje/​zapisuje liczby kontrolne
    i wychodzi, więc nadaje się do uruchomienia w sesji nieinteraktywnej.
    """

    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QLabel, QPushButton

    from . import APP_VERSION, i18n
    from .core import catalog, installer, native_install, playbook_build
    from .ui import theme
    from .ui.main_window import MainWindow, build_icon

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setWindowIcon(build_icon())
    app.setStyleSheet(theme.stylesheet())

    okno = MainWindow()
    okno.resize(1280, 860)
    okno.show()

    # Klucze wewnetrzne sa STALE (nieprzetlumaczone), zeby logika ponizej mogla
    # po nich czytac. Tlumaczymy tylko etykiety wyswietlane/zapisywane - wczesniej
    # klucze byly tlumaczone, wiec ``raport["zakladki"]`` rzucalo ``KeyError``
    # (``t()`` zwraca "zakładki" z "ł"), a w trybie EN klucz zmienial sie calkiem.
    liczba_zakladek = okno.pages_widget.count()
    ikona_ok = not okno.windowIcon().isNull()

    # Playbook dołączony do paczki musi być kompletny. Brakujący plik
    # (np. instalator narzędzia) ujawniał się wcześniej dopiero w trakcie
    # instalacji jako „nie znaleziono programu”, po wykonaniu setek akcji.
    # Ten wiersz sprawdza zawartość **spakowanego** programu, więc wyłapuje
    # również regresję w ``datas`` spec-a, której testy źródłowe nie widzą.
    zrodlo = native_install.bundled_source()
    if zrodlo:
        przygotowany = playbook_build.prepare(
            zrodlo, installer.default_selection(), stage=False
        )
        akcje_playbooka = len(przygotowany.actions)
        brakujace = list(przygotowany.missing_programs)
    else:
        akcje_playbooka = 0
        brakujace = ["brak playbooka"]

    raport = {
        "wersja": (i18n.t("wersja"), APP_VERSION),
        "zakladki": (i18n.t("zakładki"), liczba_zakladek),
        "opcje": (i18n.t("opcje w katalogu"), len(catalog.ALL_OPTIONS)),
        "wiersze": (
            i18n.t("wiersze UI"),
            sum(len(p.rows) for p in okno._category_pages.values() if hasattr(p, "rows")),
        ),
        "etykiety": (i18n.t("etykiety"), len(okno.findChildren(QLabel))),
        "przyciski": (i18n.t("przyciski"), len(okno.findChildren(QPushButton))),
        "ikona": (i18n.t("ikona ok"), ikona_ok),
        "akcje playbooka": (i18n.t("akcje playbooka"), akcje_playbooka),
        "brakujace programy": (i18n.t("brakujące programy"), len(brakujace)),
    }
    app.processEvents()
    linie = [f"{etykieta}: {wartosc}" for etykieta, wartosc in raport.values()]
    tekst = "\n".join(linie)

    if out_path:
        try:
            os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as handle:
                handle.write(tekst + "\n")
        except OSError as exc:
            _write(i18n.t("nie udało się zapisać wyniku: {exc}", exc=exc), "stderr")
    _write(tekst)

    QTimer.singleShot(300, app.quit)
    okno.close()
    del okno
    if brakujace:
        _write(
            i18n.t("brak programów wymaganych przez playbook: {lista}", lista=", ".join(brakujace)),
            "stderr",
        )

    ok = (
        liczba_zakladek == len(catalog.CATEGORIES)
        and ikona_ok
        and akcje_playbooka > 0
        and not brakujace
    )
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))

    if args.report:
        return _headless_report(args.report_path)

    if args.smoke_test:
        # Smoke test celowo pomija pojedynczą instancję i podwyższenie uprawnień.
        return _smoke_test(args.smoke_out)

    from .core import system

    # 1. Pojedyncza instancja.
    mutex = _acquire_single_instance()
    if mutex is None:
        from . import i18n

        _write(i18n.t("Aplikacja jest już uruchomiona."), "stderr")
        return 0

    # 2. Podwyzszenie uprawnien PRZED inicjalizacja Qt.
    if not args.no_elevate and not system.is_admin():
        ok, message = system.restart_elevated()
        if ok:
            try:
                ctypes.windll.kernel32.CloseHandle(mutex)
            except Exception:
                pass
            return 0
        # Gdy UAC odrzucono albo ShellExecuteW zawiodl - startujemy bez admina,
        # ale informujemy o tym w interfejsie (tryb tylko do odczytu).
        os.environ["SENTINEL_NO_ADMIN"] = "1"

    # 3. Porzadki po poprzednim uruchomieniu. Katalog roboczy instalatora i
    #    osierocone pliki tymczasowe ustawien zostaja po awarii procesu i nie
    #    sa do niczego potrzebne — kazda instalacja tworzy je od nowa.
    from .core import playbook_build, settings

    settings.prune_temp_files()
    playbook_build.clean_staging()

    # 4. Interfejs graficzny.
    from PyQt6.QtWidgets import QApplication

    from . import APP_NAME, APP_VERSION, i18n
    from .ui import theme
    from .ui.main_window import MainWindow, build_icon

    # Qt interpretuje czesc argumentow (np. -style) jako wlasne, wiec przekazujemy
    # tylko nazwe programu - flagi aplikacji juz przetworzyl argparse.
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setWindowIcon(build_icon())
    app.setStyleSheet(theme.stylesheet())

    window = MainWindow()
    if not system.is_admin():
        window.log(
            i18n.t(
                "Aplikacja działa bez uprawnień administratora — zmiany systemowe nie zostaną zapisane. "
                "Odczyt stanu i raport działają normalnie."
            ),
            level="warn",
        )
    window.show()
    try:
        return app.exec()
    finally:
        # Skrypty w katalogu roboczym moga zawierac dane instalacji; nie
        # zostawiamy ich w profilu uzytkownika po zamknieciu aplikacji.
        playbook_build.clean_staging()


if __name__ == "__main__":
    raise SystemExit(main())
