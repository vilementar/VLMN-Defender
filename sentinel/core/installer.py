r"""Konfigurator instalatora (playbook) Project Sentinel.

Moduł opisuje instalator jako **dane**: strony wyboru (radiowe i pol wyboru),
etapy instalacji oraz sposób generowania plików konfiguracyjnych. Dzięki temu
interfejs buduje się z definicji, a dodanie opcji nie wymaga dotykania kodu UI.

Format wyjściowy jest zgodny z konwencją playbooków AME Wizard:

* ``playbook.conf`` — XML z metadanymi, wymaganiami i stronami wyboru
  (``RadioPage`` / ``CheckboxPage``),
* ``Configuration/custom.yml`` — lista akcji (``!registryValue``, ``!service``,
  ``!powerShell``, ``!run``, ``!cmd``, ``!file``, ``!appx``, ``!taskKill``,
  ``!writeStatus``) z filtrowaniem przez ``option: '<nazwa>'``.

Nazewnictwo produktu jest tu **jawnie sparametryzowane** (stałe ``BRAND_*``),
więc żaden identyfikator marki nie jest zaszyty w treści plików wyjściowych.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .. import i18n

# --------------------------------------------------------------------------- #
# Marka
# --------------------------------------------------------------------------- #

BRAND = "Project Sentinel"
BRAND_SHORT = "Sentinel"
BRAND_TOKEN = "SENTINEL"
BRAND_VERSION = "1.0.0"
BRAND_TITLE = f"{BRAND} Playbook"

# Identyfikatory techniczne (nazwy kluczy rejestru, zadań, plików, zmiennych).
# Muszą być stałe i niezależne od języka interfejsu.
REG_VENDOR = "SentinelToolkit"
REG_VENDOR_SPACED = "Sentinel Toolkit"
MOUNT_DEFAULT_USER = "Sentinel_DefaultUser"
TASK_DEFENDER_DISABLE = "Sentinel-DefenderDisable"
SCRIPT_DEFENDER_DISABLE = "Sentinel-DD.ps1"
RUNONCE_EDGE_CLEANUP = "Sentinel-EdgeCleanup"
LOG_SCRIPTS = "Sentinel-Scripts.log"
LOG_INSTALL = "Sentinel-Install.log"
LOG_SESSION = "Sentinel-Install.session"
LOG_POWERPLAN = "Sentinel-PowerPlan.log"
REG_DEFAULT_SERVICES = "sentinel-default-services.reg"
REG_EVENT_CHANNELS = "sentinel-event-channel-state.reg"
VAR_LOG = "SENTINELLOG"
VAR_DATE = "SENTINELDATE"
VAR_DEV_RESTORE = "SENTINELDEVRESTORE"
VOLUME_LABEL = BRAND_SHORT
BOOT_DESCRIPTION = f"{BRAND_SHORT}-Playbook-V{BRAND_VERSION}"
POWER_PLAN_NAME = f"{BRAND} Power Plan"
PS_PREFIX = "Sentinel"
MARKER_PREFIX = f"{BRAND_TOKEN}_Saved"
WALLPAPER_DIR = BRAND_SHORT


@dataclass(frozen=True)
class BrandMapping:
    """Para (wzorzec źródłowy → zastąpienie) używana przy przepisywaniu plików."""

    pattern: str
    replacement: str
    is_regex: bool = False
    note: str = ""


# Kolejność ma znaczenie: dłuższe i bardziej swoiste wzorce muszą być
# przetwarzane przed ogólnym ``XOS``, inaczej zostałyby pocięte.
BRAND_REPLACEMENTS: tuple[BrandMapping, ...] = (
    # --- nazwy plików i procesów ---
    BrandMapping("XOS-DD.ps1", SCRIPT_DEFENDER_DISABLE, note="skrypt startowy Defendera"),
    BrandMapping("XOS-Scripts.log", LOG_SCRIPTS),
    BrandMapping("XOS-Install.session", LOG_SESSION),
    BrandMapping("XOS-Install.log", LOG_INSTALL),
    BrandMapping("XOS-PowerPlan.log", LOG_POWERPLAN),
    BrandMapping("xos-default-services.reg", REG_DEFAULT_SERVICES),
    BrandMapping("xos-event-channel-state.reg", REG_EVENT_CHANNELS),
    # --- identyfikatory systemowe ---
    BrandMapping("XOS-DefenderDisable", TASK_DEFENDER_DISABLE, note="zadanie harmonogramu"),
    BrandMapping("XOS-EdgeCleanup", RUNONCE_EDGE_CLEANUP, note="wpis RunOnce"),
    BrandMapping("XOS-Playbook-V0.777", BOOT_DESCRIPTION, note="opis wpisu rozruchowego"),
    BrandMapping("XOS Playbook", f"{BRAND} Playbook"),
    BrandMapping("XOS installation", f"{BRAND_SHORT} installation"),
    BrandMapping("XOS power plan", f"{BRAND_SHORT} power plan"),
    BrandMapping("XOS Power Plan", POWER_PLAN_NAME),
    BrandMapping("XOS desktop tweaks", f"{BRAND_SHORT} desktop tweaks"),
    BrandMapping("XOS value", f"{BRAND_SHORT} value"),
    # --- rejestr ---
    BrandMapping(r"HKLM:\\SOFTWARE\\XOSToolkit", rf"HKLM:\\SOFTWARE\\{REG_VENDOR}", is_regex=True),
    BrandMapping("HKLM:\\SOFTWARE\\XOSToolkit", f"HKLM:\\SOFTWARE\\{REG_VENDOR}"),
    BrandMapping("SOFTWARE\\XOS Toolkit", f"SOFTWARE\\{REG_VENDOR_SPACED}"),
    BrandMapping("XOSToolkit", REG_VENDOR),
    BrandMapping("XOS_DefaultUser", MOUNT_DEFAULT_USER, note="punkt montażu gałęzi użytkownika"),
    BrandMapping("XOSDefault", f"{BRAND_TOKEN}Default"),
    BrandMapping("XOS_SavedNation", f"{MARKER_PREFIX}Nation"),
    BrandMapping("XOS_SavedGeoName", f"{MARKER_PREFIX}GeoName"),
    BrandMapping("XOS_SavedDeviceRegion", f"{MARKER_PREFIX}DeviceRegion"),
    BrandMapping("XOS_Saved", f"{MARKER_PREFIX}"),
    # --- funkcje i zmienne PowerShell / batch ---
    BrandMapping("Write-XosLog", f"Write-{PS_PREFIX}Log"),
    BrandMapping("Get-XosValue", f"Get-{PS_PREFIX}Value"),
    BrandMapping("Test-XosSz", f"Test-{PS_PREFIX}Sz"),
    BrandMapping("Test-XosDw", f"Test-{PS_PREFIX}Dw"),
    BrandMapping("Add-XosDelete", f"Add-{PS_PREFIX}Delete"),
    BrandMapping("%XOSDEVRESTORE%", f"%{VAR_DEV_RESTORE}%"),
    BrandMapping("XOSDEVRESTORE", VAR_DEV_RESTORE),
    BrandMapping("%XOSDATE%", f"%{VAR_DATE}%"),
    BrandMapping("XOSDATE", VAR_DATE),
    BrandMapping("%XOSLOG%", f"%{VAR_LOG}%"),
    BrandMapping("XOSLOG", VAR_LOG),
    # --- ścieżki i etykiety ---
    BrandMapping("Web\\Wallpaper\\XOS", f"Web\\Wallpaper\\{WALLPAPER_DIR}"),
    BrandMapping("Wallpaper\\XOS\\", f"Wallpaper\\{WALLPAPER_DIR}\\"),
    BrandMapping("label %SystemDrive% XOS", f"label %SystemDrive% {VOLUME_LABEL}"),
    # Wartość wpisywana do OEMInformation (widoczna we właściwościach systemu).
    # Musi być mapowana jawnie, bo to pojedyncze słowo w cudzysłowie.
    BrandMapping("data: 'XOS'", f"data: '{BRAND_SHORT}'"),
    # --- linki i autorstwo ---
    BrandMapping("https://discord.gg/XTYEjZNPgX", "", note="link społeczności starego projektu"),
    BrandMapping("discord.gg/XTYEjZNPgX", "", note="link społeczności starego projektu"),
    BrandMapping("dsc.gg/xos", "", note="link starego projektu"),
    BrandMapping("Created by imribiy", ""),
    BrandMapping("imribiy", ""),
)

# --------------------------------------------------------------------------- #
# Nazwy własne w skryptach pomocniczych
# --------------------------------------------------------------------------- #
#
# Stara marka pojawia się w skryptach nie tylko jako napis informacyjny, ale
# też jako **wartość porównywana w logice**. Podstawienie pustego łańcucha
# zamiast nazwy psuło działanie:
#
# ``ApplyPowerPlan.bat`` ustawia ``FriendlyName`` planu zasilania, a potem
# weryfikuje zapis przez ``reg query ... | findstr /i "<marka>"``. Po
# usunięciu marki zostawało ``findstr /i ""``, które dopasowuje **każdy** wiersz
# — kontrola zawsze zwracała sukces, nawet gdy zapis się nie udał. Dodatkowo
# ``Description`` planu stawał się pusty, a nazwa miała wiodącą spację.
#
# Dlatego te wystąpienia są zastępowane konkretną nazwą marki, a nie czyszczone.
_NAMED_REPLACEMENTS: tuple[BrandMapping, ...] = (
    BrandMapping('"imribiy Power Plan"', f'"{BRAND_SHORT} Power Plan"'),
    BrandMapping('findstr /i "imribiy"', f'findstr /i "{BRAND_SHORT}"'),
    BrandMapping('"dsc.gg/xos"', f'"{BRAND} — playbook konfiguracyjny"'),
    BrandMapping("Created by imribiy", f"Created by {BRAND}"),
)

# --------------------------------------------------------------------------- #
# Mapowania wymagajace spojnosci miedzy plikami
# --------------------------------------------------------------------------- #
#
# Ponizsze wzorce musza byc stosowane jednoczesnie w ``custom.yml`` i w
# skryptach pomocniczych, bo jedne zapisuja wartosc, a drugie ja porownuja:
#
# * ``custom.yml`` ustawia ``OEMInformation.Manufacturer`` na nazwe marki,
#   a ``RemoveEdge.ps1`` sprawdza ``-eq '<marka>'``, zeby rozpoznac
#   istniejaca instalacje i **zachowac** srodowisko WebView2. Rozjazd tych
#   dwoch wartosci sprawilby, ze runtime jest usuwany mimo wcześniejszej
#   instalacji, co psuje aplikacje zalezne od WebView2.
#
_CRITICAL_REPLACEMENTS: tuple[BrandMapping, ...] = (
    BrandMapping("-eq 'XOS'", f"-eq '{BRAND_SHORT}'", note="RemoveEdge.ps1: rozpoznanie instalacji"),
    # Przestrzen nazw typu C# dodawanego przez Add-Type w SetWallpaper.ps1.
    # Wszystkie trzy wystapienia musza byc zmienione razem, inaczej typ nie
    # zostanie odnaleziony i tapeta nie zostanie ustawiona.
    BrandMapping("'XOS.WallpaperHelper'", f"'{BRAND_SHORT}.WallpaperHelper'"),
    BrandMapping("[XOS.WallpaperHelper]", f"[{BRAND_SHORT}.WallpaperHelper]"),
    BrandMapping("namespace XOS {", f"namespace {BRAND_SHORT} {{"),
    # Tokeny plikow tymczasowych i nazwy pomocnicze.
    BrandMapping("'XOS-TI-'", f"'{BRAND_TOKEN}-TI-'"),
    BrandMapping("'XOS-Region-'", f"'{BRAND_TOKEN}-Region-'"),
    BrandMapping("'.xos-tmp'", f"'.{BRAND_SHORT.lower()}-tmp'"),
    BrandMapping("xos-device-power-restore.bat", f"{BRAND_SHORT.lower()}-device-power-restore.bat"),
)

# Awaryjne wzorce wyłapujące pojedyncze słowa marki, których nie obejmują
# jawne mapowania. Stosowane na końcu, z granicami słowa, żeby nie ciąć
# przypadkowych podłańcuchów (np. nazw własnych bibliotek).
FALLBACK_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bXOSToolkit\b", REG_VENDOR),
    (r"\bXOS\b", BRAND_SHORT),
    (r"\bXos\b", BRAND_SHORT),
    (r"\bxos\b", BRAND_SHORT.lower()),
)


def apply_brand_replacements(text: str) -> tuple[str, list[str]]:
    """Przepisuje tekst zgodnie z tabelami mapowań marki.

    Zwraca ``(nowy_tekst, lista_zastosowanych_mapowan)`` — lista służy do
    raportowania, co faktycznie zostało zmienione w danym pliku.

    Kolejność ma znaczenie: najpierw mapowania jawne (dłuższe i bardziej
    swoiste, np. ``XOS-DD.ps1``), potem mapowania krytyczne dla
    spójności między plikami, na końcu wzorce awaryjne z granicami słowa.
    Dzięki temu ogólny wzorzec ``XOS`` nie pociąłby nazw złożonych.
    """

    zastosowane: list[str] = []
    wynik = text
    # ``_NAMED_REPLACEMENTS`` musi być zastosowane przed ogólnym czyszczeniem
    # ``imribiy`` — inaczej wzorce typu ``findstr /i "imribiy"`` straciłyby
    # człon, który ma zostać zastąpiony nazwą marki.
    for mapping in (*_NAMED_REPLACEMENTS, *BRAND_REPLACEMENTS, *_CRITICAL_REPLACEMENTS):
        if mapping.is_regex:
            nowy, ile = re.subn(mapping.pattern, mapping.replacement, wynik)
        else:
            ile = wynik.count(mapping.pattern)
            nowy = wynik.replace(mapping.pattern, mapping.replacement)
        if ile:
            wynik = nowy
            zastosowane.append(f"{mapping.pattern} → {mapping.replacement!r} ({ile}×)")

    for wzorzec, zastapienie in FALLBACK_PATTERNS:
        wynik, ile = re.subn(wzorzec, zastapienie, wynik)
        if ile:
            zastosowane.append(f"{wzorzec} → {zastapienie!r} ({ile}×)")

    return wynik, zastosowane


def find_brand_remnants(text: str) -> list[str]:
    """Zwraca wiersze, w których zostały ślady starej marki.

    Używane przez testy i audyt — po rebrandzie lista musi być pusta.
    Wzorzec celowo nie łapie atrybucji licencyjnych bibliotek trzecich
    (MinSudo/NanaRun, LeanAndMean/AveAo), bo ich usunięcie łamałoby licencję MIT.
    """

    wzorzec = re.compile(
        r"XOS|Xos|xos|imribiy|XTYEjZNPgX|dsc\.gg",
    )
    trafione = []
    for numer, linia in enumerate(text.splitlines(), 1):
        if wzorzec.search(linia):
            trafione.append(f"{numer}: {linia.strip()[:120]}")
    return trafione


# --------------------------------------------------------------------------- #
# Opcje instalatora
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class InstallerToggle:
    """Jeden przełącznik (kwadracik) konfiguratora instalatora.

    Model jest **jednokierunkowy**: przełącznik opisuje działanie, które
    nastąpi po zaznaczeniu. To celowa zmiana względem wcześniejszych par radiowych
    („Wyłącz Defendera" / „Zachowaj Defendera") — użytkownik widzi jeden
    kwadracik, tak jak przy pozostałych opcjach.

    * ``option_on``  — nazwa opcji playbooka stosowanej po **zaznaczeniu**,
    * ``option_off`` — nazwa opcji stosowanej po **odznaczeniu** (tylko strony
      z decyzją wzajemnie wykluczającą, np. Defender, gdzie playbook ma osobne
      akcje dla stanu „zachowaj"). Puste, gdy odznaczenie po prostu nic nie robi.

    Dzięki temu interfejs jest jednolity, a generowany ``playbook.conf`` nadal
    zawiera poprawne ``RadioPage`` dla decyzji wzajemnie wykluczających.
    """

    name: str
    title_pl: str
    title_en: str
    description_pl: str = ""
    description_en: str = ""
    default: bool = False
    risky: bool = False
    risk_pl: str = ""
    risk_en: str = ""
    requires_restart: bool = False
    action_count: int = 0
    option_on: str = ""
    option_off: str = ""
    title_off_pl: str = ""
    title_off_en: str = ""

    @property
    def loc_title(self) -> str:
        """Tytuł w aktywnym języku (dane EN są w modelu, nie w tabeli MESSAGE_EN)."""

        return self.title_pl if i18n.lang() == i18n.PL else self.title_en

    @property
    def loc_description(self) -> str:
        return self.description_pl if i18n.lang() == i18n.PL else self.description_en

    @property
    def loc_risk_note(self) -> str:
        if not self.risky:
            return ""
        return self.risk_pl if i18n.lang() == i18n.PL else self.risk_en

    @property
    def loc_title_off(self) -> str:
        """Tytuł opcji dla stanu odznaczonego (używany w ``RadioPage``).

        Kreator AME wymaga podania obu wariantów decyzji, więc gdy przełącznik
        ma ``option_off``, potrzebuje też jego opisu. Dla stron z polami wyboru
        pole pozostaje puste.
        """

        if i18n.lang() == i18n.PL:
            return self.title_off_pl
        return self.title_off_en or self.title_off_pl

    def option_for(self, checked: bool) -> str:
        """Nazwa opcji playbooka dla danego stanu przełącznika."""

        return self.option_on if checked else self.option_off


@dataclass(frozen=True)
class InstallerPage:
    """Strona konfiguratora — grupa przełączników.

    ``kind`` opisuje **format eksportu**, nie wygląd interfejsu:

    * ``radio``    — jedna decyzja wzajemnie wykluczająca (dokładnie jeden
      przełącznik z wypełnionymi ``option_on`` i ``option_off``); eksportowana
      jako ``RadioPage``, bo kreator AME wymaga wskazania opcji domyślnej,
    * ``checkbox`` — przełączniki niezależne; eksportowane jako ``CheckboxPage``.

    W interfejsie oba rodzaje są rysowane identycznie — jako kwadraciki.
    """

    id: str
    kind: str  # "radio" | "checkbox"
    title_pl: str
    title_en: str
    description_pl: str
    description_en: str
    toggles: tuple[InstallerToggle, ...]
    required: bool = False

    @property
    def loc_title(self) -> str:
        return self.title_pl if i18n.lang() == i18n.PL else self.title_en

    @property
    def loc_description(self) -> str:
        return self.description_pl if i18n.lang() == i18n.PL else self.description_en

    def toggle(self, name: str) -> InstallerToggle | None:
        return next((t for t in self.toggles if t.name == name), None)

    @property
    def choices(self) -> tuple["InstallerChoice", ...]:
        """Opcje w formacie zgodnym z ``playbook.conf``.

        Strony radiowe eksportują **dwa** warianty (``option_on`` i
        ``option_off``), więc właściwość zwraca je jako osobne pozycje. Dzięki
        temu kod eksportu i testy zgodności mogą porównywać nazwy opcji wprost
        z XML, bez znajomości wewnętrznego modelu przełączników.
        """

        choices: list[InstallerChoice] = []
        for toggle in self.toggles:
            if not toggle.option_on:
                continue
            choices.append(
                InstallerChoice(
                    name=toggle.option_on,
                    toggle=toggle,
                    checked_by_default=bool(toggle.default),
                    is_off_variant=False,
                )
            )
            if self.kind == "radio" and toggle.option_off:
                choices.append(
                    InstallerChoice(
                        name=toggle.option_off,
                        toggle=toggle,
                        checked_by_default=not bool(toggle.default),
                        is_off_variant=True,
                    )
                )
        return tuple(choices)


@dataclass(frozen=True)
class InstallerChoice:
    """Jedna opcja playbooka (wariant ``option_on`` albo ``option_off``).

    Model przełączników jest wygodny w interfejsie, ale plik ``playbook.conf``
    operuje **nazwami opcji**. Ta klasa jest pomostem: pozwala walidować,
    podsumowywać i eksportować wybór bez duplikowania logiki w UI.
    """

    name: str
    toggle: InstallerToggle
    checked_by_default: bool = False
    is_off_variant: bool = False

    @property
    def default(self) -> bool:
        return self.checked_by_default

    @property
    def risky(self) -> bool:
        # Wariant ``option_off`` (np. ``enable-defender``) przywraca ochronę,
        # więc nie dziedziczy ostrzeżenia wariantu ryzykownego.
        return bool(self.toggle.risky and not self.is_off_variant)

    @property
    def risk_pl(self) -> str:
        return self.toggle.risk_pl if self.risky else ""

    @property
    def risk_en(self) -> str:
        return self.toggle.risk_en if self.risky else ""

    @property
    def requires_restart(self) -> bool:
        return bool(self.toggle.requires_restart and not self.is_off_variant)

    @property
    def action_count(self) -> int:
        # Wariant ``option_off`` (np. ``enable-defender``) oznacza „zostaw
        # domyślne", więc nie wnosi akcji do playbooka.
        return 0 if self.is_off_variant else self.toggle.action_count

    @property
    def title_pl(self) -> str:
        if self.is_off_variant:
            return self.toggle.title_off_pl or self.toggle.title_pl
        return self.toggle.title_pl

    @property
    def title_en(self) -> str:
        if self.is_off_variant:
            return self.toggle.title_off_en or self.toggle.title_en
        return self.toggle.title_en

    @property
    def description_pl(self) -> str:
        return self.toggle.description_pl or self.title_pl

    @property
    def description_en(self) -> str:
        return self.toggle.description_en or self.title_en


# --------------------------------------------------------------------------- #
# Strony konfiguratora
# --------------------------------------------------------------------------- #
#
# Wszystkie decyzje są przełącznikami jednokierunkowymi. Strony ``radio`` mają
# jeden przełącznik i dodatkowo wskazują opcję dla stanu odznaczonego, bo
# playbook ma dla niej własne akcje (np. „zachowaj Defendera" ustawia polityki
# raportowania). Strony ``checkbox`` pozwalają zaznaczyć dowolny podzestaw.
#
# Opcje ryzykowne są oznaczone i opisane — instalator działa na żywym systemie,
# więc użytkownik musi wiedzieć, co traci.

PAGES: tuple[InstallerPage, ...] = (
    InstallerPage(
        id="defender",
        kind="radio",
        title_pl="Microsoft Defender",
        title_en="Microsoft Defender",
        description_pl=(
            "Wyłączenie Defendera zwalnia zasoby procesora i dysku, ale pozbawia system "
            "ochrony antywirusowej. Da się je cofnąć przyciskiem „Przywróć stan sprzed "
            "modyfikacji” w zakładce INSTALACJA."
        ),
        description_en=(
            "Disabling Defender frees CPU and disk resources but leaves the system without "
            "antivirus protection. It can be reverted with the “Restore pre-modification state” "
            "button on the INSTALLATION tab."
        ),
        required=True,
        toggles=(
            InstallerToggle(
                name="disable_defender",
                title_pl="Wyłącz Microsoft Defender",
                title_en="Disable Microsoft Defender",
                description_pl=(
                    "Zatrzymuje usługi WinDefend, WdFilter, WdBoot, WdNisDrv, WdNisSvc i MDCoreSvc, "
                    "wyłącza Ochronę przed modyfikacją i tworzy zadanie przy starcie pilnujące tego stanu."
                ),
                description_en=(
                    "Stops the WinDefend, WdFilter, WdBoot, WdNisDrv, WdNisSvc and MDCoreSvc services, "
                    "disables Tamper Protection and creates a startup task that keeps this state."
                ),
                default=True,
                risky=True,
                risk_pl=(
                    "System pozostaje bez ochrony antywirusowej. Zalecane tylko na maszynie "
                    "do gier bez dostępu do poufnych danych i z innym rozwiązaniem zabezpieczającym."
                ),
                risk_en=(
                    "The system is left without antivirus protection. Recommended only for a gaming "
                    "machine with no sensitive data and with a different security solution in place."
                ),
                requires_restart=True,
                action_count=88,
                option_on="disable-defender",
                option_off="enable-defender",
                title_off_pl="Zachowaj Microsoft Defender",
                title_off_en="Keep Microsoft Defender",
            ),
        ),
    ),
    InstallerPage(
        id="uac",
        kind="radio",
        title_pl="Kontrola konta użytkownika (UAC)",
        title_en="User Account Control (UAC)",
        description_pl="Monity o podwyższenie uprawnień chronią przed cichymi zmianami w systemie.",
        description_en="Elevation prompts protect against silent system changes.",
        required=True,
        toggles=(
            InstallerToggle(
                name="disable_uac",
                title_pl="Wyłącz kontrolę konta użytkownika (UAC)",
                title_en="Disable User Account Control (UAC)",
                description_pl="Usuwa monity o podwyższenie uprawnień.",
                description_en="Removes elevation prompts.",
                default=False,
                risky=True,
                risk_pl=(
                    "Może uniemożliwić logowanie kontem Microsoft i wyłączyć aplikacje ze Sklepu. "
                    "Każdy proces uruchamia się wtedy z pełnymi uprawnieniami bez ostrzeżenia."
                ),
                risk_en=(
                    "May break Microsoft account sign-in and disable Store apps. "
                    "Every process then runs with full privileges without warning."
                ),
                requires_restart=True,
                action_count=3,
                option_on="disable-uac",
                option_off="enable-uac",
                title_off_pl="Zachowaj kontrolę konta użytkownika",
                title_off_en="Keep User Account Control",
            ),
        ),
    ),
    InstallerPage(
        id="edge",
        kind="radio",
        title_pl="Microsoft Edge",
        title_en="Microsoft Edge",
        description_pl="Decyzja dotycząca przeglądarki Edge i współdzielonego środowiska WebView2.",
        description_en="Decide what to do with the Edge browser and the shared WebView2 runtime.",
        required=True,
        toggles=(
            InstallerToggle(
                name="remove_edge",
                title_pl="Usuń Microsoft Edge",
                title_en="Remove Microsoft Edge",
                description_pl=(
                    "Usuwa przeglądarkę Edge wraz ze współdzielonym środowiskiem WebView2. "
                    "WebView2 można w razie potrzeby zainstalować ponownie ze strony Microsoftu."
                ),
                description_en=(
                    "Removes the Edge browser together with the shared WebView2 runtime. "
                    "WebView2 can be reinstalled from Microsoft's website if needed."
                ),
                default=True,
                risky=True,
                risk_pl=(
                    "Część aplikacji (Office, komunikatory, launchery gier) używa WebView2 do "
                    "wyświetlania treści — po usunięciu mogą wymagać jego ponownej instalacji."
                ),
                risk_en=(
                    "Some applications (Office, messengers, game launchers) use WebView2 to render "
                    "content — after removal they may require reinstalling it."
                ),
                action_count=98,
                option_on="remove-edge",
                option_off="keep-edge",
                title_off_pl="Zachowaj Microsoft Edge",
                title_off_en="Keep Microsoft Edge",
            ),
        ),
    ),
    InstallerPage(
        id="printing",
        kind="radio",
        title_pl="Drukowanie",
        title_en="Printing",
        description_pl="Usługa bufora wydruku była wektorem ataków PrintNightmare.",
        description_en="The print spooler service was the vector for the PrintNightmare attacks.",
        required=True,
        toggles=(
            InstallerToggle(
                name="disable_printing",
                title_pl="Wyłącz drukowanie",
                title_en="Disable printing",
                description_pl=(
                    "Wyłącza bufor wydruku, powiązane usługi, zadania harmonogramu i składniki "
                    "drukowania. Można je przywrócić w Ustawieniach Windows (Drukarki i skanery) "
                    "lub przyciskiem „Przywróć stan sprzed modyfikacji”."
                ),
                description_en=(
                    "Disables Print Spooler, related services, scheduled tasks and printing Windows "
                    "features. Can be re-enabled in Windows Settings (Printers & scanners) or with "
                    "the “Restore pre-modification state” button."
                ),
                default=True,
                risky=True,
                risk_pl="Drukowanie (także do PDF z części programów) przestanie działać.",
                risk_en="Printing (including printing to PDF from some programs) will stop working.",
                action_count=9,
                option_on="disable-printing",
                option_off="keep-printing",
                title_off_pl="Zachowaj drukowanie",
                title_off_en="Keep printing",
            ),
        ),
    ),
    InstallerPage(
        id="cleanup",
        kind="checkbox",
        title_pl="Porządki systemowe",
        title_en="System cleanup",
        description_pl="Wybierz, które elementy systemu usunąć lub wyczyścić.",
        description_en="Choose which system components to remove or clean up.",
        required=True,
        toggles=(
            InstallerToggle(
                name="cleanup_taskbar",
                title_pl="Wyczyść pasek zadań i menu Start",
                title_en="Clean up the taskbar and Start menu",
                description_pl="Usuwa przypięte skróty promocyjne, widżety i sugestie z paska zadań oraz menu Start.",
                description_en="Removes promotional pinned shortcuts, widgets and suggestions from the taskbar and Start menu.",
                default=True,
                action_count=7,
                option_on="cleanup-taskbar",
            ),
            InstallerToggle(
                name="remove_onedrive",
                title_pl="Usuń OneDrive",
                title_en="Remove OneDrive",
                description_pl="Odinstalowuje OneDrive, usuwa jego wpisy w Eksploratorze i powiązane zadania.",
                description_en="Uninstalls OneDrive, removes its Explorer entries and related tasks.",
                default=True,
                action_count=9,
                option_on="remove-onedrive",
            ),
            InstallerToggle(
                name="remove_teams",
                title_pl="Usuń Microsoft Teams",
                title_en="Remove Microsoft Teams",
                description_pl="Odinstalowuje Teams dla użytkowników domowych i usuwa jego integrację z paskiem zadań.",
                description_en="Uninstalls Teams for home users and removes its taskbar integration.",
                default=True,
                action_count=4,
                option_on="remove-teams",
            ),
            InstallerToggle(
                name="remove_wsl",
                title_pl="Usuń WSL (podsystem Linux)",
                title_en="Remove WSL (Windows Subsystem for Linux)",
                description_pl="Wyłącza składnik WSL i usuwa powiązane pakiety.",
                description_en="Disables the WSL component and removes related packages.",
                risky=True,
                risk_pl="Jeśli używasz Dockera, WSL2 albo dystrybucji Linuksa — nie zaznaczaj tej opcji.",
                risk_en="If you use Docker, WSL2 or a Linux distribution — do not select this option.",
                requires_restart=True,
                action_count=7,
                option_on="remove-wsl",
            ),
        ),
    ),
    InstallerPage(
        id="apps",
        kind="checkbox",
        title_pl="Aplikacje i funkcje AI",
        title_en="Apps and AI features",
        description_pl="Opcjonalne usunięcie aplikacji systemowych.",
        description_en="Optional removal of system applications.",
        required=True,
        toggles=(
            InstallerToggle(
                name="remove_photos",
                title_pl="Usuń aplikację Zdjęcia",
                title_en="Remove the Photos app",
                description_pl="Odinstalowuje aplikację Zdjęcia. Podgląd obrazów przejmuje domyślna przeglądarka plików.",
                description_en="Uninstalls the Photos app. Image preview falls back to the default file viewer.",
                default=True,
                action_count=5,
                option_on="remove-photos",
            ),
            InstallerToggle(
                name="remove_xbox",
                title_pl="Usuń aplikacje Xbox",
                title_en="Remove Xbox apps",
                description_pl="Odinstalowuje aplikacje Xbox, w tym nakładkę Game Bar i usługi Xbox Live.",
                description_en="Uninstalls Xbox apps, including the Game Bar overlay and Xbox Live services.",
                risky=True,
                risk_pl="Xbox Game Pass, osiągnięcia i zapisy w chmurze przestaną działać.",
                risk_en="Xbox Game Pass, achievements and cloud saves will stop working.",
                action_count=1,
                option_on="remove-xbox",
            ),
            InstallerToggle(
                name="remove_ai",
                title_pl="Usuń funkcje AI (Copilot, Recall)",
                title_en="Remove AI features (Copilot, Recall)",
                description_pl=(
                    "Usuwa Copilot, Recall i powiązane składniki oraz wyłącza ich usługi "
                    "i zadania harmonogramu."
                ),
                description_en=(
                    "Removes Copilot, Recall and related components and disables their services "
                    "and scheduled tasks."
                ),
                default=True,
                action_count=11,
                option_on="remove-ai",
            ),
        ),
    ),
)

PAGE_BY_ID: dict[str, InstallerPage] = {page.id: page for page in PAGES}


def all_choices() -> tuple[InstallerChoice, ...]:
    """Wszystkie opcje playbooka ze wszystkich stron (w tym warianty ``off``)."""

    return tuple(choice for page in PAGES for choice in page.choices)


CHOICE_BY_NAME: dict[str, InstallerChoice] = {c.name: c for c in all_choices()}


def _normalize_selection(selection: object) -> tuple[dict[str, dict[str, bool]], list[str]]:
    """Sprowadza wybór do ``{id strony: {nazwa przełącznika: bool}}``.

    Obsługiwane są **oba** formaty:

    * aktualny — słownik stanów przełączników,
    * dawny — nazwa opcji (strona radiowa) albo lista nazw (strona z polami
      wyboru). Zapisane ustawienia i starsze wywołania nadal działają, więc
      aktualizacja aplikacji nie kasuje wyboru użytkownika.

    Zwraca ``(znormalizowany_wybór, problemy)``.
    """

    problems: list[str] = []
    normalized: dict[str, dict[str, bool]] = {}
    if not isinstance(selection, dict):
        return {}, ["wybór musi być słownikiem"]

    for page in PAGES:
        raw = selection.get(page.id)
        states: dict[str, bool] = {}
        if raw is None:
            if page.required:
                problems.append(f"{page.id}: brak decyzji dla wymaganej strony")
            continue

        if isinstance(raw, dict):
            valid = {t.name for t in page.toggles}
            unknown = [name for name in raw if name not in valid]
            if unknown:
                problems.append(f"{page.id}: nieznane przełączniki {unknown}")
            states = {t.name: bool(raw.get(t.name, t.default)) for t in page.toggles}
        elif isinstance(raw, str):
            # Dawny format: nazwa wybranej opcji playbooka.
            choice = CHOICE_BY_NAME.get(raw)
            if choice is None:
                problems.append(f"{page.id}: nieznana opcja {raw!r}")
                continue
            if choice.toggle not in page.toggles:
                problems.append(f"{page.id}: opcja {raw!r} należy do innej strony")
                continue
            states = {
                t.name: (t.name == choice.toggle.name and not choice.is_off_variant)
                for t in page.toggles
            }
        elif isinstance(raw, (list, tuple, set)):
            # Dawny format: lista zaznaczonych opcji playbooka.
            wanted: set[str] = set()
            for name in raw:
                choice = CHOICE_BY_NAME.get(str(name))
                if choice is None or choice.toggle not in page.toggles:
                    problems.append(f"{page.id}: nieznana opcja {name!r}")
                    continue
                wanted.add(choice.toggle.name)
            states = {t.name: t.name in wanted for t in page.toggles}
        else:
            problems.append(f"{page.id}: nieobsługiwany format wyboru")
            continue

        normalized[page.id] = states

    return normalized, problems


# --------------------------------------------------------------------------- #
# Tapeta
# --------------------------------------------------------------------------- #
#
# Opcja zmiany tapety została **usunięta** na życzenie: system ma zachować
# oryginalną tapetę Windows. To pociąga za sobą więcej niż usunięcie strony
# konfiguratora — playbook kopiował plik tapety osobną akcją bez filtra opcji:
#
#     - !cmd: {command: 'xcopy "Windows" "%windir%" /E /I /Y', runas: trustedInstaller}
#
# Katalog ``Executables\Windows`` zawiera **wyłącznie** ten jeden obraz
# (``Web\Wallpaper\XOS\img0.jpg``), więc całe poddrzewo i ta akcja są pomijane
# przy eksporcie. Bez tego tapeta trafiałaby do ``%windir%`` niezależnie od
# wyboru użytkownika, a skrypt ``SetWallpaper.ps1`` zostałby wyeksportowany
# jako martwy kod.

WALLPAPER_OPTION = "change-wallpaper"
WALLPAPER_KEEP_OPTION = "keep-wallpaper"

#: Ścieżki względem katalogu źródłowego pomijane przy eksporcie.
EXCLUDED_EXPORT_PATHS: frozenset[str] = frozenset(
    {
        "executables/setwallpaper.ps1",
    }
)

#: Katalogi pomijane w całości (wraz z zawartością).
EXCLUDED_EXPORT_DIRS: frozenset[str] = frozenset(
    {
        "executables/windows",
    }
)


def _is_wallpaper_copy(text: str) -> bool:
    """Czy akcja kopiuje katalog tapety do ``%windir%``.

    Rozpoznaje ``xcopy "Windows" "%windir%"`` — jedyny plik w tym katalogu to
    obraz tapety, więc akcja nie ma innego skutku.
    """

    lowered = text.lower()
    return "xcopy" in lowered and '"windows"' in lowered and "%windir%" in lowered


def is_excluded_path(relative: str) -> bool:
    """Czy ścieżka względna (z katalogu źródłowego) jest pomijana przy eksporcie."""

    normalized = relative.replace("\\", "/").strip("/").lower()
    if normalized in EXCLUDED_EXPORT_PATHS:
        return True
    parts = normalized.split("/")
    for depth in range(1, len(parts) + 1):
        if "/".join(parts[:depth]) in EXCLUDED_EXPORT_DIRS:
            return True
    return False


def all_toggles() -> tuple[InstallerToggle, ...]:
    """Wszystkie przełączniki ze wszystkich stron."""

    return tuple(toggle for page in PAGES for toggle in page.toggles)


TOGGLE_BY_NAME: dict[str, InstallerToggle] = {t.name: t for t in all_toggles()}

#: Wszystkie nazwy opcji playbooka, które konfigurator może wyemitować
#: (zarówno dla stanu zaznaczonego, jak i odznaczonego).
KNOWN_OPTIONS: frozenset[str] = frozenset(
    name for toggle in all_toggles() for name in (toggle.option_on, toggle.option_off) if name
)


def default_selection() -> dict[str, dict[str, bool]]:
    """Domyślny zestaw wyborów: ``{id strony: {nazwa przełącznika: stan}}``."""

    return {
        page.id: {toggle.name: bool(toggle.default) for toggle in page.toggles}
        for page in PAGES
    }


def toggle_state(selection: dict[str, dict[str, bool]], toggle_name: str) -> bool:
    """Stan przełącznika w danym wyborze (nieznany przełącznik = odznaczony)."""

    for states in selection.values():
        if toggle_name in states:
            return bool(states[toggle_name])
    return False


def selected_option_names(selection: dict[str, dict[str, bool]]) -> list[str]:
    """Nazwy opcji playbooka wynikające z wyboru (używane przy generowaniu YAML)."""

    names: list[str] = []
    for page in PAGES:
        states = selection.get(page.id) or {}
        for toggle in page.toggles:
            option = toggle.option_for(bool(states.get(toggle.name, toggle.default)))
            if option and option not in names:
                names.append(option)
    return names


def selected_toggle_names(selection: dict[str, dict[str, bool]]) -> list[str]:
    """Nazwy zaznaczonych przełączników (do podsumowania w interfejsie)."""

    names: list[str] = []
    for page in PAGES:
        states = selection.get(page.id) or {}
        for toggle in page.toggles:
            if bool(states.get(toggle.name, toggle.default)):
                names.append(toggle.name)
    return names


def risky_toggles(selection: dict[str, dict[str, bool]]) -> list[str]:
    """Nazwy zaznaczonych przełączników oznaczonych jako ryzykowne."""

    return [
        toggle.name
        for toggle in all_toggles()
        if toggle.risky and toggle_state(selection, toggle.name)
    ]


def restart_toggles(selection: dict[str, dict[str, bool]]) -> list[str]:
    """Nazwy zaznaczonych przełączników wymagających ponownego uruchomienia."""

    return [
        toggle.name
        for toggle in all_toggles()
        if toggle.requires_restart and toggle_state(selection, toggle.name)
    ]


def validate_selection(selection: dict[str, dict[str, bool]]) -> list[str]:
    """Zwraca listę problemów z wyborem (pusta = poprawny)."""

    _, problems = _normalize_selection(selection)
    return problems


def selection_summary(selection: dict[str, dict[str, bool]]) -> dict[str, object]:
    """Zestawienie wyboru do pokazania w interfejsie przed uruchomieniem."""

    normalized, problems = _normalize_selection(selection)
    options = selected_option_names(normalized)
    checked = selected_toggle_names(normalized)
    # ``names`` to nazwy opcji playbooka (tak jak w ``playbook.conf``), bo na
    # nich opiera się eksport i podsumowanie akcji. Nazwy przełączników są
    # osobno w ``toggle_names`` - interfejs rysuje właśnie je.
    risky = [
        choice.name
        for choice in all_choices()
        if choice.risky and toggle_state(normalized, choice.toggle.name)
    ]
    restart = [
        choice.name
        for choice in all_choices()
        if choice.requires_restart and toggle_state(normalized, choice.toggle.name)
    ]
    return {
        "toggles": len(checked),
        "toggle_names": checked,
        "options": len(options),
        "names": options,
        "option_names": options,
        "risky": risky,
        "restart": restart,
        "actions": sum(CHOICE_BY_NAME[name].action_count for name in options),
        "problems": problems,
    }


# --------------------------------------------------------------------------- #
# Wymagania systemowe
# --------------------------------------------------------------------------- #

# Buildy Windows obsługiwane przez instalator. Pokrywają się z zakresem
# wersji testowanych przez aplikację (Windows 10 1809 → Windows 11 24H2+).
SUPPORTED_BUILDS: tuple[str, ...] = (
    "17763",
    "18362",
    "18363",
    "19041",
    "19042",
    "19043",
    "19044",
    "19045",
    "22000",
    "22621",
    "22631",
    "26100",
    "26200",
    "26300",
)


# --------------------------------------------------------------------------- #
# Generowanie playbooka
# --------------------------------------------------------------------------- #

PLAYBOOK_CONF_HEADER = """<?xml version="1.0" encoding="utf-8"?>
<Playbook>
\t<Name>{name}</Name>
\t<Username>{name}</Username>
\t<Title>{title}</Title>
\t<ShortDescription>{short}</ShortDescription>
\t<Description>{description}</Description>
\t<Details>{description}</Details>
\t<ProgressText>{progress}</ProgressText>
\t<Version>{version}</Version>
\t<UpgradableFrom>any</UpgradableFrom>
\t<SupportedBuilds>
{builds}
\t</SupportedBuilds>
\t<Requirements>
\t\t<!-- ``DefenderToggled`` deklaruje, ze playbook sam zarzadza stanem
\t\t     Defendera (patrz strona ``defender``). Bez tej deklaracji kreator
\t\t     potrafi odmowic uruchomienia albo wymusic reczne przelaczenie. -->
\t\t<Requirement>DefenderToggled</Requirement>
\t\t<Requirement>NoAntivirus</Requirement>
\t</Requirements>
\t<Overhaul>false</Overhaul>
\t<UseKernelDriver>false</UseKernelDriver>
\t<FeaturePages>
{pages}
\t</FeaturePages>
</Playbook>
"""


def _xml_escape(text: str) -> str:
    """Escapuje tekst do atrybutu/elementu XML."""

    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def build_radio_page(page: InstallerPage, selection: dict[str, dict[str, bool]], language: str = "pl") -> str:
    """Generuje XML strony radiowej z jednej pary przełącznik/alternatywa.

    Interfejs pokazuje jeden kwadracik, ale schemat kreatora AME wymaga dla
    decyzji wzajemnie wykluczającej **dwóch** wariantów z wskazaniem
    domyślnego. Dlatego przełącznik jest tu rozwijany na ``RadioOption``
    dla stanu zaznaczonego (``option_on``) i odznaczonego (``option_off``).
    """

    toggle = page.toggles[0]
    states = selection.get(page.id) or {}
    checked = bool(states.get(toggle.name, toggle.default)) if isinstance(states, dict) else toggle.default
    wybrana = toggle.option_for(checked)
    opis = page.loc_description if i18n.lang() != "pl" else page.description_pl
    if language == "en":
        opis = page.description_en

    warianty = (
        (toggle.option_on, toggle.title_pl if language == "pl" else toggle.title_en, toggle.description_pl if language == "pl" else toggle.description_en),
        (toggle.option_off, toggle.title_off_pl if language == "pl" else toggle.title_off_en, ""),
    )

    lines = [
        f'\t\t<RadioPage DefaultOption="{wybrana}" Description="{_xml_escape(opis)}">',
        "\t\t\t<Options>",
    ]
    for nazwa, tytul, opis_opcji in warianty:
        if not nazwa:
            continue
        lines.append("\t\t\t\t<RadioOption>")
        lines.append(f"\t\t\t\t\t<Text>{_xml_escape(tytul)}</Text>")
        lines.append(f"\t\t\t\t\t<Name>{nazwa}</Name>")
        if opis_opcji:
            lines.append(f"\t\t\t\t\t<Description>{_xml_escape(opis_opcji)}</Description>")
        lines.append("\t\t\t\t</RadioOption>")
    lines.append("\t\t\t</Options>")
    lines.append("\t\t</RadioPage>")
    return "\n".join(lines)


def build_checkbox_page(page: InstallerPage, selection: dict[str, dict[str, bool]], language: str = "pl") -> str:
    """Generuje XML strony z polami wyboru, uwzględniając stan przełączników."""

    states = selection.get(page.id) or {}
    if not isinstance(states, dict):
        states = {}
    opis = page.description_pl if language == "pl" else page.description_en
    lines = [
        f'\t\t<CheckboxPage IsRequired="{str(page.required).lower()}" Description="{_xml_escape(opis)}">',
        "\t\t\t<Options>",
    ]
    for toggle in page.toggles:
        text = toggle.title_pl if language == "pl" else toggle.title_en
        checked = "true" if bool(states.get(toggle.name, toggle.default)) else "false"
        lines.append(f'\t\t\t\t<CheckboxOption IsChecked="{checked}">')
        lines.append(f"\t\t\t\t\t<Text>{_xml_escape(text)}</Text>")
        lines.append(f"\t\t\t\t\t<Name>{toggle.option_on or toggle.name}</Name>")
        # Element ``Description`` nie występuje w CheckboxOption w schemacie
        # AME Wizard, a ``Warning`` nie istnieje wcale — ostrzeżenia o ryzyku
        # pokazuje interfejs aplikacji, nie plik konfiguracyjny.
        lines.append("\t\t\t\t</CheckboxOption>")
    lines.append("\t\t\t</Options>")
    lines.append("\t\t</CheckboxPage>")
    return "\n".join(lines)


def build_playbook_conf(selection: dict[str, dict[str, bool]], language: str = "pl") -> str:
    """Generuje treść ``playbook.conf`` dla danego wyboru użytkownika."""

    normalized, problems = _normalize_selection(selection)
    if problems:
        raise ValueError("niepoprawny wybór opcji: " + "; ".join(problems))

    pages = "\n".join(
        build_radio_page(p, normalized, language)
        if p.kind == "radio"
        else build_checkbox_page(p, normalized, language)
        for p in PAGES
    )

    if language == "pl":
        short = "Konfigurator prywatności, bezpieczeństwa i wydajności"
        description = (
            f"{BRAND} to playbook skupiający się na prywatności, bezpieczeństwie "
            "i wydajności w grach dla Windows 10 i Windows 11."
        )
        progress = (
            "Trwa stosowanie konfiguracji. Playbook obsługuje szeroki zakres wersji "
            "Windows, więc pojedyncze kroki mogą zgłosić błąd. Jeśli system nie "
            "uruchomi się ponownie sam, zrób restart po zakończeniu."
        )
    else:
        short = "Privacy, security and performance configurator"
        description = (
            f"{BRAND} is a playbook focused on privacy, security and gaming "
            "performance for Windows 10 and Windows 11."
        )
        progress = (
            "The configuration is being applied. The playbook targets a wide range "
            "of Windows versions, so individual steps may report an error. If the "
            "system does not reboot itself, restart the computer when it finishes."
        )

    builds = "\n".join(f"\t\t<string>{b}</string>" for b in SUPPORTED_BUILDS)
    return PLAYBOOK_CONF_HEADER.format(
        name=BRAND_SHORT,
        title=f"{BRAND_TITLE} v{BRAND_VERSION}",
        short=_xml_escape(short),
        description=_xml_escape(description),
        progress=_xml_escape(progress),
        version=BRAND_VERSION,
        builds=builds,
        pages=pages,
    )


# --------------------------------------------------------------------------- #
# Generowanie custom.yml (lista akcji)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ActionBlock:
    """Jedna akcja playbooka wraz z tekstem źródłowym i filtrem opcji."""

    tag: str
    text: str
    options: tuple[str, ...]
    line: int
    status: str = ""

    @property
    def always(self) -> bool:
        """Czy akcja jest wykonywana niezależnie od wyboru użytkownika."""

        return not self.options

    def applies_to(self, selected: set[str]) -> bool:
        if not self.options:
            return True
        return any(o in selected for o in self.options)


_ACTION_RE = re.compile(r"^  - !(\w+):")
_OPTION_RE = re.compile(r"option:\s*'([A-Za-z0-9_-]+)'")
_STATUS_RE = re.compile(r"writeStatus:\s*\{status:\s*'([^']*)'")


def parse_actions(text: str) -> list[ActionBlock]:
    """Dzieli ``custom.yml`` na bloki akcji.

    Format pliku jest regularny: każda akcja zaczyna się od ``  - !tag:`` na
    wcięciu dwóch spacji, a jej kontynuacja (skrypty wielolinijkowe) jest
    wcięta głębiej. W treści skryptów nie występują linie zaczynające się od
    ``- ``, więc podział po tym wzorcu jest bezpieczny — potwierdzone na
    pełnym pliku (803 akcje, zero fałszywych trafień).
    """

    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if _ACTION_RE.match(line)]
    blocks: list[ActionBlock] = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        chunk = lines[start:end]
        body = "\n".join(chunk)
        # Komentarz licencyjny na końcu pliku nie należy do ostatniej akcji —
        # jest przechowywany osobno (zob. LICENSE_TRAILER).
        body = _strip_trailing_comments(body)
        tag = _ACTION_RE.match(lines[start]).group(1)
        status_match = _STATUS_RE.search(body)
        blocks.append(
            ActionBlock(
                tag=tag,
                text=body.rstrip("\n"),
                options=tuple(dict.fromkeys(_OPTION_RE.findall(body))),
                line=start + 1,
                status=status_match.group(1) if status_match else "",
            )
        )
    return blocks


LICENSE_TRAILER = (
    "# MinSudo.exe (NanaRun) by M2Team - Licensed under MIT License "
    "(https://github.com/M2Team/NanaRun)"
)

_TRAILING_COMMENT_RE = re.compile(r"\n+(#[^\n]*)\s*$")


def _strip_trailing_comments(body: str) -> str:
    """Odcina końcowy komentarz licencyjny od treści ostatniej akcji."""

    return _TRAILING_COMMENT_RE.sub("", body)


def build_custom_yml(
    source: str,
    selection: dict[str, dict[str, bool]],
    *,
    apply_branding: bool = True,
) -> tuple[str, dict[str, int]]:
    """Generuje ``custom.yml`` dla danego wyboru użytkownika.

    Zwraca ``(treść, statystyki)``. Akcje bez filtra ``option:`` są zachowywane
    zawsze; akcje z filtrem trafiają do wyniku tylko wtedy, gdy wybrano
    odpowiadającą opcję.

    Dodatkowo pomijane są akcje kopiujące tapetę (zob. :func:`_is_wallpaper_copy`)
    — opcja zmiany tapety została usunięta, więc system ma zachować własną.

    Parametr ``apply_branding`` przepisuje identyfikatory starej marki na nowe
    (zob. :data:`BRAND_REPLACEMENTS`). Wyłączenie go służy wyłącznie testom,
    które porównują wynik z oryginałem.
    """

    normalized, problems = _normalize_selection(selection)
    if problems:
        raise ValueError("niepoprawny wybór opcji: " + "; ".join(problems))

    selected = set(selected_option_names(normalized))
    blocks = parse_actions(source)

    kept: list[str] = []
    dropped_wallpaper = 0
    dropped_options = 0
    for block in blocks:
        if _is_wallpaper_copy(block.text):
            dropped_wallpaper += 1
            continue
        if WALLPAPER_OPTION in block.options and WALLPAPER_OPTION not in selected:
            dropped_options += 1
            continue
        if not block.applies_to(selected):
            dropped_options += 1
            continue
        text = block.text
        if apply_branding:
            text, _ = apply_brand_replacements(text)
        kept.append(text)

    header = _yml_header(normalized)
    body = "\n".join(kept)
    result = f"{header}\nactions:\n{body}\n\n{LICENSE_TRAILER}\n"

    stats = {
        "actions_total": len(blocks),
        "actions_kept": len(kept),
        "actions_dropped": len(blocks) - len(kept),
        "wallpaper_actions_dropped": dropped_wallpaper,
        "stages": len({b.status for b in blocks if b.status}),
    }
    return result, stats


def _yml_header(selection: dict[str, dict[str, bool]]) -> str:
    """Nagłówek YAML z komentarzem opisującym wygenerowany wybór."""

    checked = selected_toggle_names(selection)
    lines = [
        "# " + "=" * 70,
        f"# {BRAND_TITLE} v{BRAND_VERSION} — wygenerowano przez aplikację",
        "# " + "=" * 70,
        "#",
        "# Plik wygenerowany automatycznie. Nie edytuj ręcznie — zmiany zostaną",
        "# nadpisane przy ponownym zapisie konfiguracji z aplikacji.",
        "#",
        f"# Zaznaczone przełączniki ({len(checked)}):",
    ]
    for name in checked:
        toggle = TOGGLE_BY_NAME[name]
        marks = []
        if toggle.risky:
            marks.append("ryzykowne")
        if toggle.requires_restart:
            marks.append("restart")
        suffix = f" [{', '.join(marks)}]" if marks else ""
        lines.append(f"#   - {name}{suffix}")
    lines.append("#")
    lines.append(f"# Opcje playbooka ({len(selected_option_names(selection))}):")
    for option in selected_option_names(selection):
        lines.append(f"#   - {option}")
    lines.append("#")
    lines.append("# Tapeta systemowa pozostaje bez zmian (opcja usunięta).")
    lines.append("#")
    lines.append("# Akcje bez adnotacji 'option:' są wykonywane zawsze.")
    lines.append("---")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Eksport katalogu playbooka
# --------------------------------------------------------------------------- #

# Pliki tekstowe przepisywane przy eksporcie (rebrand + ewentualne poprawki).
TEXT_SUFFIXES = {".yml", ".yaml", ".conf", ".ps1", ".bat", ".cmd", ".reg", ".xml", ".txt"}

# Zmiana nazw plików/katalogów zawierających starą markę.
FILENAME_RENAMES = {
    "XOS": WALLPAPER_DIR,
}


@dataclass
class ExportReport:
    """Podsumowanie eksportu katalogu playbooka."""

    target: str = ""
    files_copied: int = 0
    files_rewritten: int = 0
    files_renamed: int = 0
    files_skipped: int = 0
    replacements: list[str] = field(default_factory=list)
    remnants: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    actions_kept: int = 0
    actions_total: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary(self) -> str:
        parts = [
            f"skopiowano {self.files_copied} plików",
            f"przepisano {self.files_rewritten}",
            f"zmieniono nazwy {self.files_renamed}",
            f"pominięto {self.files_skipped}",
            f"akcje {self.actions_kept}/{self.actions_total}",
        ]
        if self.remnants:
            parts.append(f"pozostałości marki: {len(self.remnants)}")
        if self.errors:
            parts.append(f"błędy: {len(self.errors)}")
        return ", ".join(parts)


def export_playbook(
    source_dir: str | os.PathLike[str],
    target_dir: str | os.PathLike[str],
    selection: dict[str, str | list[str]],
    *,
    language: str = "pl",
) -> ExportReport:
    """Eksportuje kompletny katalog playbooka z nową marką.

    Struktura wyjściowa:

    .. code-block:: text

        <katalog>/
          playbook.conf                  <- wygenerowany z wyboru użytkownika
          Configuration/custom.yml       <- wygenerowany, przefiltrowany
          Executables/...                <- skopiowane i przepisane

    Zasady:

    * ``custom.yml`` i ``playbook.conf`` są **generowane od nowa**, nie kopiowane,
      bo muszą odzwierciedlać wybór użytkownika,
    * pliki tekstowe (``.ps1``, ``.bat``, ``.reg``, ``.conf``) są przepisywane
      przez :func:`apply_brand_replacements` — zmieniają się w nich nazwy
      dzienników, kluczy rejestru, funkcji pomocniczych i zmiennych,
    * pliki binarne są kopiowane bez zmian (ich nazwy są zmieniane zgodnie
      z :data:`FILENAME_RENAMES`),
    * atrybucje licencyjne bibliotek trzecich (MinSudo/NanaRun, LeanAndMean)
      **pozostają** — ich usunięcie łamałoby licencję MIT,
    * po eksporcie katalog jest skanowany pod kątem pozostałości starej marki,
      a wynik trafia do :attr:`ExportReport.remnants`.
    """

    source = Path(source_dir)
    target = Path(target_dir)
    report = ExportReport(target=str(target))

    if not source.is_dir():
        report.errors.append(f"katalog źródłowy nie istnieje: {source}")
        return report

    problems = validate_selection(selection)
    if problems:
        report.errors.extend(problems)
        return report

    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        report.errors.append(f"nie udało się utworzyć katalogu docelowego: {exc}")
        return report

    # 1. playbook.conf (generowany)
    _write_text(target / "playbook.conf", build_playbook_conf(selection, language), report)

    # 2. Configuration/custom.yml (generowany z filtra opcji)
    source_yml = source / "Configuration" / "custom.yml"
    if source_yml.is_file():
        try:
            original = _read_text(source_yml)
            yml, stats = build_custom_yml(original, selection)
            config_dir = target / "Configuration"
            config_dir.mkdir(parents=True, exist_ok=True)
            _write_text(config_dir / "custom.yml", yml, report)
            report.actions_kept = stats["actions_kept"]
            report.actions_total = stats["actions_total"]
        except (OSError, ValueError) as exc:
            report.errors.append(f"generowanie custom.yml nie powiodło się: {exc}")
    else:
        report.errors.append(f"brak pliku źródłowego: {source_yml}")

    # 3. Pliki pomocnicze (Executables, zasoby)
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)

        # Pliki generowane pomijamy — zostały zapisane w krokach 1 i 2.
        if _is_generated(relative):
            continue

        # Tapeta została usunięta z konfiguratora, więc pomijamy jej katalog
        # (``Executables\Windows`` zawiera wyłącznie obraz tapety) i skrypt,
        # który ją ustawiał. Bez tego tapeta trafiałaby do ``%windir%`` przez
        # akcję ``xcopy`` niezależnie od wyboru użytkownika.
        if is_excluded_path(str(relative)):
            report.files_skipped += 1
            continue

        parts = tuple(FILENAME_RENAMES.get(p, p) for p in relative.parts)
        destination = target.joinpath(*parts)
        if parts != relative.parts:
            report.files_renamed += 1

        if path.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
            continue

        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.suffix.lower() in TEXT_SUFFIXES:
                content = _read_text(path)
                rewritten, used = apply_brand_replacements(content)
                if used:
                    report.replacements.extend(f"{relative}: {u}" for u in used)
                    report.files_rewritten += 1
                _write_bytes(destination, rewritten.encode("utf-8"), report)
            else:
                _copy_binary(path, destination, report)
        except OSError as exc:
            report.errors.append(f"{relative}: {exc}")

    report.files_copied = sum(1 for _ in target.rglob("*") if _.is_file())
    report.remnants = _scan_remnants(target)
    return report


def _is_generated(relative: Path) -> bool:
    """Czy plik jest generowany przez aplikację (nie kopiujemy oryginału)."""

    parts = tuple(p.lower() for p in relative.parts)
    return parts in (("playbook.conf",), ("configuration", "custom.yml"))


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    for encoding in ("utf-8", "cp1250", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _write_text(path: Path, text: str, report: ExportReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text(text, encoding="utf-8", newline="\r\n")
    except OSError as exc:
        report.errors.append(f"zapis {path.name}: {exc}")


def _write_bytes(path: Path, data: bytes, report: ExportReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_bytes(data)
    except OSError as exc:
        report.errors.append(f"zapis {path.name}: {exc}")


def _copy_binary(source: Path, destination: Path, report: ExportReport) -> None:
    try:
        destination.write_bytes(source.read_bytes())
    except OSError as exc:
        report.errors.append(f"kopiowanie {source.name}: {exc}")


def _scan_remnants(directory: Path) -> list[str]:
    """Skanuje wyeksportowany katalog pod kątem pozostałości starej marki.

    Atrybucje licencyjne bibliotek trzecich są pomijane — muszą pozostać.
    """

    remnants: list[str] = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = _read_text(path)
        except OSError:
            continue
        for hit in find_brand_remnants(text):
            if any(marker in hit for marker in ("MinSudo", "M2Team", "NanaRun", "AveAo", "LeanAndMean")):
                continue
            remnants.append(f"{path.name}: {hit}")
        if path.name.lower().startswith("xos") or "xos" in path.name.lower():
            remnants.append(f"nazwa pliku: {path.name}")
    return remnants
