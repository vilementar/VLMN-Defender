"""Informacje o systemie: wersja Windows, uprawnienia, procesy.

Oryginal uzywal ``platform.release()``, ktore na Windows 11 zwraca "10",
i ``ShellExecuteW`` bez sprawdzenia wyniku. Tu wersja czytana jest z
rejestru (``CurrentBuildNumber``), a podwyzszenie uprawnien jest weryfikowane.
"""

from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass

from .. import i18n
from . import exec as sx


@dataclass(frozen=True)
class WindowsInfo:
    """Zweryfikowana charakterystyka systemu."""

    product_name: str
    edition: str
    build: int
    display_version: str
    major: int = 10

    @property
    def is_windows11(self) -> bool:
        # Windows 11 = build 22000+, przy major nadal 10.
        return self.build >= 22000

    @property
    def is_24h2_or_newer(self) -> bool:
        return self.build >= 26100

    @property
    def marketing_name(self) -> str:
        return "Windows 11" if self.is_windows11 else "Windows 10"

    @property
    def label(self) -> str:
        parts = [self.marketing_name]
        if self.edition and self.edition != "Core":
            parts.append(self.edition)
        if self.display_version:
            parts.append(self.display_version)
        if self.build:
            parts.append(f"build {self.build}")
        return " ".join(parts)


_WININFO: WindowsInfo | None = None


def windows_info() -> WindowsInfo:
    """Zwraca (buforowane) informacje o wersji Windows."""

    global _WININFO
    if _WININFO is not None:
        return _WININFO

    product = ""
    edition = ""
    build = 0
    display = ""
    try:
        from sentinel.core import registry

        product = str(
            registry.read(
                registry.HKLM,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
                "ProductName",
                "",
            )
        )
        edition = str(
            registry.read(
                registry.HKLM,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
                "EditionID",
                "",
            )
        )
        raw_build = registry.read(
            registry.HKLM,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            "CurrentBuildNumber",
            "0",
        )
        build = int(str(raw_build).strip() or 0)
        display = str(
            registry.read(
                registry.HKLM,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
                "DisplayVersion",
                "",
            )
        )
    except Exception:
        pass

    if not build:
        try:
            build = sys.getwindowsversion().build  # type: ignore[attr-defined]
        except Exception:
            build = 0

    _WININFO = WindowsInfo(
        product_name=product or "Microsoft Windows",
        edition=edition,
        build=build,
        display_version=display,
    )
    return _WININFO


def is_admin() -> bool:
    """Czy proces ma pelne uprawnienia administratora (token podwyzszony)."""

    if os.name != "nt":
        return os.geteuid() == 0  # type: ignore[attr-defined]
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevated_target() -> str:
    """Sciezka, ktora nalezy uruchomic ponownie z podwyzszonymi uprawnieniami.

    Dla builda PyInstaller jest to ``sys.executable``, dla pracy ze zrodel -
    interpreter plus skrypt glowny.
    """

    if getattr(sys, "frozen", False):
        return sys.executable
    script = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    return script or os.getcwd()


def restart_elevated() -> tuple[bool, str]:
    """Uruchamia proces ponownie jako administrator i zamyka biezacy.

    Oryginal wywolywal ``run_as_admin()`` **po** utworzeniu ``QApplication``,
    nie sprawdzal kodu zwrotu ``ShellExecuteW`` i nie przekazywal argumentow.
    Tu: sprawdzenie przed inicjalizacja GUI, weryfikacja kodu > 32 i
    przekazanie pelnej linii polecen.
    """

    if is_admin():
        return True, i18n.t("już działa jako administrator")

    target = elevated_target()
    params = " ".join(f'"{a}"' for a in sys.argv[1:])
    try:
        code = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, None, 1)
    except Exception as exc:
        return False, str(exc)
    if int(code) <= 32:
        return False, i18n.t("ShellExecuteW zwróciło kod {code} (odrzucono UAC lub brak pliku)", code=code)
    return True, i18n.t("uruchomiono kopię z podwyższonymi uprawnieniami")


def python_bits() -> int:
    return 64 if sys.maxsize > 2**32 else 32


def open_path(path: str) -> sx.Result:
    """Otwiera plik/folder/nazwe ``*.msc`` przez powloke Windows."""

    if not path:
        return sx.Result(False, path, error=i18n.t("pusta ścieżka"))
    if os.name != "nt":
        return sx.run(["xdg-open", path])
    try:
        code = ctypes.windll.shell32.ShellExecuteW(None, "open", path, None, None, 1)
    except Exception as exc:
        return sx.Result(False, path, error=str(exc))
    if int(code) <= 32:
        return sx.Result(False, path, returncode=int(code), error=i18n.t("powłoka odrzuciła żądanie (kod {code})", code=code))
    return sx.Result(True, path)
