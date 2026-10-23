"""Sprzata artefakty robocze dekompilacji i buildu.

Kazda sciezka jest wpisana jawnie (nie wyliczana) i przed usunieciem
weryfikowana: po rozwiazaniu musi pozostawac wewnatrz katalogu projektu.
"""

import os
import shutil
import sys

# Na konsoli Windows kodowanie to czesto cp1252, ktore nie ma polskich
# znakow — skrypt konczyl sie ``UnicodeEncodeError`` po usunieciu czesci
# plikow, wiec sprzatanie wygladalo na nieudane.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Skrypt mieszka w tools\, wiec korzeniem projektu jest katalog nadrzedny.
KORZEN = os.path.dirname(os.path.abspath(os.path.dirname(os.path.abspath(__file__))))

PLIKI = (
    # fragmenty, z ktorych skladano ``sentinel/core/installer.py`` podczas
    # odtwarzania kodu - po scaleniu nie sa juz potrzebne
    "_installer_head.py",
    "_installer_mid.py",
    "_installer_tail.py",
    "_installer_tail2.py",
    "archive.txt",
    "build-debug.log",
    "build.log",
    "decompile_err.txt",
    "decompiled_raw.py",
    "disasm_compact.txt",
    "disasm.txt",
    "pycdc-604.patch",
    "report_test.txt",
    "strings_dump.txt",
    "ui-test.log",
    "xdis.txt",
    "to_delete.txt",
    # pliki robocze audytu tlumaczen (generowane przez tools/check_i18n.py
    # podczas uzupelniania tabel - nie sa potrzebne w repo)
    "i18n_dump.json",
    "i18n_missing.json",
)

KATALOGI = (
    "__pycache__",
    ".pytest_cache",
    "build",
    "pycdc-src",
    "pycdc-build",
    "patches",
    "VLMN.Project.Sentinel.exe_extracted",
)


def _onexc(funkcja, sciezka, exc_info):
    """Ponawia usuniecie po zdjeciu atrybutu tylko-do-odczytu.

    Klon gita (``pycdc-src/.git``) zawiera obiekty pack oznaczone read-only,
    wiec zwykly ``shutil.rmtree`` konczy sie ``PermissionError``.
    """

    import stat

    try:
        os.chmod(sciezka, stat.S_IWRITE)
        funkcja(sciezka)
    except OSError:
        raise exc_info[1]


def wewnatrz(sciezka: str) -> bool:
    absolutna = os.path.abspath(os.path.join(KORZEN, sciezka))
    return absolutna.startswith(KORZEN + os.sep) or absolutna == KORZEN


def main() -> int:
    usuniete = 0
    for nazwa in PLIKI:
        if not wewnatrz(nazwa):
            print(f"POMIJAM (poza projektem): {nazwa}")
            continue
        sciezka = os.path.join(KORZEN, nazwa)
        if os.path.isfile(sciezka):
            os.remove(sciezka)
            usuniete += 1
            print(f"usunięto plik: {nazwa}")

    for nazwa in KATALOGI:
        if not wewnatrz(nazwa):
            print(f"POMIJAM (poza projektem): {nazwa}")
            continue
        sciezka = os.path.join(KORZEN, nazwa)
        if os.path.isdir(sciezka):
            shutil.rmtree(sciezka, onexc=_onexc)
            usuniete += 1
            print(f"usunięto katalog: {nazwa}")

    # __pycache__ rozsypane po podkatalogach projektu
    for baza, katalogi, _pliki in os.walk(KORZEN):
        if "__pycache__" in katalogi:
            cel = os.path.join(baza, "__pycache__")
            if wewnatrz(os.path.relpath(cel, KORZEN)):
                shutil.rmtree(cel, ignore_errors=True)
                katalogi.remove("__pycache__")
                usuniete += 1

    print(f"\nrazem usuniętych pozycji: {usuniete}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
