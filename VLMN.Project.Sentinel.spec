# -*- mode: python ; coding: utf-8 -*-
r"""Spec PyInstaller dla VLMN Project Sentinel.

Roznice wzgledem oryginalnego builda (``VLMN.Project.Sentinel.exe``, 37,6 MB):

``uac_admin=True``
    Oryginal podnosil uprawnienia w kodzie przez ``ShellExecuteW`` wywolywane
    **po** ``QApplication(...)`` i ``app.setStyle('Fusion')`` - proces zdazyl
    zainicjowac Qt, po czym robil ``sys.exit(0)``, zostawiajac na czesci
    systemow wiszacy proces lub migajace okno. Manifest UAC zalatwia to
    poprawnie: system sam pyta o zgode przed uruchomieniem.

``version='assets/version_info.txt'``
    Oryginal mial ``FileVersion 0.0.0.0`` i puste ``ProductName``/
    ``CompanyName``, wiec we wlasciwosciach pliku i w Menadzerze zadan nie dalo
    sie rozpoznac programu.

``icon='assets/vlmn.ico'``
    Oryginal ladowal ``vlmn.ico`` przez ``os.path.exists`` z katalogu biezacego;
    plik nie byl dolaczony do archiwum PyInstaller, wiec exe i okno nie mialy
    zadnej ikony.

Odchudzenie
    Aplikacja uzywa wylacznie QtWidgets/QtGui/QtCore, wiec QML, Quick, WebEngine,
    DBus i Multimedia sa wykluczone. Zostawiamy ``opengl32sw.dll`` (programowy
    rasterizer Qt) - bez niego na maszynach z uszkodzonym sterownikiem GPU
    interfejs moze sie nie uruchomic.
"""

import os

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

# Wariant debug (SENTINEL_DEBUG_BUILD=1) buduje osobny plik z konsola i bez
# wymuszonego podwyzszenia UAC. Sluzy do weryfikacji spakowanego bundle'a:
# bez manifestu UAC mozna uruchomic exe z sesji nieinteraktywnej i sprawdzic,
# czy wszystkie biblioteki (w szczegolnosci Qt6Core -> systemowe ICU) laduja sie
# poprawnie. Build wydaniowy zawsze ma console=False i uac_admin=True.
DEBUG_BUILD = os.environ.get("SENTINEL_DEBUG_BUILD", "") == "1"

NAZWA = "VLMN.Project.Sentinel-Debug" if DEBUG_BUILD else "VLMN.Project.Sentinel"

# Modul startowy to skrypt ``run.py`` w korzeniu repozytorium.
ENTRY = "run.py"

hiddenimports = collect_submodules("sentinel")

excludes = [
    # Qt: nieuzywane moduly
    "PyQt6.QtQml",
    "PyQt6.QtQuick",
    "PyQt6.QtQuickWidgets",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebEngineWidgets",
    "PyQt6.QtWebSockets",
    "PyQt6.QtNetwork",
    "PyQt6.QtDBus",
    "PyQt6.QtMultimedia",
    "PyQt6.QtSvg",
    "PyQt6.QtPdf",
    "PyQt6.QtPrintSupport",
    "PyQt6.QtOpenGL",
    "PyQt6.QtTest",
    "PyQt6.QtSql",
    "PyQt6.QtDesigner",
    "PyQt6.QtHelp",
    "PyQt6.QtBluetooth",
    "PyQt6.QtNfc",
    "PyQt6.QtPositioning",
    "PyQt6.QtSensors",
    "PyQt6.QtSerialPort",
    # Python: narzedzia developerskie, ktore nie sa potrzebne w runtime
    "pytest",
    "_pytest",
    "pip",
    "setuptools",
    "pkg_resources",
    "distutils",
    "lib2to3",
    "pydoc_data",
    "doctest",
    "pdb",
    "unittest",
    "xmlrpc",
    "tkinter",
    "matplotlib",
    "numpy",
    "PIL",
    "torch",
]

a = Analysis(
    [ENTRY],
    pathex=["."],
    binaries=[],
    # Zasoby graficzne musza byc jawnie dolaczone do archiwum. W wersji 1.x
    # ``vlmn.ico`` nie bylo w ``datas``, wiec ``os.path.exists('vlmn.ico')``
    # w spakowanym buildzie zwracalo False i okno nie mialo zadnej ikony.
    # PyInstaller rozpakowuje te pliki do ``sys._MEIPASS``.
    datas=[
        ("assets/app-icon.png", "assets"),
        ("assets/vlmn.ico", "assets"),
        # Playbook dołączony do aplikacji: instalator czyta go bezpośrednio,
        # więc build musi zawierać cały katalog (akcje + skrypty pomocnicze).
        ("assets/playbook", "playbook"),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# --- Filtrowanie zebranych binariow -------------------------------------- #
#
# Qt6Core importuje ``icuuc.dll`` symbolami **niewersjonowanymi** (``ucnv_open``,
# a nie ``ucnv_open_78``), czyli wiazany jest z ICU dostarczanym przez system
# (``C:\Windows\System32\icuuc.dll``, obecnym w Windows 10 1703+ / 11).
#
# PyInstaller potrafi jednak podciagnac ``icuuc.dll`` i ogromne ``icudtNN.dll``
# z przypadkowego katalogu obecnego w PATH podczas budowania (np. z bundli
# poppler/conda/Steam). To jest podwojnie zle:
#
# * doklada kilkanascie MB do pliku wykonywalnego,
# * katalog aplikacji ma w kolejnosci przeszukiwania priorytet przed System32,
#   wiec dolozona kopia ICU o innej wersji moze przeslonic systemowa i
#   uniemozliwic uruchomienie programu na innej maszynie,
# * build staje sie nieprzenoszny - zalezy od tego, co mial w PATH budujacy.
#
# Oryginalny build (VLMN.Project.Sentinel.exe) nie zawieral ICU wcale i dzialal
# na systemowym ICU - wiec odfiltrowujemy je swiadomie.
_ICU = ("icudt", "icuuc", "icuin", "icuio", "icutu", "icutest")


def _czy_icu(nazwa: str) -> bool:
    dol = nazwa.replace("\\", "/").lower().rsplit("/", 1)[-1]
    return dol.startswith(_ICU) and dol.endswith(".dll")


a.binaries = TOC(
    (nazwa, sciezka, typ)
    for nazwa, sciezka, typ in a.binaries
    if not _czy_icu(str(nazwa))
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name=NAZWA,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=DEBUG_BUILD,
    disable_windowed_traceback=DEBUG_BUILD,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/vlmn.ico",
    version="assets/version_info.txt",
    uac_admin=not DEBUG_BUILD,
)
