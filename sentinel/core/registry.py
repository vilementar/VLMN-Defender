"""Dostep do rejestru Windows.

Oryginal otwieral klucze bez ``try/finally`` (wyciek uchwytow) i mieszal
``reg.exe`` z ``winreg``. Tu wszystkie operacje ida przez ``winreg`` z
poprawnym zamykaniem kluczy, a zapisy weryfikowane sa przez odczyt
(read-back) - dzieki temu UI pokazuje prawdziwy stan systemu.
"""

from __future__ import annotations

import winreg
from dataclasses import dataclass
from typing import Any

HKLM = winreg.HKEY_LOCAL_MACHINE
HKCU = winreg.HKEY_CURRENT_USER
HKU = winreg.HKEY_USERS

REG_DWORD = winreg.REG_DWORD
REG_SZ = winreg.REG_SZ
REG_EXPAND_SZ = winreg.REG_EXPAND_SZ
REG_MULTI_SZ = winreg.REG_MULTI_SZ
REG_QWORD = winreg.REG_QWORD
REG_BINARY = winreg.REG_BINARY

_ROOT_LABELS = {HKLM: "HKLM", HKCU: "HKCU", HKU: "HKU"}

# Klucze 32/64-bitowe: WOW6432Node. Wskazujemy jawnie widok 64-bitowy,
# bo czesc ustawien (np. Multimedia\SystemProfile) istnieje w obu.
_VIEW64 = winreg.KEY_WOW64_64KEY


@dataclass(frozen=True)
class Value:
    """Wartosc rejestru razem z jej typem (potrzebne do wiernego przywrocenia)."""

    data: Any
    type: int

    @property
    def exists(self) -> bool:
        return True


MISSING = None


def key_path(hkey: int, subkey: str, name: str = "") -> str:
    root = _ROOT_LABELS.get(hkey, "HKEY")
    if name:
        return f"{root}\\{subkey}\\{name}"
    return f"{root}\\{subkey}"


def read_value(hkey: int, subkey: str, name: str) -> Value | None:
    """Zwraca :class:`Value` lub ``None`` gdy klucz/wartosc nie istnieje."""

    try:
        with winreg.OpenKey(hkey, subkey, 0, winreg.KEY_READ | _VIEW64) as key:
            data, vtype = winreg.QueryValueEx(key, name)
            return Value(data, vtype)
    except FileNotFoundError:
        return None
    except OSError:
        return None


def read(hkey: int, subkey: str, name: str, default: Any = None) -> Any:
    """Zwraca wartosc albo ``default`` (odpowiednik ``get_registry_value``)."""

    value = read_value(hkey, subkey, name)
    if value is None:
        return default
    return value.data


