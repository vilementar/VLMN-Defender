r"""Kompiluje VLMN Project Sentinel do pojedynczego pliku .exe.

Uzycie::

    py -3.14 tools\build.py              # build wydaniowy -> dist\VLMN.Project.Sentinel.exe
    py -3.14 tools\build.py --debug      # wariant z konsola i bez UAC (do testow)
    py -3.14 tools\build.py --test       # build + smoke test spakowanego exe
    py -3.14 tools\build.py --icon       # przegeneruj assets\vlmn.ico

Skrypt jest powtarzalny i niezalezny od PATH budujacego: przed buildem
sprawdza wersje narzedzi, a po buildzie weryfikuje wynik (rozmiar, metadane
wersji, ikona, manifest UAC, brak obcych bibliotek ICU).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(KORZEN, "VLMN.Project.Sentinel.spec")
DIST = os.path.join(KORZEN, "dist")
EXE = os.path.join(DIST, "VLMN.Project.Sentinel.exe")
EXE_DEBUG = os.path.join(DIST, "VLMN.Project.Sentinel-Debug.exe")
ICO = os.path.join(KORZEN, "assets", "vlmn.ico")
ICU_PREFIXES = ("icudt", "icuuc", "icuin", "icuio", "icutu")


def _run(argv: list[str], **kwargs) -> subprocess.CompletedProcess:
    print("  $", " ".join(argv[:6]) + (" ..." if len(argv) > 6 else ""))
    return subprocess.run(argv, cwd=KORZEN, text=True, capture_output=True, **kwargs)


def sprawdz_zaleznosci() -> None:
    """Weryfikuje narzedzia przed buildem - zeby blad nie wyszedl w polowie."""

    braki = []
    for modul in ("PyQt6", "PyInstaller", "PIL"):
        wynik = _run([sys.executable, "-c", f"import {modul}"])
        if wynik.returncode != 0:
            braki.append(modul)
    if braki:
        raise SystemExit(
            "Brakuje pakietow: " + ", ".join(braki) + "\n"
            "Zainstaluj je: py -3.14 -m pip install -r requirements.txt"
        )

    if not os.path.isfile(ICO):
        print("  brak assets/vlmn.ico - generuje...")
        generuj_ikone()

    wersja = _run([sys.executable, "-c", "import PyInstaller;print(PyInstaller.__version__)"])
    qt = _run([sys.executable, "-c", "from PyQt6.QtCore import QT_VERSION_STR;print(QT_VERSION_STR)"])
    print(f"  Python {sys.version.split()[0]} | PyInstaller {wersja.stdout.strip()} | Qt {qt.stdout.strip()}")


def generuj_ikone() -> None:
    wynik = _run([sys.executable, os.path.join(KORZEN, "tools", "make_icon.py")])
    sys.stdout.write(wynik.stdout)
    if wynik.returncode != 0:
        sys.stderr.write(wynik.stderr)
        raise SystemExit("generowanie ikony nie powiodlo sie")


def buduj(debug: bool) -> str:
    env = dict(os.environ)
    if debug:
        env["SENTINEL_DEBUG_BUILD"] = "1"
    else:
        env.pop("SENTINEL_DEBUG_BUILD", None)

    print(f"\n[1/3] Build ({'debug' if debug else 'wydaniowy'})...")
    proc = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", os.path.basename(SPEC)],
        cwd=KORZEN,
        env=env,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout[-4000:])
        sys.stderr.write(proc.stderr[-4000:])
        raise SystemExit("build nie powiodl sie")

    sciezka = EXE_DEBUG if debug else EXE
    if not os.path.isfile(sciezka):
        raise SystemExit(f"oczekiwano pliku {sciezka}, ale nie istnieje")
    return sciezka


def weryfikuj(sciezka: str, debug: bool) -> None:
    """Sprawdza wynikowy plik: rozmiar, wersje, manifest, brak obcego ICU."""

    print("\n[2/3] Weryfikacja pliku...")
    rozmiar_mb = os.path.getsize(sciezka) / 1024 / 1024
    print(f"  {os.path.basename(sciezka)}: {rozmiar_mb:.1f} MB")
    if rozmiar_mb > 60:
        print("  OSTRZEZENIE: plik duzo wiekszy niz oczekiwano (~37 MB) - sprawdz zawartosc")

    dane = open(sciezka, "rb").read()

    # Metadane wersji (oryginal mial FileVersion 0.0.0.0 i puste pola).
    if b"V\x00L\x00M\x00N\x00 \x00P\x00r\x00o\x00j\x00e\x00c\x00t\x00" not in dane and b"VLMN Project Sentinel" not in dane:
        print("  OSTRZEZENIE: nie znaleziono nazwy produktu w zasobach wersji")
    else:
        print("  metadane wersji: obecne")

    # Manifest UAC.
    manifest = re.search(rb"<requestedExecutionLevel[^/]*/>", dane)
    poziom = manifest.group(0).decode() if manifest else ""
    oczekiwany = "asInvoker" if debug else "requireAdministrator"
    if oczekiwany in poziom:
        print(f"  manifest UAC: {oczekiwany}")
    else:
        print(f"  OSTRZEZENIE: manifest UAC = {poziom or 'brak'} (oczekiwano {oczekiwany})")

    # Obce ICU nie powinno trafic do archiwum (patrz komentarz w spec).
    icu = sorted({m.group(0).decode() for m in re.finditer(rb"icu[a-z]{2}\d*\.dll", dane)})
    if icu:
        print(f"  OSTRZEZENIE: w pliku sa biblioteki ICU: {icu}")
        print("  (Qt6Core laczy sie z systemowym ICU z System32 - obce kopie moga je przeslonic)")
    else:
        print("  brak obcych bibliotek ICU (Qt6Core uzyje systemowego)")


def smoke_test(sciezka: str) -> bool:
    """Uruchamia spakowany exe w trybie testowym (bez zmian w systemie)."""

    print("\n[3/3] Smoke test spakowanego pliku...")
    wynik = os.path.join(KORZEN, "build", "smoke.txt")
    os.makedirs(os.path.dirname(wynik), exist_ok=True)
    if os.path.isfile(wynik):
        os.remove(wynik)

    proc = subprocess.run(
        [sciezka, "--smoke-test", "--smoke-out", wynik],
        cwd=KORZEN,
        capture_output=True,
        text=True,
        timeout=300,
    )
    sys.stdout.write(proc.stdout)
    if proc.stderr.strip():
        sys.stderr.write(proc.stderr[:2000])
    if proc.returncode != 0:
        print(f"  SMOKE TEST NIE UDAL SIE (kod {proc.returncode})")
        return False
    if not os.path.isfile(wynik):
        print("  SMOKE TEST NIE UDAL SIE (brak pliku wyniku)")
        return False

    zawartosc = open(wynik, encoding="utf-8").read()

    # Etykiety w pliku wyniku sa **tlumaczone** (zaleza od jezyka systemu, na
    # ktorym uruchomiono exe), wiec weryfikacja nie moze szukac polskich nazw
    # typu "zakladki: 9". Czytamy wartosci po kolejnosci wierszy - ta jest
    # stala, bo wynika z kolejnosci kluczy w slowniku raportu w app.py:
    #   wersja, zakladki, opcje w katalogu, wiersze UI, etykiety, przyciski, ikona,
    #   akcje playbooka, brakujace programy
    wiersze = [linia.strip() for linia in zawartosc.splitlines() if ":" in linia]
    wartosci = [linia.rsplit(":", 1)[1].strip() for linia in wiersze]
    if len(wartosci) < 9:
        print(f"  SMOKE TEST: oczekiwano 9 wierszy wyniku, jest {len(wartosci)}")
        print("  " + zawartosc.replace("\n", "\n  ")[:400])
        return False

    def liczba(pozycja: int) -> int:
        try:
            return int(wartosci[pozycja])
        except ValueError:
            return -1

    # Liczba zakladek jest czytana z katalogu, a nie wpisana na sztywno -
    # dzieki temu dodanie/zmiana zakladki nie wymaga edycji tego skryptu.
    try:
        sys.path.insert(0, KORZEN)
        from sentinel.core import catalog as _catalog

        oczekiwane_zakladki = len(_catalog.CATEGORIES)
    except Exception:
        oczekiwane_zakladki = 10

    problemy = []
    if liczba(1) != oczekiwane_zakladki:
        problemy.append(f"zakladki: {wartosci[1]} (oczekiwano {oczekiwane_zakladki})")
    if liczba(2) < 100:
        problemy.append(f"opcje w katalogu: {wartosci[2]} (oczekiwano ponad 100)")
    if liczba(3) != liczba(2):
        problemy.append(f"wiersze UI ({wartosci[3]}) != liczba opcji ({wartosci[2]})")
    if liczba(4) < 50:
        problemy.append(f"etykiety: {wartosci[4]} (oczekiwano ponad 50)")
    if liczba(5) < 10:
        problemy.append(f"przyciski: {wartosci[5]} (oczekiwano ponad 10)")
    if wartosci[6].lower() != "true":
        problemy.append(f"ikona nie zostala wczytana: {wartosci[6]}")

    # Playbook jest wbudowany w paczke (spec: datas -> "playbook"). Brak
    # ktoregokolwiek pliku z akcji !run/exeDir ujawnial sie dotad dopiero
    # w trakcie instalacji jako "nie znaleziono programu".
    if liczba(7) < 1:
        problemy.append(f"brak akcji playbooka w paczce: {wartosci[7]}")
    if liczba(8) != 0:
        problemy.append(f"brakujace programy playbooka: {wartosci[8]}")

    if problemy:
        for problem in problemy:
            print(f"  SMOKE TEST: {problem}")
        return False

    print("  smoke test: OK")
    print(f"    zakladki={wartosci[1]} opcje={wartosci[2]} wiersze={wartosci[3]}")
    print(f"    etykiety={wartosci[4]} przyciski={wartosci[5]} ikona={wartosci[6]}")
    print(f"    akcje playbooka={wartosci[7]} brakujace programy={wartosci[8]}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Buduje VLMN Project Sentinel do .exe")
    parser.add_argument("--debug", action="store_true", help="wariant z konsola i bez wymuszonego UAC")
    parser.add_argument("--test", action="store_true", help="uruchom smoke test po buildzie (wymaga --debug)")
    parser.add_argument("--icon", action="store_true", help="tylko przegeneruj ikone i zakoncz")
    args = parser.parse_args()

    if args.icon:
        generuj_ikone()
        return 0

    if args.test and not args.debug:
        print("Smoke test wymaga wariantu --debug (build wydaniowy wymusza monit UAC,")
        print("ktorego w sesji nieinteraktywnej nie ma kto zatwierdzic).")
        args.debug = True

    os.chdir(KORZEN)
    print("Sprawdzanie zaleznosci...")
    sprawdz_zaleznosci()

    sciezka = buduj(args.debug)
    weryfikuj(sciezka, args.debug)
    if args.test:
        if not smoke_test(sciezka):
            return 1

    print("\nGotowe:")
    print(f"  {sciezka}")
    if not args.debug:
        print("\nUruchomienie: dwuklik (pojawi sie monit UAC) albo:")
        print('  .\\dist\\VLMN.Project.Sentinel.exe')
        print("Bez wprowadzania zmian w systemie:")
        print('  .\\dist\\VLMN.Project.Sentinel-Debug.exe --report   (wariant --debug)')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
