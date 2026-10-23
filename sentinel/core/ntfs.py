r"""Ustawienia NTFS: znaczniki ostatniego dostepu i nazwy 8.3.

Oryginal rozpoznawal stan przez ``'1' in result.stdout`` na wyjsciu
``fsutil behavior query``. To dzialalo przypadkowo: tekst zawiera numer
wersji, liczby w nawiasach i etykiety, wiec jedynka trafiala sie takze wtedy,
gdy funkcja byla **wlaczona**. Ponadto ``fsutil`` wymaga admina i na systemie
bez uprawnien zwraca blad, ktory byl interpretowany jako "wylaczone".

Tu stan czytamy z rejestru (``SYSTEM\CurrentControlSet\Control\FileSystem``),
co jest zrodlem prawdy dla ``fsutil`` i nie zalezy od jezyka ani uprawnien.

Znaczenie ``NtfsDisableLastAccessUpdate``:

* bit 31 (``0x80000000``) ustawiony = tryb "zarzadzany przez uzytkownika",
* niska czesc: ``0`` = aktualizacje wlaczone, ``1`` = wylaczone
  (dla trybu systemowego ``2`` = wlaczone, ``3`` = wylaczone).
"""

from __future__ import annotations

from .. import i18n
from . import actions as act
from . import exec as sx
from . import registry

FS_KEY = r"SYSTEM\CurrentControlSet\Control\FileSystem"
USER_MANAGED_FLAG = 0x8000_0000

LAST_ACCESS = "NtfsDisableLastAccessUpdate"
EIGHT_DOT_THREE = "NtfsDisable8dot3NameCreation"
LONG_PATHS = "LongPathsEnabled"


def last_access_state() -> act.TriState:
    """ON = aktualizacje czasu ostatniego dostepu wylaczone."""

    raw = registry.read_int(registry.HKLM, FS_KEY, LAST_ACCESS, None)
    if raw is None:
        return act.TriState.UNKNOWN
    mode = raw & ~USER_MANAGED_FLAG
    # 1 i 3 = wylaczone (1 zarzadzane przez uzytkownika, 3 przez system).
    return act.TriState.ON if mode in (1, 3) else act.TriState.OFF


def set_last_access(disabled: bool) -> sx.Result:
    """1 = wylaczone (zarzadzane przez uzytkownika), 2 = wlaczone."""

    value = 1 if disabled else 2
    shell = sx.run(
        ["fsutil", "behavior", "set", "disablelastaccess", str(value)],
        timeout=30,
        label=f"fsutil disablelastaccess {value}",
    )
    if not shell.ok:
        return shell
    if last_access_state() is not (act.TriState.ON if disabled else act.TriState.OFF):
        return sx.Result(
            False,
            shell.command,
            returncode=shell.returncode,
            stdout=shell.stdout,
            error=i18n.t("fsutil zgłosił sukces, ale rejestr nadal pokazuje poprzedni stan"),
        )
    return shell


def eight_dot_three_state() -> act.TriState:
    """ON = tworzenie nazw 8.3 wylaczone.

    ``NtfsDisable8dot3NameCreation``: 0 = wlaczone, 1 = wylaczone globalnie,
    2 = zarzadzane per wolumin, 3 = wylaczone poza woluminem systemowym.
    """

    raw = registry.read_int(registry.HKLM, FS_KEY, EIGHT_DOT_THREE, None)
    if raw is None:
        return act.TriState.UNKNOWN
    return act.TriState.ON if raw in (1, 3) else act.TriState.OFF


def set_eight_dot_three(disabled: bool) -> sx.Result:
    value = 1 if disabled else 0
    shell = sx.run(
        ["fsutil", "behavior", "set", "disable8dot3", str(value)],
        timeout=30,
        label=f"fsutil disable8dot3 {value}",
    )
    if not shell.ok:
        return shell
    if eight_dot_three_state() is not (act.TriState.ON if disabled else act.TriState.OFF):
        return sx.Result(
            False,
            shell.command,
            returncode=shell.returncode,
            stdout=shell.stdout,
            error="fsutil zgłosił sukces, ale rejestr nadal pokazuje poprzedni stan",
        )
    return shell


def long_paths_state() -> act.TriState:
    """ON = obsluga sciezek powyzej 260 znakow (LongPathsEnabled)."""

    raw = registry.read_int(registry.HKLM, FS_KEY, LONG_PATHS, None)
    if raw is None:
        return act.TriState.OFF
    return act.TriState.ON if raw == 1 else act.TriState.OFF


def set_long_paths(enabled: bool) -> sx.Result:
    ok = registry.write(registry.HKLM, FS_KEY, LONG_PATHS, 1 if enabled else 0, registry.REG_DWORD)
    if not ok:
        return sx.Result(False, LONG_PATHS, error="brak uprawnień do zapisu")
    return sx.Result(True, LONG_PATHS, stdout=f"{LONG_PATHS} = {int(enabled)}")