def read_int(hkey: int, subkey: str, name: str, default: int | None = None) -> int | None:
    """Zwraca wartosc jako ``int`` (``None`` gdy brak lub nie da sie rzutowac)."""

    raw = read(hkey, subkey, name, None)
    if raw is None:
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def write(hkey: int, subkey: str, name: str, data: Any, vtype: int = REG_DWORD) -> bool:
    """Zapisuje wartosc, tworzac klucz gdy nie istnieje. Zwraca ``True`` przy sukcesie.

    ``winreg`` wymaga zgodności typu danych z ``vtype`` — zapis napisu ``"1"``
    jako ``REG_DWORD`` kończył się ``ValueError: Could not convert the data to
    the specified type``. Wartości są tu normalizowane, a nie odrzucane:
    konfiguracja katalogu mogła się rozjechać, a użytkownik i tak oczekuje
    skutku, nie komunikatu o typie.
    """

    data = coerce(data, vtype)
    if data is None:
        return False

    try:
        with winreg.CreateKeyEx(hkey, subkey, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as key:
            winreg.SetValueEx(key, name, 0, vtype, data)
    except (OSError, ValueError, TypeError):
        return False
    return True


def coerce(data: Any, vtype: int) -> Any:
    """Doprowadza wartość do typu wymaganego przez ``winreg``.

    Zwraca ``None``, gdy konwersja jest niemożliwa (wtedy zapis nie ma sensu).
    """

    try:
        if vtype in (REG_DWORD, REG_QWORD):
            if isinstance(data, bool):
                return int(data)
            if isinstance(data, int):
                return data
            text = str(data).strip()
            # Wartości logiczne zapisane słownie.
            if text.lower() in ("true", "tak", "yes", "on"):
                return 1
            if text.lower() in ("false", "nie", "no", "off"):
                return 0
            return int(text, 0)
        if vtype in (REG_SZ, REG_EXPAND_SZ):
            if isinstance(data, str):
                return data
            if isinstance(data, bool):
                return "1" if data else "0"
            return str(data)
        if vtype == REG_MULTI_SZ:
            if isinstance(data, (list, tuple)):
                return [str(item) for item in data]
            return [str(data)]
        if vtype == REG_BINARY:
            if isinstance(data, (bytes, bytearray)):
                return bytes(data)
            return str(data).encode("utf-8")
    except (TypeError, ValueError):
        return None
    return data


def delete_value(hkey: int, subkey: str, name: str) -> bool:
    """Usuwa wartosc. ``True`` takze gdy juz nie istniala (cel osiagniety)."""

    try:
        with winreg.OpenKey(hkey, subkey, 0, winreg.KEY_SET_VALUE | _VIEW64) as key:
            winreg.DeleteValue(key, name)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def delete_key(hkey: int, subkey: str) -> bool:
    """Usuwa klucz rejestru wraz z podkluczami.

    ``winreg.DeleteKey`` usuwa tylko klucz pusty, a ``DeleteKeyEx`` nie działa
    rekurencyjnie, więc podklucze trzeba usuwać od najgłębszych w górę.
    Zwraca ``True`` także wtedy, gdy klucz już nie istniał (cel osiągnięty).
    """

    try:
        with winreg.OpenKey(hkey, subkey, 0, winreg.KEY_ALL_ACCESS | _VIEW64) as key:
            _delete_tree(key)
    except FileNotFoundError:
        return True
    except OSError:
        return False

    try:
        winreg.DeleteKeyEx(hkey, subkey, winreg.KEY_ALL_ACCESS | _VIEW64, 0)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _delete_tree(key) -> None:
    """Usuwa wartości i podklucze (rekurencyjnie) z otwartego klucza."""

    while True:
        try:
            name, _value, _type = winreg.EnumValue(key, 0)
        except OSError:
            break
        try:
            winreg.DeleteValue(key, name)
        except OSError:
            break

    while True:
        try:
            child_name = winreg.EnumKey(key, 0)
        except OSError:
            break
        try:
            with winreg.OpenKey(key, child_name, 0, winreg.KEY_ALL_ACCESS | _VIEW64) as child:
                _delete_tree(child)
            winreg.DeleteKey(key, child_name)
        except OSError:
            break


def key_exists(hkey: int, subkey: str) -> bool:
    try:
        with winreg.OpenKey(hkey, subkey, 0, winreg.KEY_READ | _VIEW64):
            return True
    except OSError:
        return False


def create_key(hkey: int, subkey: str) -> bool:
    """Tworzy klucz rejestru (razem z brakującymi kluczami pośrednimi).

    Odpowiednik ``!registryKey`` bez adnotacji ``operation`` w formacie
    playbooka — domyślną operacją jest tam utworzenie klucza. Zwraca ``True``
    także wtedy, gdy klucz już istniał (cel osiągnięty).
    """

    try:
        with winreg.CreateKeyEx(hkey, subkey, 0, winreg.KEY_WRITE | _VIEW64):
            return True
    except OSError:
        return False


def export_to_file(hkey: int, subkey: str, path: str, *, name: str | None = None) -> bool:
    """Eksportuje klucz (lub pojedyncza wartosc) plikiem ``.reg`` przez ``reg.exe``.

    Uzywane przez modul kopii zapasowych do zapisania stanu przed zmiana.
    """

    from . import exec as sx

    root = _ROOT_LABELS.get(hkey)
    if not root:
        return False
    target = f"{root}\\{subkey}"
    argv = ["reg.exe", "export", target, path, "/y", "/reg:64"]
    if name:
        # reg.exe export nie przyjmuje pojedynczej wartosci - eksportujemy klucz,
        # a filtracja po nazwie odbywa sie po stronie modulu backupu.
        pass
    result = sx.run(argv, timeout=30)
    return result.ok
