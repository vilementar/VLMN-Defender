r"""Internacjonalizacja interfejsu.

Zasada dzialania (zgodna z wymaganiem): jezyk jest wykrywany z **jezyka
interfejsu uzytkownika Windows**. Jesli jest polski - cala aplikacja dziala po
polsku. Dla kazdego innego jezyka (angielski, niemiecki, ale tez np. hiszpanski,
dla ktorego nie ma tlumaczenia) - aplikacja przechodzi na angielski.

Wykrywanie opiera sie na ``GetUserDefaultUILanguage()`` (kod LCID), czyli na
jezyku wybranych w "Jezyk -> Jezyk wyswietlania systemu Windows". Jest to
celowo inne niz jezyk systemu/ustawien regionalnych: na maszynie testowej
``GetSystemDefaultUILanguage`` zwraca en-US, a interfejs uzytkownika jest
polski (pl-PL) i to wlasnie interfejs ma decydowac.

Teksty zrodlowe sa po polsku (tak napisany jest katalog opcji), wiec:

* dla jezyka polskiego ``t()`` zwraca tekst bez zmian,
* dla angielskiego ``t()`` zwraca tlumaczenie z tabeli, a gdy go brak -
  tekst zrodlowy (nigdy pusty string ani klucz).

Tlumaczenia katalogu sa kluczowane **identyfikatorem opcji**, a nie tekstem,
zeby zmiana tresci opisu nie zerwala powiazania.
"""

from __future__ import annotations

import ctypes
import os
import sys

PL = "pl"
EN = "en"

# Jezyki, dla ktorych istnieje pelne tlumaczenie (oprocz polskiego).
SUPPORTED = (PL, EN)

_LANG: str | None = None
_FALLBACK_WARNED: set[str] = set()

LCID_POLISH = 1045


def detect_language() -> str:
    """Zwraca ``pl`` albo ``en`` na podstawie jezyka interfejsu systemu."""

    kod = _ui_language_lcid()
    if kod == LCID_POLISH or _lcid_is_polish(kod):
        return PL
    return EN


def _ui_language_lcid() -> int:
    """LCID jezyka interfejsu uzytkownika (0 gdy nie udalo sie odczytac)."""

    if sys.platform != "win32":
        return 0
    try:
        return int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
    except Exception:
        return 0


def _lcid_is_polish(lcid: int) -> bool:
    """Sprawdza glowny jezyk LCID (mlodsze 10 bitow), lacznie z wariantami."""

    if not lcid:
        return False
    if lcid == LCID_POLISH:
        return True
    # 0x0415 = pl-PL; inne warianty polskiego maja ten sam identyfikator jezyka.
    return (lcid & 0x3FF) == (LCID_POLISH & 0x3FF)


def locale_name() -> str:
    """Nazwa ustawienia regionalnego interfejsu (np. ``pl-PL``) - do logow."""

    if sys.platform != "win32":
        return os.environ.get("LANG", "")
    try:
        bufor = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(bufor, 85):
            return bufor.value
    except Exception:
        pass
    return ""


def lang() -> str:
    """Aktywny jezyk aplikacji (``pl`` albo ``en``)."""

    global _LANG
    if _LANG is None:
        wymuszony = os.environ.get("SENTINEL_LANG", "").strip().lower()
        if wymuszony in SUPPORTED:
            _LANG = wymuszony
        else:
            _LANG = detect_language()
    return _LANG


def set_lang(kod: str) -> None:
    """Wymusza jezyk (uzywane w testach i przez zmienna srodowiskowa)."""

    global _LANG
    if kod not in SUPPORTED:
        raise ValueError(f"nieobslugiwany jezyk: {kod!r} (dostepne: {SUPPORTED})")
    _LANG = kod


def reset_lang() -> None:
    """Przywraca jezyk wykryty z systemu."""

    global _LANG
    _LANG = None


