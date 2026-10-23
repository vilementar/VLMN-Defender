"""Plany zasilania i ustawienia procesora.

Blad znaleziony w oryginale:

.. code-block:: text

    powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61
    powercfg -setactive      e9a42b02-d5df-448d-aa00-03f14749eb61

``-duplicatescheme`` **tworzy kopie** planu i nadaje jej nowy, losowy GUID,
ktory drukuje na stdout. GUID podany jako argument to GUID szablonu, ktory na
czystym systemie w ogole nie istnieje na liscie planow. Drugie polecenie wiec
albo konczylo sie bledem, albo aktywowalo cos innego niz utworzona kopia -
a utworzony plan zostawal jako smiec w systemie.

Tu: GUID nowej kopii jest parsowany z wyjscia i to on jest aktywowany,
a przy wylaczaniu opcji kopia jest usuwana.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .. import i18n
from . import exec as sx

# Szablon "Ultimate Performance" (Najwyzsza wydajnosc).
ULTIMATE_TEMPLATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
HIGH_PERFORMANCE = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
POWER_SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"

_GUID_RE = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")
_NAME_RE = re.compile(r"\(([^()]*)\)\s*\*?\s*$")


def _scheme_name(line: str) -> str:
    """Wyciaga nazwe planu z linii ``powercfg``.

    Format to ``Power Scheme GUID: <guid>  (Nazwa)`` z opcjonalnym ``*`` na
    koncu dla planu aktywnego. Wcześniejsza implementacja brala tekst **po**
    pierwszym nawiasie zamykajacym, czyli zwracala pusty napis albo ``*``,
    przez co porownywanie nazw kopii planu nigdy nie dzialalo.
    """

    match = _NAME_RE.search(line.strip())
    return match.group(1).strip() if match else ""


@dataclass(frozen=True)
class Scheme:
    """Plan zasilania."""

    guid: str
    name: str
    active: bool = False


def list_schemes() -> list[Scheme]:
    """Zwraca plany zasilania (GUID + nazwa + czy aktywny).

    Nazwy sa zlokalizowane, ale GUID-y nie - dlatego cala logika dziala
    na GUID-ach, a nazwy sluza tylko do wyswietlenia.
    """

    result = sx.run(["powercfg", "/list"], timeout=30, label="powercfg /list")
    schemes: list[Scheme] = []
    for line in result.stdout.splitlines():
        match = _GUID_RE.search(line)
        if not match:
            continue
        guid = match.group(1).lower()
        schemes.append(Scheme(guid=guid, name=_scheme_name(line), active=line.rstrip().endswith("*")))
    return schemes


def active_scheme() -> Scheme | None:
    result = sx.run(["powercfg", "/getactivescheme"], timeout=30, label="powercfg /getactivescheme")
    match = _GUID_RE.search(result.stdout)
    if not match:
        return None
    guid = match.group(1).lower()
    line = next((ln for ln in result.stdout.splitlines() if guid.lower() in ln.lower()), result.stdout)
    return Scheme(guid=guid, name=_scheme_name(line), active=True)


def is_ultimate_active() -> bool:
    """Czy aktywny jest plan Najwyzsza wydajnosc (dowolna jego kopia).

    Oryginal porownywal tylko GUID szablonu, wiec nie wykrywal wlasnych kopii
    utworzonych przez ``-duplicatescheme``.
    """

    current = active_scheme()
    if current is None:
        return False
    if current.guid == ULTIMATE_TEMPLATE:
        return True
    # Kopia szablonu ma inny GUID, ale ta sama (zlokalizowana) nazwe.
    for scheme in list_schemes():
        if scheme.guid == ULTIMATE_TEMPLATE and scheme.name and current.name == scheme.name:
            return True
    return False


def remember_current_scheme() -> Scheme | None:
    """Zapamietuje biezacy plan, zeby moc do niego wrocic."""

    return active_scheme()


def activate(guid: str) -> sx.Result:
    if not _GUID_RE.fullmatch(guid or ""):
        return sx.Result(False, guid, error=i18n.t("nieprawidłowy GUID planu: {guid}", guid=repr(guid)))
    return sx.run(["powercfg", "/setactive", guid], timeout=30, label=f"aktywacja planu {guid}")


def activate_balanced() -> sx.Result:
    """Wroc do planu Zrownowazony (bezpieczne domyslne ustawienie Windows)."""

    return activate(BALANCED)


def create_ultimate() -> tuple[sx.Result, str]:
    """Tworzy plan Najwyzsza wydajnosc i zwraca ``(result, guid_nowej_kopii)``.

    GUID jest pobierany z wyjscia ``-duplicatescheme`` - to jest poprawka
    glownego bledu oryginału.
    """

    result = sx.run(
        ["powercfg", "-duplicatescheme", ULTIMATE_TEMPLATE],
        timeout=30,
        label="tworzenie planu najwyższej wydajności",
    )
    match = _GUID_RE.search(result.stdout)
    if not match:
        return (
            sx.Result(
                False,
                result.command,
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.message,
                error=i18n.t(
                    "system nie udostępnia planu najwyższej wydajności "
                    "(wymagany Windows 10 1803+ / Windows 11)"
                ),
            ),
            "",
        )
    return result, match.group(1).lower()


def enable_ultimate_performance() -> sx.Result:
    """Aktywuje plan najwyzszej wydajnosci (tworzac go, gdy nie istnieje)."""

    schemes = list_schemes()
    current = active_scheme()

    if current is not None and current.guid == ULTIMATE_TEMPLATE:
        return sx.Result(True, i18n.t("plan najwyższej wydajności"), stdout=i18n.t("już aktywny ({name})", name=current.name))
    if current is not None and is_ultimate_active():
        return sx.Result(True, i18n.t("plan najwyższej wydajności"), stdout=i18n.t("już aktywny ({name})", name=current.name))

    # Szablon juz jest na liscie - aktywujemy go bez tworzenia duplikatu.
    if any(scheme.guid == ULTIMATE_TEMPLATE for scheme in schemes):
        return activate(ULTIMATE_TEMPLATE)

    created, new_guid = create_ultimate()
    if not created.ok or not new_guid:
        return created
    activated = activate(new_guid)
    if not activated.ok:
        return activated
    return sx.Result(True, activated.command, stdout=i18n.t("aktywowano plan {guid}", guid=new_guid))


def disable_ultimate_performance() -> sx.Result:
    """Wylacza plan najwyzszej wydajnosci i usuwa jego kopie utworzone przez aplikacje."""

    result = activate(BALANCED)
    if not result.ok:
        # Gdy plan Zrownowazony zostal usuniety, probujemy Wysoka wydajnosc.
        result = activate(HIGH_PERFORMANCE)
        if not result.ok:
            return result

    removed = 0
    for scheme in list_schemes():  # jedno czytanie - po aktywacji planu docelowego
        if scheme.guid == ULTIMATE_TEMPLATE:
            continue
        if scheme.active:
            continue
        # Usuwamy tylko kopie planu najwyzszej wydajnosci, nie inne plany uzytkownika.
        if scheme.name and _looks_like_ultimate(scheme.name):
            delete = sx.run(["powercfg", "/delete", scheme.guid], timeout=30, label=f"usuwanie planu {scheme.guid}")
            if delete.ok:
                removed += 1
    text = i18n.t("przywrócono plan zrównoważony")
    if removed:
        text += " " + i18n.t(", usunięto {removed} zbędnych kopii planu", removed=removed)
    return sx.Result(True, i18n.t("plany zasilania"), stdout=text)


def _looks_like_ultimate(name: str) -> bool:
    """Rozpoznaje lokalne nazwy planu Ultimate Performance."""

    markers = (
        "ultimate performance",
        "najwyższa wydajność",
        "najwyzsza wydajnosc",
        "excellent performance",
    )
    lowered = name.strip().lower()
    return any(marker in lowered for marker in markers)


def set_processor_minimum(minimum_percent: int = 5) -> sx.Result:
    """Ustawia minimalny stan procesora (zmniejsza zuzycie energii w spoczynku)."""

    value = max(0, min(100, int(minimum_percent)))
    return sx.run(
        ["powercfg", "/setacvalueindex", "scheme_current", "sub_processor", "PROCTHROTTLEMIN", str(value)],
        timeout=30,
        label=f"minimalny stan procesora {value}%",
    )


def set_processor_maximum(maximum_percent: int = 99) -> sx.Result:
    """Ustawia maksymalny stan procesora.

    99% wylacza tryb turbo w sposob odwracalny - obniza temperature i hałas
    wentylatora kosztem szczytowej wydajnosci. Opcja swiadomie oznaczona
    jako ryzykowna w katalogu.
    """

    value = max(1, min(100, int(maximum_percent)))
    return sx.run(
        ["powercfg", "/setacvalueindex", "scheme_current", "sub_processor", "PROCTHROTTLEMAX", str(value)],
        timeout=30,
        label=f"maksymalny stan procesora {value}%",
    )


def processor_limits() -> tuple[int | None, int | None]:
    """Zwraca ``(minimum, maksimum)`` stanu procesora w procentach albo ``None``."""

    result = sx.run(
        ["powercfg", "/query", "scheme_current", "sub_processor"],
        timeout=30,
        label="odczyt limitów procesora",
    )
    minimum: int | None = None
    maximum: int | None = None
    current_alias = ""
    for line in result.stdout.splitlines():
        lowered = line.strip().lower()
        if "alias:" in lowered:
            current_alias = lowered.split("alias:")[-1].strip()
        if "current ac power setting index" in lowered:
            match = re.search(r"0x([0-9a-fA-F]+)", lowered)
            if match:
                value = int(match.group(1), 16)
                if current_alias == "procthrottlemin":
                    minimum = value
                elif current_alias == "procthrottlemax":  # powercfg drukuje alias "PROCTHROTTLEMAX"
                    maximum = value
    return minimum, maximum


def disable_sleep_on_ac(minutes: int = 0) -> sx.Result:
    """Ustawia usypianie/hibernacje na nigdy (0 minut) przy zasilaniu sieciowym."""

    value = max(0, int(minutes))
    commands = [
        ["powercfg", "/change", "standby-timeout-ac", str(value)],
        ["powercfg", "/change", "hibernate-timeout-ac", str(value)],
        ["powercfg", "/change", "monitor-timeout-ac", "10"],
    ]
    results = [sx.run(cmd, timeout=30, label="powercfg /change") for cmd in commands]
    failed = next((r for r in results if not r.ok), None)
    return failed or sx.Result(
        True, i18n.t("zasilanie AC"), stdout=i18n.t("ustawiono brak usypiania przy zasilaniu sieciowym")
    )


def disable_hibernation() -> sx.Result:
    """Wylacza hibernacje (zwalnia plik ``hiberfil.sys`` zajmujacy GB na dysku systemowym)."""

    return sx.run(["powercfg", "/hibernate", "off"], timeout=60, label="wyłączenie hibernacji")


def enable_hibernation() -> sx.Result:
    return sx.run(["powercfg", "/hibernate", "on"], timeout=60, label="włączenie hibernacji")


def disable_fast_startup() -> sx.Result:
    """Wylacza szybkie uruchamianie.

    Szybkie uruchamianie zapisuje jadro systemu do pliku hibernacji, przez co
    czesc zmian (sterowniki, uslugi, DNS) nie jest stosowana do zwyklego
    restartu. Wylaczenie go sprawia, ze "Uruchom ponownie" naprawde resetuje
    system - co jest wazne dla wiarygodnosci tego narzedzia.
    """

    from . import registry

    ok = registry.write(
        registry.HKLM,
        r"SYSTEM\CurrentControlSet\Control\Session Manager\Power",
        "HiberbootEnabled",
        0,
        registry.REG_DWORD,
    )
    if not ok:
        return sx.Result(False, "HiberbootEnabled", error=i18n.t("brak uprawnień do zapisu"))
    return sx.Result(True, "HiberbootEnabled", stdout=i18n.t("szybkie uruchamianie wyłączone"))


def enable_fast_startup() -> sx.Result:
    from . import registry

    ok = registry.write(
        registry.HKLM,
        r"SYSTEM\CurrentControlSet\Control\Session Manager\Power",
        "HiberbootEnabled",
        1,
        registry.REG_DWORD,
    )
    return sx.Result(
        ok,
        "HiberbootEnabled",
        error="" if ok else i18n.t("brak uprawnień do zapisu"),
        stdout=i18n.t("szybkie uruchamianie włączone") if ok else "",
    )


def open_power_settings() -> sx.Result:
    from . import system

    return system.open_path("powercfg.cpl")