def t(msgid: str, **zmienne) -> str:
    """Tlumaczy tekst interfejsu i podstawia zmienne.

    ``msgid`` jest jednoczesnie tekstem polskim - dzieki temu brak tlumaczenia
    nigdy nie produkuje pustego napisu ani surowego klucza.
    """

    tekst = msgid
    if lang() != PL:
        tekst = _translate(msgid)
    if zmienne:
        try:
            tekst = tekst.format(**zmienne)
        except (KeyError, IndexError):
            # Niepsujacy fallback: zwracamy tekst bez podstawienia.
            pass
    return tekst


def _translate(msgid: str) -> str:
    from .tables import MESSAGE_EN

    wynik = MESSAGE_EN.get(msgid)
    if wynik is None:
        if msgid not in _FALLBACK_WARNED:
            _FALLBACK_WARNED.add(msgid)
        return msgid
    return wynik


def plural(n: int, forms: dict[str, str]) -> str:
    """Wybiera forme gramatyczna dla liczby ``n``.

    ``forms`` musi zawierac klucze:

    * ``one``   - "1 opcja" / "1 option"
    * ``few``   - "2 opcje"  (tylko polski; dla ``en`` moze byc pominiety)
    * ``many``  - "5 opcji" / "5 options"

    Reguly zgodne z Unicode CLDR dla ``pl`` i ``en``.
    """

    if lang() == PL:
        if n == 1:
            return forms["one"]
        reszta = abs(n) % 10
        dziesiatki = abs(n) % 100
        if 2 <= reszta <= 4 and not 12 <= dziesiatki <= 14:
            return forms.get("few", forms["many"])
        return forms["many"]
    return forms["one"] if abs(n) == 1 else forms.get("many", forms["one"])


def missing_count() -> int:
    """Liczba tekstow, dla ktorych zabraklo tlumaczenia (do testow)."""

    return len(_FALLBACK_WARNED)


# --------------------------------------------------------------------------- #
# Katalog opcji
# --------------------------------------------------------------------------- #
#
# Tlumaczenia katalogu sa kluczowane identyfikatorem opcji, a nie tekstem
# zrodlowym. Zmiana tresci opisu po polsku nie zrywa wiec powiazania, a brak
# tlumaczenia oznacza pokazanie tekstu polskiego (nigdy pustego napisu).


def tr_title(option_id: str, default: str) -> str:
    """Tytul opcji."""

    return _catalog_value(option_id, "title", default)


def tr_description(option_id: str, default: str) -> str:
    """Opis opcji."""

    return _catalog_value(option_id, "desc", default)


def tr_risk(option_id: str, default: str) -> str:
    """Ostrzezenie o ryzyku (puste, gdy opcja nie jest ryzykowna)."""

    if not default:
        return default
    return _catalog_value(option_id, "risk", default)


def tr_group(name: str) -> str:
    """Nazwa grupy opcji."""

    if lang() == PL:
        return name
    from .tables import GROUP_EN

    return GROUP_EN.get(name, name)


def tr_category(category_id: str, field: str, default: str) -> str:
    """Tytul lub podtytul zakladki (``field`` to ``title`` albo ``subtitle``)."""

    if lang() == PL:
        return default
    from .tables import CATEGORY_EN

    return CATEGORY_EN.get((category_id, field), default)


def _catalog_value(option_id: str, field: str, default: str) -> str:
    if lang() == PL:
        return default
    from .tables import CATALOG_EN

    wpis = CATALOG_EN.get(option_id)
    if not wpis:
        if option_id not in _FALLBACK_WARNED:
            _FALLBACK_WARNED.add(option_id)
        return default
    return wpis.get(field, default)


def catalog_missing(option_ids, field: str = "title") -> list[str]:
    """Zwraca identyfikatory opcji bez tlumaczenia danego pola (do testow)."""

    from .tables import CATALOG_EN

    return [
        oid
        for oid in option_ids
        if field not in (CATALOG_EN.get(oid) or {})
    ]