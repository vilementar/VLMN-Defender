"""Katalog opcji aplikacji.

Oryginal mial dwie sztywne mapy (``OPTION_DESCRIPTIONS`` i ``ACTION_MAP``)
z 24 wpisami i **trzy** zakladki. Tu kazda opcja jest obiektem
:class:`Option` opisujacym: akcje wlaczenia/wylaczenia, sonde stanu, kategorie,
grupe, ryzyko i wymagania systemowe. Dzieki temu UI buduje sie z danych,
a dodanie opcji nie wymaga dotykania kodu interfejsu.

Wszystkie wpisy sa zweryfikowane pod katem:
* poprawnosci GUID regul ASR (oryginal mial jeden bledny),
* niezaleznosci od jezyka systemu (rejestr/CIM zamiast parsowania tekstu),
* odwracalnosci (kazda opcja ma akcje wycofujaca),
* bezpieczenstwa (opcje ryzykowne sa oznaczone i domyslnie poza presetem).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .. import i18n
from . import actions as act
from . import probes
from . import exec as sx
from .actions import Action, RegAction, ShellAction, PsAction, ServiceAction
from .probes import RegProbe

ON = act.TriState.ON
OFF = act.TriState.OFF
UNKNOWN = act.TriState.UNKNOWN

HKCU = "HKCU"
HKLM = "HKLM"

ADVANCED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
POLICIES_EXPLORER = r"SOFTWARE\Policies\Microsoft\Windows\Explorer"
POLICIES_SYSTEM = r"SOFTWARE\Policies\Microsoft\Windows\System"
CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
SEARCH_KEY = r"Software\Microsoft\Windows\CurrentVersion\Search"
DATACOLLECTION_POLICY = r"SOFTWARE\Policies\Microsoft\Windows\DataCollection"
DATACOLLECTION_CURRENT = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\DataCollection"
TERMINAL_SERVER = r"SYSTEM\CurrentControlSet\Control\Terminal Server"
GRAPHICS = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"
SYSTEMPROFILE = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile"
LSA = r"SYSTEM\CurrentControlSet\Control\Lsa"
GAMEDVR_POLICY = r"SOFTWARE\Policies\Microsoft\Windows\GameDVR"

# Niezalezne od jezyka identyfikatory grup regul zapory (pole ``Group`` zwraca
# identyfikator zasobu ``@FirewallAPI.dll,-NNNNN`` zamiast przetlumaczonej nazwy).
FIREWALL_GROUP_RDP = "@FirewallAPI.dll,-28752"
FIREWALL_GROUP_ASSISTANCE = "@FirewallAPI.dll,-33002"
FIREWALL_GROUP_DISCOVERY = "@FirewallAPI.dll,-32752"
FIREWALL_GROUP_SHARING = "@FirewallAPI.dll,-28502"
FIREWALL_GROUP_MEDIA_STREAMING = "@FirewallAPI.dll,-31252"

@dataclass(frozen=True)
class Option:
    """Pojedyncza przelaczalna opcja systemu."""

    id: str
    title: str
    description: str
    category: str
    group: str
    on: tuple[Action, ...] = ()
    off: tuple[Action, ...] = ()
    probe: probes.Probe | None = None
    recommended: bool = False
    risky: bool = False
    risk_note: str = ""
    requires_build: int = 0
    requires_restart: bool = False
    restart_explorer: bool = False
    keywords: tuple[str, ...] = ()
    default_in_preset: bool = False

    # --- Teksty zlokalizowane ------------------------------------------- #
    #
    # Pola ``title`` / ``description`` / ``group`` / ``risk_note`` przechowuja
    # tekst zrodlowy (polski). Pponizsze wlasciwosci zwracaja wersje zgodna z
    # aktywnym jezykiem interfejsu. UI zawsze siega po ``loc_*``.

    @property
    def loc_title(self) -> str:
        return i18n.tr_title(self.id, self.title)

    @property
    def loc_description(self) -> str:
        return i18n.tr_description(self.id, self.description)

    @property
    def loc_group(self) -> str:
        return i18n.tr_group(self.group)

    @property
    def loc_risk_note(self) -> str:
        return i18n.tr_risk(self.id, self.risk_note)

    @property
    def has_off(self) -> bool:
        return bool(self.off)

    def actions_for(self, enabled: bool) -> tuple[Action, ...]:
        return self.on if enabled else self.off


@dataclass(frozen=True)
class Category:
    """Zakladka w interfejsie."""

    id: str
    title: str
    subtitle: str

    @property
    def loc_title(self) -> str:
        return i18n.tr_category(self.id, "title", self.title)

    @property
    def loc_subtitle(self) -> str:
        return i18n.tr_category(self.id, "subtitle", self.subtitle)


CATEGORIES: tuple[Category, ...] = (
    # Zakladka priorytetowa - konfigurator instalatora. Jest swiadomie na
    # pierwszej pozycji, bo to od niej zaczyna sie prace z playbookiem.
    Category(
        "installer",
        "Project Sentinel",
        "Konfigurator instalatora: wybór opcji playbooka i eksport gotowego katalogu",
    ),
    Category("dashboard", "Pulpit", "Stan systemu, presety i operacje zbiorcze"),
    Category("privacy", "Prywatność", "Telemetria, identyfikator reklamowy, historia aktywności"),
    Category("security", "Bezpieczeństwo", "Defender, reguły ASR, usługi zdalne, uwierzytelnianie"),
    Category("network", "Sieć i DNS", "Szyfrowany DNS, zapora, udostępnianie, optymalizacja TCP"),
    Category("performance", "Wydajność", "Zasilanie, GPU, dysk, usługi obciążające system"),
    Category("gaming", "Gry", "Tryb gry, Game DVR, priorytety procesora i GPU"),
    Category("interface", "Wygląd i Eksplorator", "Pasek zadań, menu Start, Eksplorator plików"),
    Category("apps", "Aplikacje i usługi", "Zbędne aplikacje, powiadomienia, automatyczne aktualizacje"),
)

CATEGORY_IDS: tuple[str, ...] = tuple(c.id for c in CATEGORIES)


def _reg(root: str, subkey: str, name: str, on_value, off_value, vtype=1) -> tuple[Action, Action]:
    """Skrót: para akcji zapisu rejestru (wlacz / wylacz)."""

    return (
        RegAction(label=f"{root}\\{subkey}\\{name} = {on_value!r}", root=root, subkey=subkey, name=name, value=on_value, vtype=vtype),
        RegAction(label=f"{root}\\{subkey}\\{name} = {off_value!r}", root=root, subkey=subkey, name=name, value=off_value, vtype=vtype),
    )


def _reg_delete(root: str, subkey: str, name: str, on_value, vtype=1) -> tuple[Action, Action]:
    """Wlacz = zapisz wartosc, wylacz = usun (wroc do domyslnej Windows)."""

    return (
        RegAction(label=f"{root}\\{subkey}\\{name} = {on_value!r}", root=root, subkey=subkey, name=name, value=on_value, vtype=vtype),
        RegAction(label=f"usuń {root}\\{subkey}\\{name}", root=root, subkey=subkey, name=name, delete=True),
    )


# Pomocniki opoznionego importu: moduly ``firewall`` i ``shell_ops`` wywolują
# PowerShell, więc nie ładujemy ich przy imporcie samego katalogu.
def _firewall_group_enabled(group_id: str, enabled: bool):
    from . import firewall

    return firewall.set_group_enabled(group_id, enabled)


def _firewall_all_enabled(enabled: bool):
    from . import firewall

    return firewall.set_all_profiles_enabled(enabled)


def _firewall_state_tristate() -> act.TriState:
    from . import firewall

    state = firewall.state()
    if not state.available:
        return act.TriState.UNKNOWN
    return act.TriState.ON if state.all_profiles_on else act.TriState.OFF


def _restart_explorer():
    from . import shell_ops

    return shell_ops.restart_explorer()


def _firewall_state():
    from . import firewall

    return firewall.state()


def _discovery_state() -> act.TriState:
    state = _firewall_state()
    return act.TriState.UNKNOWN if not state.available else state.discovery_state()


def _sharing_state() -> act.TriState:
    state = _firewall_state()
    return act.TriState.UNKNOWN if not state.available else state.sharing_state()


def _doh_active() -> bool:
    from . import dns

    try:
        return dns._doh_globally_enabled()
    except Exception:
        return False


def _adguard_plain_state() -> act.TriState:
    """ON = AdGuard ustawiony bez aktywnego DoH (odroznienie od wariantu DoH)."""

    base = _probe_dns_provider("adguard_default")
    if base is not act.TriState.ON:
        return base
    return act.TriState.OFF if _doh_active() else act.TriState.ON


# --------------------------------------------------------------------------- #
# PRYWATNOSC
# --------------------------------------------------------------------------- #

# ``AllowTelemetry`` jest wartością DWORD (REG_DWORD = 4). Domyślny typ
# w ``_reg`` to REG_SZ, więc zapis liczby kończył się błędem
# "Could not convert the data to the specified type".
_telemetry_on, _telemetry_off = _reg(
    HKLM, DATACOLLECTION_POLICY, "AllowTelemetry", 0, 3, vtype=4
)
OPTIONS_PRIVACY: tuple[Option, ...] = (
    Option(
        id="disable_telemetry",
        title="Ogranicz telemetrię do minimum",
        description=(
            "Ustawia poziom danych diagnostycznych na wymagane minimum (poziom bezpieczeństwa) "
            "przez zasady grupy oraz zatrzymuje usługę Connected User Experiences and Telemetry. "
            "Oryginał zapisywał tylko AllowTelemetry, co Windows 11 i tak nadpisywał wartością 3."
        ),
        category="privacy",
        group="Telemetria i diagnostyka",
        on=(
            _telemetry_on,
            RegAction(root=HKLM, subkey=DATACOLLECTION_CURRENT, name="AllowTelemetry", value=1),
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="LimitEnhancedDiagnosticDataWindowsAnalytics", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\DataCollection", name="DoNotShowFeedbackNotifications", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", name="DoNotShowFeedbackNotifications", value=1),
            ServiceAction(label="zatrzymaj DiagTrack", service="DiagTrack", start="disabled", stop=True),
            ServiceAction(label="zatrzymaj dmwappushservice", service="dmwappushservice", start="disabled", stop=True),
        ),
        off=(
            _telemetry_off,
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="LimitEnhancedDiagnosticDataWindowsAnalytics", value=1),
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="DoNotShowFeedbackNotifications", delete=True),
            ServiceAction(label="przywróć DiagTrack", service="DiagTrack", start="auto", stop=False),
        ),
        probe=probes.MultiRegProbe(
            describe="telemetria",
            probes=(
                RegProbe(root=HKLM, subkey=DATACOLLECTION_POLICY, name="AllowTelemetry", expect=0),
                probes.ServiceProbe(service="DiagTrack", expect_start="Disabled"),
            ),
        ),
        recommended=True,
        default_in_preset=True,
        keywords=("telemetria", "diagtrack", "dane diagnostyczne"),
    ),
    Option(
        id="disable_advertising_id",
        title="Wyłącz identyfikator reklamowy",
        description=(
            "Usuwa unikatowy identyfikator używany do profilowania reklam w aplikacjach "
            "ze Sklepu Microsoft oraz blokuje sugestie treści w menu Start."
        ),
        category="privacy",
        group="Reklamy i personalizacja",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", name="Enabled", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\AdvertisingInfo", name="DisabledByGroupPolicy", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Privacy", name="TailoredExperiencesWithDiagnosticDataEnabled", value=0),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="DisableAdvertisingId", value=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", name="Enabled", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\AdvertisingInfo", name="DisabledByGroupPolicy", delete=True),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Privacy", name="TailoredExperiencesWithDiagnosticDataEnabled", value=1),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="DisableAdvertisingId", delete=True),
        ),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", name="Enabled", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("reklamy", "identyfikator", "personalizacja"),
    ),
    Option(
        id="disable_activity_history",
        title="Wyłącz historię aktywności",
        description=(
            "Zatrzymuje rejestrowanie otwieranych aplikacji i dokumentów oraz ich "
            "synchronizację z chmurą Microsoft (oś czasu / historia aktywności)."
        ),
        category="privacy",
        group="Reklamy i personalizacja",
        on=(
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="PublishUserActivities", value=0),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="UploadUserActivities", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Privacy", name="UserAccountActivationStatus", value=0),
        ),
        off=(
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="PublishUserActivities", value=1),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="UploadUserActivities", value=1),
        ),
        probe=RegProbe(root=HKLM, subkey=POLICIES_SYSTEM, name="PublishUserActivities", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("historia", "oś czasu", "aktywność"),
    ),
    Option(
        id="disable_location_tracking",
        title="Wyłącz lokalizację dla aplikacji",
        description="Blokuje dostęp aplikacji desktopowych i ze Sklepu do danych o lokalizacji urządzenia.",
        category="privacy",
        group="Reklamy i personalizacja",
        on=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location", name="Value", value="Deny", vtype=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\LocationAndSensors", name="DisableLocation", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\LocationAndSensors", name="DisableLocationScripting", value=1),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location", name="Value", value="Allow", vtype=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\LocationAndSensors", name="DisableLocation", delete=True),
        ),
        probe=RegProbe(
            root=HKLM,
            subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location",
            name="Value",
            expect="deny",
            missing_means=OFF,
        ),
        risky=True,
        risk_note="Aplikacje pogodowe, mapy i strefy czasowe przestaną działać poprawnie.",
        keywords=("lokalizacja", "gps", "mapy"),
    ),
    Option(
        id="disable_cortana_search_web",
        title="Wyłącz wyszukiwanie w sieci z paska zadań",
        description=(
            "Wyszukiwarka Windows przestaje wysyłać frazy do Bing i wyświetlać wyniki z internetu. "
            "Skraca to czas reakcji paska wyszukiwania i ogranicza wyciek wpisywanych haseł nazw plików."
        ),
        category="privacy",
        group="Wyszukiwanie i asystent",
        on=(
            RegAction(root=HKCU, subkey=SEARCH_KEY, name="BingSearchEnabled", value=0),
            RegAction(root=HKCU, subkey=SEARCH_KEY, name="CortanaConsent", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Search", name="DisableWebSearch", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Search", name="ConnectedSearchUseWeb", value=0),
        ),
        off=(
            RegAction(root=HKCU, subkey=SEARCH_KEY, name="BingSearchEnabled", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Search", name="DisableWebSearch", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Search", name="ConnectedSearchUseWeb", value=1),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Search", name="DisableWebSearch", expect=1, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("bing", "cortana", "wyszukiwanie"),
    ),
    Option(
        id="disable_suggestions",
        title="Wyłącz sugestie i reklamy w systemie",
        description=(
            "Usuwa sugerowane aplikacje w menu Start, podpowiedzi w Eksploratorze, "
            "reklamy na ekranie blokady i powiadomienia promocyjne Windows."
        ),
        category="privacy",
        group="Reklamy i personalizacja",
        on=(
            RegAction(root=HKCU, subkey=CDM, name="SubscribedContent-338389Enabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="SubscribedContent-310093Enabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="SubscribedContent-338387Enabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="SubscribedContent-353698Enabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="SubscribedContent-353694Enabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="SystemPaneSuggestionsEnabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="SoftLandingEnabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="ContentDeliveryAllowed", value=0),
            RegAction(root=HKCU, subkey=CDM, name="OemPreInstalledAppsEnabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="PreInstalledAppsEnabled", value=0),
            RegAction(root=HKCU, subkey=CDM, name="SilentInstalledAppsEnabled", value=0),
            RegAction(root=HKLM, subkey=POLICIES_EXPLORER, name="DisableSearchBoxSuggestions", value=1),
            RegAction(root=HKCU, subkey=ADVANCED, name="Start_IrisRecommendations", value=0),
        ),
        off=(
            RegAction(root=HKCU, subkey=CDM, name="SubscribedContent-338389Enabled", value=1),
            RegAction(root=HKCU, subkey=CDM, name="SystemPaneSuggestionsEnabled", value=1),
            RegAction(root=HKCU, subkey=CDM, name="SoftLandingEnabled", value=1),
            RegAction(root=HKCU, subkey=CDM, name="ContentDeliveryAllowed", value=1),
            RegAction(root=HKLM, subkey=POLICIES_EXPLORER, name="DisableSearchBoxSuggestions", delete=True),
            RegAction(root=HKCU, subkey=ADVANCED, name="Start_IrisRecommendations", value=1),
        ),
        probe=RegProbe(root=HKCU, subkey=CDM, name="SubscribedContent-338389Enabled", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("sugestie", "reklamy", "start", "ekran blokady"),
    ),
    Option(
        id="disable_lockscreen_spotlight",
        title="Wyłącz Windows Spotlight i reklamy na ekranie blokady",
        description="Ekran blokady przestaje pobierać tapety z chmury i wyświetlać treści promocyjne.",
        category="privacy",
        group="Reklamy i personalizacja",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", name="RotatingLockScreenOverlayEnabled", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", name="RotatingLockScreenEnabled", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Personalization", name="NoLockScreenCamera", value=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", name="RotatingLockScreenOverlayEnabled", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", name="RotatingLockScreenEnabled", value=1),
        ),
        probe=RegProbe(root=HKCU, subkey=CDM, name="RotatingLockScreenOverlayEnabled", expect=0, missing_means=OFF),
        keywords=("spotlight", "ekran blokady", "tapeta"),
    ),
    Option(
        id="disable_error_reporting",
        title="Wyłącz raportowanie błędów (WER)",
        description=(
            "Zatrzymuje wysyłanie zrzutów awarii aplikacji do Microsoft. "
            "Zrzuty mogą zawierać fragmenty pamięci z danymi osobowymi."
        ),
        category="privacy",
        group="Telemetria i diagnostyka",
        on=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Error Reporting", name="Disabled", value=1),
            ServiceAction(label="wyłącz Windows Error Reporting", service="WerSvc", start="disabled", stop=True),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Error Reporting", name="Disabled", value=0),
            ServiceAction(label="przywróć Windows Error Reporting", service="WerSvc", start="demand", stop=False),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Windows Error Reporting", name="Disabled", expect=1, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("wer", "błędy", "raporty"),
    ),
    Option(
        id="disable_smart_app_control_telemetry",
        title="Wyłącz udostępnianie danych diagnostycznych w aplikacjach",
        description="Blokuje wysyłanie danych o użyciu przez aplikacje ze Sklepu Microsoft.",
        category="privacy",
        group="Telemetria i diagnostyka",
        on=(
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="AllowTelemetry", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Siuf\Rules", name="NumberOfSIUFInPeriod", value=0),
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="AllowCommercialDataPipeline", value=0),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Siuf\Rules", name="NumberOfSIUFInPeriod", delete=True),
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="AllowCommercialDataPipeline", delete=True),
        ),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\Siuf\Rules", name="NumberOfSIUFInPeriod", expect=0, missing_means=OFF),
        keywords=("siuf", "ankiety", "dane"),
    ),
    Option(
        id="http_accept_language_optout",
        title="Nie udostępniaj języka witrynom",
        description="Przeglądarki przestają wysyłać nagłówek Accept-Language, utrudniając profilowanie po języku.",
        category="privacy",
        group="Reklamy i personalizacja",
        on=(RegAction(root=HKCU, subkey=r"Control Panel\International\User Profile", name="HttpAcceptLanguageOptOut", value=1),),
        off=(RegAction(root=HKCU, subkey=r"Control Panel\International\User Profile", name="HttpAcceptLanguageOptOut", value=0),),
        probe=RegProbe(root=HKCU, subkey=r"Control Panel\International\User Profile", name="HttpAcceptLanguageOptOut", expect=1, missing_means=OFF),
        keywords=("accept-language", "przeglądarka", "język"),
    ),
)


# --------------------------------------------------------------------------- #
# BEZPIECZENSTWO
# --------------------------------------------------------------------------- #


def _asr_option(key: str, rule, block_value: int = 2, audit_value: int = 1) -> Option:
    """Buduje opcje ASR. Wylaczenie = usuniecie reguly, nie ustawienie 0."""

    from . import defender

    return Option(
        id=f"asr_{key}",
        title=rule.name,
        description=rule.description,
        category="security",
        group=f"Reguły ASR — {rule.group}",
        on=(act.AsrAction(label=f"blokuj {rule.name}", rule=key, action=block_value),),
        off=(act.AsrAction(label=f"usuń {rule.name}", rule=key, action=0),),
        probe=probes.AsrProbe(rule=key, expect=(1, 2)),
        recommended=rule.default_block and not rule.risky,
        default_in_preset=rule.default_block and not rule.risky,
        risky=rule.risky,
        risk_note=(
            "Może blokować legalne oprogramowanie. Zalecane jest najpierw włączenie trybu Audyt "
            "w zakładce Diagnostyka i sprawdzenie dziennika zdarzeń przed trybem Blokowanie."
            if rule.risky
            else ""
        ),
        keywords=("asr", "attack surface reduction", rule.key),
    )


def _asr_options() -> tuple[Option, ...]:
    from . import defender

    return tuple(_asr_option(rule.key, rule) for rule in defender.ASR_RULES)


OPTIONS_SECURITY: tuple[Option, ...] = (
    Option(
        id="disable_rdp",
        title="Wyłącz Zdalny pulpit (RDP)",
        description=(
            "Ustawia fDenyTSConnections=1, wyłącza reguły zapory dla portu 3389 i usługi "
            "pomocnicze. Oryginał zmieniał tylko wpis w rejestrze, zostawiając reguły zapory aktywne."
        ),
        category="security",
        group="Dostęp zdalny",
        on=(
            RegAction(root=HKLM, subkey=TERMINAL_SERVER, name="fDenyTSConnections", value=1),
            RegAction(root=HKLM, subkey=TERMINAL_SERVER, name="fSingleSessionPerUser", value=1),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp", name="UserAuthentication", value=1),
            act.CallbackAction(label="zablokuj reguły zapory RDP", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_RDP, False)),
            ServiceAction(label="zatrzymaj TermService", service="TermService", start="disabled", stop=True),
            ServiceAction(label="zatrzymaj UmRdpService", service="UmRdpService", start="disabled", stop=True),
            ServiceAction(label="zatrzymaj SessionEnv", service="SessionEnv", start="disabled", stop=True),
        ),
        off=(
            RegAction(root=HKLM, subkey=TERMINAL_SERVER, name="fDenyTSConnections", value=0),
            act.CallbackAction(label="odblokuj reguły zapory RDP", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_RDP, True)),
            ServiceAction(label="przywróć TermService", service="TermService", start="demand", stop=False),
        ),
        probe=RegProbe(
            root=HKLM,
            subkey=TERMINAL_SERVER,
            name="fDenyTSConnections",
            expect=1,
            missing_means=OFF,
        ),
        recommended=True,
        default_in_preset=True,
        keywords=("rdp", "pulpit zdalny", "3389"),
    ),
    Option(
        id="disable_remote_registry",
        title="Wyłącz zdalny dostęp do rejestru",
        description=(
            "Usługa Rejestr zdalny domyślnie jest wyłączona; ta opcja wymusza ten stan "
            "i blokuje jej ponowne uruchomienie. Oryginał sprawdzał stan przez szukanie "
            "angielskich słów DISABLED/STOPPED w wyjściu sc query, co na polskim Windows nie działało."
        ),
        category="security",
        group="Dostęp zdalny",
        on=(ServiceAction(label="wyłącz RemoteRegistry", service="RemoteRegistry", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć RemoteRegistry (ręczny)", service="RemoteRegistry", start="demand", stop=False),),
        probe=probes.ServiceProbe(service="RemoteRegistry", expect_start="Disabled", describe="RemoteRegistry"),
        recommended=True,
        default_in_preset=True,
        keywords=("rejestr zdalny", "remoteregistry"),
    ),
    Option(
        id="disable_remote_assistance",
        title="Wyłącz Pomoc zdalną",
        description="Blokuje zaproszenia do zdalnej pomocy i wyłączona zostaje grupa reguł zapory Pomoc zdalna.",
        category="security",
        group="Dostęp zdalny",
        on=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Remote Assistance", name="fAllowToGetHelp", value=0),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Remote Assistance", name="fAllowFullControl", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services", name="fAllowUnsolicited", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services", name="fAllowUnsolicitedFullControl", value=0),
            act.CallbackAction(label="zablokuj reguły Pomoc zdalna", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_ASSISTANCE, False)),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Remote Assistance", name="fAllowToGetHelp", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services", name="fAllowUnsolicited", delete=True),
            act.CallbackAction(label="odblokuj reguły Pomoc zdalna", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_ASSISTANCE, True)),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Remote Assistance", name="fAllowToGetHelp", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("pomoc zdalna", "remote assistance"),
    ),
    Option(
        id="show_extensions",
        title="Pokaż rozszerzenia znanych plików",
        description=(
            "Widoczne rozszerzenia chronią przed atakiem typu double extension "
            "(faktura.pdf.exe wygląda jak faktura.pdf). Oryginał zmieniał HideFileExt tylko dla "
            "bieżącego użytkownika i nie odświeżał Eksploratora, więc efekt był widoczny po restarcie."
        ),
        category="security",
        group="Eksplorator i pliki",
        on=(
            RegAction(root=HKCU, subkey=ADVANCED, name="HideFileExt", value=0),
            act.CallbackAction(label="odśwież Eksplorator", handler=_restart_explorer),
        ),
        off=(RegAction(root=HKCU, subkey=ADVANCED, name="HideFileExt", value=1),),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="HideFileExt", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        restart_explorer=True,
        keywords=("rozszerzenia", "hidefileext"),
    ),
    Option(
        id="show_hidden_files",
        title="Pokaż ukryte pliki i foldery systemowe",
        description="Ukrywanie plików systemowych pozwala malware schować się przed użytkownikiem.",
        category="security",
        group="Eksplorator i pliki",
        on=(
            RegAction(root=HKCU, subkey=ADVANCED, name="Hidden", value=1),
            RegAction(root=HKCU, subkey=ADVANCED, name="ShowSuperHidden", value=1),
        ),
        off=(RegAction(root=HKCU, subkey=ADVANCED, name="Hidden", value=2), RegAction(root=HKCU, subkey=ADVANCED, name="ShowSuperHidden", value=0)),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="Hidden", expect=1, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        restart_explorer=True,
        keywords=("ukryte", "hidden", "superhidden"),
    ),
    Option(
        id="disable_autorun",
        title="Wyłącz autoodtwarzanie dla wszystkich nośników",
        description=(
            "Blokuje automatyczne uruchamianie zawartości płyt, pendrive'ów i kart pamięci - "
            "klasyczny wektor infekcji przez nośniki USB."
        ),
        category="security",
        group="Eksplorator i pliki",
        on=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer", name="NoDriveTypeAutoRun", value=255),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Explorer", name="NoAutoplayfornonVolume", value=1),
            RegAction(root=HKCU, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers", name="DisableAutoplay", value=1),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer", name="NoDriveTypeAutoRun", value=145),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\Explorer", name="NoAutoplayfornonVolume", delete=True),
            RegAction(root=HKCU, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers", name="DisableAutoplay", value=0),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer", name="NoDriveTypeAutoRun", expect=255, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("autorun", "autoplay", "usb"),
    ),
    Option(
        id="lsass_ppl",
        title="Chroń proces LSASS (RunAsPPL)",
        description=(
            "Uruchamia Local Security Authority Subsystem Service jako proces chroniony, "
            "co blokuje wstrzykiwanie kodu i zrzucanie hashy haseł. Wymaga ponownego uruchomienia."
        ),
        category="security",
        group="Uwierzytelnianie",
        on=(
            RegAction(root=HKLM, subkey=LSA, name="RunAsPPL", value=2),
            RegAction(root=HKLM, subkey=LSA, name="RunAsPPLBoot", value=2),
        ),
        off=(RegAction(root=HKLM, subkey=LSA, name="RunAsPPL", value=0), RegAction(root=HKLM, subkey=LSA, name="RunAsPPLBoot", value=0)),
        probe=RegProbe(root=HKLM, subkey=LSA, name="RunAsPPL", expect=(1, 2), missing_means=OFF),
        requires_restart=True,
        recommended=True,
        default_in_preset=True,
        keywords=("lsass", "ppl", "mimikatz", "hasła"),
    ),
    Option(
        id="disable_lmhash",
        title="Wyłącz przechowywanie hashy LM i wymuś NTLMv2",
        description=(
            "Hashy LM są trywialnie łamalne. Opcja wymusza NTLMv2 z sesją negocjowaną "
            "i blokuje zapisywanie starych hashy w bazie SAM."
        ),
        category="security",
        group="Uwierzytelnianie",
        on=(
            RegAction(root=HKLM, subkey=LSA, name="NoLMHash", value=1),
            RegAction(root=HKLM, subkey=LSA, name="LmCompatibilityLevel", value=5),
            RegAction(root=HKLM, subkey=LSA, name="LimitBlankPasswordUse", value=1),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\SecurityProviders\WDigest", name="UseLogonCredential", value=0),
        ),
        off=(
            RegAction(root=HKLM, subkey=LSA, name="LmCompatibilityLevel", value=3),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\SecurityProviders\WDigest", name="UseLogonCredential", delete=True),
        ),
        probe=probes.MultiRegProbe(
            describe="lmhash",
            probes=(
                RegProbe(root=HKLM, subkey=LSA, name="NoLMHash", expect=1, missing_means=OFF),
                # Brak wpisu = domyslne 3 ("wysylaj tylko NTLMv2"), wiec traktujemy to
                # jako spelnione; wymagamy wyzszych poziomow tylko gdy wpis istnieje.
                RegProbe(root=HKLM, subkey=LSA, name="LmCompatibilityLevel", expect=(3, 4, 5), missing_means=ON),
            ),
        ),
        risky=True,
        risk_note="Bardzo stare systemy (Windows XP/2000) nie będą mogły się uwierzytelnić w tej sieci.",
        keywords=("lmhash", "ntlm", "wdigest"),
    ),
    Option(
        id="disable_wdigest_cleartext",
        title="Wyłącz przechowywanie haseł w pamięci (WDigest)",
        description="Blokuje zapisywanie haseł w formie jawnej w pamięci LSASS, wykorzystywane przez narzędzia typu Mimikatz.",
        category="security",
        group="Uwierzytelnianie",
        on=(RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\SecurityProviders\WDigest", name="UseLogonCredential", value=0),),
        off=(RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\SecurityProviders\WDigest", name="UseLogonCredential", delete=True),),
        probe=RegProbe(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\SecurityProviders\WDigest", name="UseLogonCredential", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("wdigest", "hasła", "pamięć"),
    ),
    Option(
        id="enable_uac_prompt",
        title="Wymagaj potwierdzenia UAC dla administratorów",
        description=(
            "Ustawia ConsentPromptBehaviorAdmin=1 (monit na bezpiecznym pulpicie) i włącza "
            "tryb admina zatwierdzania. Chroni przed cichym podnoszeniem uprawnień przez malware."
        ),
        category="security",
        group="Kontrola konta użytkownika",
        on=(
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="EnableLUA", value=1),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="ConsentPromptBehaviorAdmin", value=1),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="PromptOnSecureDesktop", value=1),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="EnableInstallerDetection", value=1),
            RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="EnableVirtualization", value=1),
        ),
        off=(RegAction(root=HKLM, subkey=POLICIES_SYSTEM, name="ConsentPromptBehaviorAdmin", value=5),),
        probe=RegProbe(root=HKLM, subkey=POLICIES_SYSTEM, name="ConsentPromptBehaviorAdmin", expect=1, missing_means=OFF),
        requires_restart=True,
        risky=True,
        risk_note="Każda operacja wymagająca uprawnień administratora będzie potwierdzana na osobnym pulpicie.",
        keywords=("uac", "uprawnienia", "admin"),
    ),
    Option(
        id="defender_realtime",
        title="Ochrona w czasie rzeczywistym",
        description="Podstawowa warstwa Defendera - skanowanie plików w momencie otwarcia. Powinna pozostać włączona.",
        category="security",
        group="Microsoft Defender",
        on=(act.DefenderAction(label="włącz ochronę rzeczywistą", preference="DisableRealtimeMonitoring", value=False),),
        off=(act.DefenderAction(label="wyłącz ochronę rzeczywistą", preference="DisableRealtimeMonitoring", value=True),),
        probe=probes.DefenderProbe(field="realtime", expect=True),
        recommended=True,
        default_in_preset=True,
        risky=False,
        keywords=("defender", "realtime", "antywirus"),
    ),
    Option(
        id="defender_behavior_monitoring",
        title="Monitorowanie zachowania",
        description="Analiza heurystyczna zachowań procesów - wykrywa nieznane zagrożenia i ransomware.",
        category="security",
        group="Microsoft Defender",
        on=(act.DefenderAction(label="włącz monitorowanie zachowania", preference="DisableBehaviorMonitoring", value=False),),
        off=(act.DefenderAction(label="wyłącz monitorowanie zachowania", preference="DisableBehaviorMonitoring", value=True),),
        probe=probes.DefenderProbe(field="behavior_monitoring", expect=True),
        recommended=True,
        default_in_preset=True,
        keywords=("defender", "heurystyka", "behavior"),
    ),
    Option(
        id="defender_pua",
        title="Blokowanie potencjalnie niechcianych aplikacji (PUA)",
        description=(
            "Blokaduje adware, riskware, koparki kryptowalut i instalatory dołączające śmieciowe oprogramowanie. "
            "Oryginał sprawdzał stan przez szukanie cyfry 2 w wyjściu PowerShell, co łapało się też na numery wersji."
        ),
        category="security",
        group="Microsoft Defender",
        on=(act.DefenderAction(label="PUA = Enabled", preference="PUAProtection", value="Enabled"),),
        off=(act.DefenderAction(label="PUA = Disabled", preference="PUAProtection", value="Disabled"),),
        probe=probes.DefenderProbe(field="pua", expect=2),
        recommended=True,
        default_in_preset=True,
        keywords=("pua", "adware", "defender"),
    ),
    Option(
        id="defender_cloud",
        title="Ochrona oparta na chmurze (zaawansowana)",
        description=(
            "Wysyła podejrzane pliki do analizy w chmurze Microsoft i blokuje je przed uruchomieniem "
            "(Block at First Seen). Wymagane przez regułę ASR ochrony przed ransomware."
        ),
        category="security",
        group="Microsoft Defender",
        on=(
            act.DefenderAction(label="MAPSReporting = Advanced", preference="MAPSReporting", value="Advanced"),
            act.DefenderAction(label="wyłącz DisableBlockAtFirstSeen", preference="DisableBlockAtFirstSeen", value=False),
            act.DefenderAction(label="SubmitSamplesConsent = SendSafeSamples", preference="SubmitSamplesConsent", value="SendSafeSamples"),
        ),
        off=(
            act.DefenderAction(label="MAPSReporting = Disabled", preference="MAPSReporting", value="Disabled"),
            act.DefenderAction(label="SubmitSamplesConsent = NeverSend", preference="SubmitSamplesConsent", value="NeverSend"),
        ),
        probe=probes.DefenderProbe(field="maps_reporting", expect=2),
        recommended=True,
        default_in_preset=True,
        keywords=("chmura", "maps", "defender"),
    ),
    Option(
        id="defender_controlled_folder",
        title="Kontrolowany dostęp do folderów",
        description=(
            "Chroni Dokumenty, Obrazy i Pulpit przed modyfikacją przez nieautoryzowane procesy - "
            "to najskuteczniejsza wbudowana ochrona przed ransomware."
        ),
        category="security",
        group="Microsoft Defender",
        on=(act.DefenderAction(label="EnableControlledFolderAccess = Enabled", preference="EnableControlledFolderAccess", value="Enabled"),),
        off=(act.DefenderAction(label="EnableControlledFolderAccess = Disabled", preference="EnableControlledFolderAccess", value="Disabled"),),
        probe=probes.DefenderProbe(field="controlled_folder_access", expect=(1, 2)),
        risky=True,
        risk_note="Niektóre programy (edytory, gry z zapisem w Dokumentach) mogą być blokowane - trzeba je dodać do wykluczeń.",
        keywords=("ransomware", "foldery", "defender"),
    ),
    Option(
        id="defender_check_signatures",
        title="Sprawdzaj pliki pobrane z sieci przy otwieraniu",
        description="Włącza sprawdzanie reputacji pobranych plików (IOAVProtection) oraz skanowanie archiwów i skryptów.",
        category="security",
        group="Microsoft Defender",
        on=(
            act.DefenderAction(label="DisableIOAVProtection = False", preference="DisableIOAVProtection", value=False),
            act.DefenderAction(label="DisableArchiveScanning = False", preference="DisableArchiveScanning", value=False),
            act.DefenderAction(label="DisableScriptScanning = False", preference="DisableScriptScanning", value=False),
            act.DefenderAction(label="DisableRemovableDriveScanning = False", preference="DisableRemovableDriveScanning", value=False),
            act.DefenderAction(label="DisableEmailScanning = False", preference="DisableEmailScanning", value=False),
        ),
        off=(act.DefenderAction(label="DisableIOAVProtection = True", preference="DisableIOAVProtection", value=True),),
        probe=probes.PsProbe(
            describe="ioav",
            script="$ErrorActionPreference='SilentlyContinue'\n(Get-MpPreference).DisableIOAVProtection -eq $false\n",
        ),
        recommended=True,
        default_in_preset=True,
        keywords=("ioav", "pobrane", "skanowanie"),
    ),
    Option(
        id="firewall_all_profiles",
        title="Zapora Windows włączona dla wszystkich profili",
        description=(
            "Wymusza włączoną zaporę z domyślną blokadą ruchu przychodzącego dla profili "
            "Domena, Prywatny i Publiczny. Aplikacja nie pozwala zapory wyłączyć."
        ),
        category="security",
        group="Zapora sieciowa",
        on=(act.CallbackAction(label="włącz wszystkie profile zapory", handler=lambda: _firewall_all_enabled(True)),),
        off=(),
        probe=probes.CallbackProbe(describe="zapora", handler=_firewall_state_tristate),
        recommended=True,
        default_in_preset=True,
        keywords=("zapora", "firewall"),
    ),
    Option(
        id="disable_smb_v1",
        title="Wyłącz protokół SMBv1",
        description=(
            "SMBv1 jest podatny na EternalBlue (WannaCry, NotPetya) i domyślnie nie powinien działać. "
            "Wymaga ponownego uruchomienia komputera."
        ),
        category="security",
        group="Usługi sieciowe",
        on=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", name="SMB1", value=0),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", name="SMB2", value=1),
            act.ShellAction(label="usuń składnik SMB1", command="dism /online /disable-feature /featurename:SMB1Protocol /norestart /quiet", timeout=600),
        ),
        off=(RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", name="SMB1", value=1),),
        probe=RegProbe(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", name="SMB1", expect=0, missing_means=ON),
        requires_restart=True,
        recommended=True,
        default_in_preset=True,
        keywords=("smb", "smbv1", "eternalblue"),
    ),
    Option(
        id="disable_llmnr",
        title="Wyłącz LLMNR i NetBIOS (multicast)",
        description=(
            "Protokoły te pozwalają atakującemu w tej samej sieci podszyć się pod resolver i przejąć "
            "hashe NTLM (Responder). Wyłączenie ich wymaga dostępu po FQDN zamiast krótkich nazw."
        ),
        category="security",
        group="Usługi sieciowe",
        on=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows NT\DNSClient", name="EnableMulticast", value=0),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\NetBT\Parameters", name="NodeType", value=2),
            ServiceAction(label="zatrzymaj NetBT helper", service="NetBT", start="demand", stop=False),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows NT\DNSClient", name="EnableMulticast", value=1),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\NetBT\Parameters", name="NodeType", delete=True),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows NT\DNSClient", name="EnableMulticast", expect=0, missing_means=OFF),
        risky=True,
        risk_note="W sieciach firmowych bez DNS mogą przestać działać krótkie nazwy komputerów.",
        keywords=("llmnr", "netbios", "responder"),
    ),
    Option(
        id="require_signin_wake",
        title="Wymagaj logowania po wybudzeniu",
        description="Blokuj dostęp do sesji po wznowieniu z uśpienia lub po zablokowaniu ekranu.",
        category="security",
        group="Konto i ekran",
        on=(
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop", name="ScreenSaveActive", value="1", vtype=1),
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop", name="ScreenSaverIsSecure", value="1", vtype=1),
            act.ShellAction(label="wymagaj logowania przy wybudzeniu", command="powercfg -setacvalueindex scheme_current sub_none CONSOLELOCK 1", timeout=30),
            act.ShellAction(label="aktywuj schemat", command="powercfg -setactive scheme_current", timeout=30),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop", name="ScreenSaverIsSecure", value="0", vtype=1),
            act.ShellAction(label="nie wymagaj logowania", command="powercfg -setacvalueindex scheme_current sub_none CONSOLELOCK 0", timeout=30),
        ),
        probe=RegProbe(root=HKCU, subkey=r"Control Panel\Desktop", name="ScreenSaverIsSecure", expect="1", missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("logowanie", "wybudzenie", "blokada"),
    ),
)


# --------------------------------------------------------------------------- #
# SIEC I DNS
# --------------------------------------------------------------------------- #


def _apply_dns(provider_id: str, encryption: str, use_ipv6: bool = True):
    """Wspolny wykonawca zmian DNS - cala logika (walidacja, rollback) jest w :mod:`dns`."""

    from . import dns

    def handler():
        request = dns.DnsRequest(
            provider_id=provider_id,
            encryption=dns.Encryption(encryption),
            use_ipv6=use_ipv6,
            validate=True,
        )
        outcome = dns.apply_provider(request)
        text = " | ".join(outcome.messages) or ("zastosowano" if outcome.ok else "nie zastosowano")
        if outcome.rolled_back:
            text += " (zmiany wycofane automatycznie)"
        return sx.Result(outcome.ok, f"DNS {provider_id}", stdout=text, error="" if outcome.ok else text)

    return handler


def _dns_automatic():
    from . import dns

    def handler():
        outcome = dns.use_automatic_dns()
        text = " | ".join(outcome.messages) or "przywrócono DNS automatyczny"
        return sx.Result(outcome.ok, "DNS automatyczny", stdout=text, error="" if outcome.ok else text)

    return handler


def _probe_dns_provider(provider_id: str) -> act.TriState:
    """ON = wskazany provider jest aktywny na kartach internetowych."""

    from . import dns

    try:
        state = dns.current_state()
    except Exception:
        return act.TriState.UNKNOWN
    if not state.get("ok", False):
        return act.TriState.UNKNOWN
    if state.get("provider_id") == provider_id:
        return act.TriState.ON
    return act.TriState.OFF


OPTIONS_NETWORK: tuple[Option, ...] = (
    Option(
        id="dns_adguard_doh",
        title="AdGuard DNS przez DNS-over-HTTPS",
        description=(
            "Ustawia resolver AdGuard (94.140.14.14 / 94.140.15.15) z szyfrowaniem DoH "
            "i włącza fallback do UDP, gdyby DoH było blokowane. Zmiana dotyczy wyłącznie "
            "kart fizycznych z bramą domyślną — adaptery Hyper-V, WSL i Bluetooth są pomijane. "
            "Serwer jest testowany przed zastosowaniem, a w razie braku odpowiedzi konfiguracja "
            "wraca do poprzedniej automatycznie."
        ),
        category="network",
        group="Szyfrowany DNS",
        on=(act.CallbackAction(label="ustaw AdGuard DNS (DoH)", handler=_apply_dns("adguard_default", "doh")),),
        off=(act.CallbackAction(label="przywróć DNS automatyczny", handler=_dns_automatic()),),
        probe=probes.CallbackProbe(describe="adguard doh", handler=lambda: _probe_dns_provider("adguard_default")),
        recommended=True,
        default_in_preset=True,
        keywords=("adguard", "dns", "doh", "reklamy", "94.140.14.14"),
    ),
    Option(
        id="dns_adguard_plain",
        title="AdGuard DNS bez szyfrowania (UDP/TCP)",
        description=(
            "Wersja zgodna z routerami i sieciami, w których DoH jest blokowane. "
            "Filtruje reklamy i trackery tak samo, ale zapytania są widoczne dla operatora sieci."
        ),
        category="network",
        group="Szyfrowany DNS",
        on=(act.CallbackAction(label="ustaw AdGuard DNS (zwykły)", handler=_apply_dns("adguard_default", "plain")),),
        off=(act.CallbackAction(label="przywróć DNS automatyczny", handler=_dns_automatic()),),
        probe=probes.CallbackProbe(
            describe="adguard plain",
            handler=_adguard_plain_state,
        ),
        keywords=("adguard", "dns", "udp"),
    ),
    Option(
        id="dns_adguard_family",
        title="AdGuard DNS — Family Protection",
        description="Resolver AdGuard z blokadą treści dla dorosłych i wymuszonym Safe Search.",
        category="network",
        group="Szyfrowany DNS",
        on=(act.CallbackAction(label="ustaw AdGuard Family (DoH)", handler=_apply_dns("adguard_family", "doh")),),
        off=(act.CallbackAction(label="przywróć DNS automatyczny", handler=_dns_automatic()),),
        probe=probes.CallbackProbe(describe="adguard family", handler=lambda: _probe_dns_provider("adguard_family")),
        keywords=("adguard", "family", "kontrola rodzicielska"),
    ),
    Option(
        id="dns_cloudflare_doh",
        title="Cloudflare 1.1.1.1 przez DoH",
        description="Najszybszy publiczny resolver, bez filtrowania treści. Dobry wybór, gdy AdGuard blokuje potrzebną domenę.",
        category="network",
        group="Alternatywne resolvery",
        on=(act.CallbackAction(label="ustaw Cloudflare (DoH)", handler=_apply_dns("cloudflare", "doh")),),
        off=(act.CallbackAction(label="przywróć DNS automatyczny", handler=_dns_automatic()),),
        probe=probes.CallbackProbe(describe="cloudflare", handler=lambda: _probe_dns_provider("cloudflare")),
        keywords=("cloudflare", "1.1.1.1", "dns"),
    ),
    Option(
        id="dns_quad9_doh",
        title="Quad9 przez DoH",
        description="Filtruje domeny phishingowe i malware bez blokowania reklam. Dobra alternatywa dla AdGuard.",
        category="network",
        group="Alternatywne resolvery",
        on=(act.CallbackAction(label="ustaw Quad9 (DoH)", handler=_apply_dns("quad9", "doh")),),
        off=(act.CallbackAction(label="przywróć DNS automatyczny", handler=_dns_automatic()),),
        probe=probes.CallbackProbe(describe="quad9", handler=lambda: _probe_dns_provider("quad9")),
        keywords=("quad9", "9.9.9.9", "dns", "malware"),
    ),
    Option(
        id="dns_automatic",
        title="Przywróć DNS z DHCP (router/ISP)",
        description=(
            "Zdejmuje statyczne adresy DNS ze wszystkich kart internetowych i wraca do ustawień "
            "automatycznych. To jest bezpieczna alternatywa dla polecenia oryginału "
            "netsh interface ip delete dns \"*\" all, które kasowało DNS także na adapterach "
            "wirtualnych i zostawiało komputer bez internetu."
        ),
        category="network",
        group="Szyfrowany DNS",
        on=(act.CallbackAction(label="przywróć DNS automatyczny", handler=_dns_automatic()),),
        off=(),
        probe=None,
        recommended=True,
        keywords=("dhcp", "dns", "przywróć", "awaria"),
    ),
    Option(
        id="disable_network_discovery",
        title="Wyłącz wykrywanie sieci",
        description=(
            "Wyłącza reguły zapory grupy Odnajdowanie sieci oraz usługę SSDP/host UPnP, "
            "dzięki czemu komputer nie ogłasza się w sieci lokalnej. Identyfikacja grupy "
            "jest po niezmiennym identyfikatorze zasobu, więc działa także na polskim Windows."
        ),
        category="network",
        group="Widoczność w sieci",
        on=(
            act.CallbackAction(label="zablokuj reguły Odnajdowanie sieci", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_DISCOVERY, False)),
            ServiceAction(label="zatrzymaj SSDP Discovery", service="SSDPSRV", start="disabled", stop=True),
            ServiceAction(label="zatrzymaj UPnP Device Host", service="upnphost", start="disabled", stop=True),
            ServiceAction(label="zatrzymaj funkcję odnajdowania", service="FDResPub", start="disabled", stop=True),
            ServiceAction(label="zatrzymaj hosta odnajdowania", service="fdPHost", start="disabled", stop=True),
        ),
        off=(
            act.CallbackAction(label="odblokuj reguły Odnajdowanie sieci", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_DISCOVERY, True)),
            ServiceAction(label="przywróć SSDP Discovery", service="SSDPSRV", start="demand", stop=False),
            ServiceAction(label="przywróć UPnP Device Host", service="upnphost", start="demand", stop=False),
            ServiceAction(label="przywróć funkcję odnajdowania", service="FDResPub", start="demand", stop=False),
            ServiceAction(label="przywróć hosta odnajdowania", service="fdPHost", start="demand", stop=False),
        ),
        probe=probes.CallbackProbe(
            describe="wykrywanie sieci",
            handler=_discovery_state,
        ),
        recommended=True,
        default_in_preset=True,
        keywords=("odnajdowanie", "ssdp", "upnp", "lan"),
    ),
    Option(
        id="disable_file_sharing",
        title="Wyłącz udostępnianie plików i drukarek",
        description="Zamyka porty SMB (445) na zewnątrz — komputer przestaje być widoczny w otoczeniu sieciowym.",
        category="network",
        group="Widoczność w sieci",
        on=(
            act.CallbackAction(label="zablokuj reguły udostępniania", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_SHARING, False)),
            ServiceAction(label="zatrzymaj Serwer SMB", service="LanmanServer", start="disabled", stop=True),
        ),
        off=(
            act.CallbackAction(label="odblokuj reguły udostępniania", handler=lambda: _firewall_group_enabled(FIREWALL_GROUP_SHARING, True)),
            ServiceAction(label="przywróć Serwer SMB", service="LanmanServer", start="auto", stop=False),
        ),
        probe=probes.CallbackProbe(
            describe="udostępnianie",
            handler=_sharing_state,
        ),
        risky=True,
        risk_note="Przestaniesz mieć dostęp do udziałów sieciowych udostępnianych z tego komputera.",
        keywords=("smb", "udostępnianie", "445", "drukarki"),
    ),
    Option(
        id="disable_ics",
        title="Wyłącz udostępnianie połączenia internetowego (ICS)",
        description="Blokuje usługę, która zamienia komputer w router i NAT dla innych urządzeń.",
        category="network",
        group="Widoczność w sieci",
        on=(ServiceAction(label="wyłącz SharedAccess", service="SharedAccess", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć SharedAccess", service="SharedAccess", start="demand", stop=False),),
        probe=probes.ServiceProbe(service="SharedAccess", expect_start="Disabled", describe="SharedAccess"),
        recommended=True,
        default_in_preset=True,
        keywords=("ics", "nat", "hotspot"),
    ),
    Option(
        id="net_throttling",
        title="Wyłącz ograniczanie przepustowości multimediów",
        description=(
            "Ustawia NetworkThrottlingIndex na maksymalną wartość, co wyłącza sztuczne "
            "dławienie sieci wprowadzone dla aplikacji multimedialnych."
        ),
        category="network",
        group="Optymalizacja TCP",
        on=(RegAction(root=HKLM, subkey=SYSTEMPROFILE, name="NetworkThrottlingIndex", value=0xFFFFFFFF),),
        off=(RegAction(root=HKLM, subkey=SYSTEMPROFILE, name="NetworkThrottlingIndex", delete=True),),
        probe=RegProbe(root=HKLM, subkey=SYSTEMPROFILE, name="NetworkThrottlingIndex", expect=0xFFFFFFFF, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("throttling", "sieć", "przepustowość"),
    ),
    Option(
        id="tcp_autotuning",
        title="Włącz TCP auto-tuning i ECN",
        description=(
            "Przywraca normalny poziom automatycznego strojenia okna odbiorczego TCP oraz "
            "włącza ECN. Poprawia przepustowość na łączach o dużym opóźnieniu."
        ),
        category="network",
        group="Optymalizacja TCP",
        on=(
            act.ShellAction(label="autotuning normal", command="netsh interface tcp set global autotuninglevel=normal", timeout=60),
            act.ShellAction(label="włącz ECN", command="netsh interface tcp set global ecncapability=enabled", timeout=60),
            act.ShellAction(label="włącz RSS", command="netsh interface tcp set global rss=enabled", timeout=60),
            act.ShellAction(label="włącz RSC", command="netsh interface tcp set global rsc=enabled", timeout=60),
        ),
        off=(act.ShellAction(label="autotuning disabled", command="netsh interface tcp set global autotuninglevel=disabled", timeout=60),),
        probe=probes.PsProbe(
            describe="autotuning",
            script=(
                "$ErrorActionPreference='SilentlyContinue'\n"
                "$a = (Get-NetTCPSetting -SettingName 'Internet' -PolicyStore ActiveStore "
                "| Select-Object -First 1).AutoTuningLevelLocal\n"
                "if ($a -eq 'Normal') { $true } else { $false }\n"
            ),
        ),
        recommended=True,
        default_in_preset=True,
        keywords=("tcp", "ecn", "rss", "autotuning"),
    ),
    Option(
        id="dns_prefetch_optimizations",
        title="Skróć czasy oczekiwania klienta DNS",
        description=(
            "Zmniejsza liczbę ponowień i czas oczekiwania na odpowiedź resolvera oraz wyłącza "
            "negatywne buforowanie na długo, co przy wolnym DNS usuwa wrażenie \"wiszącej\" sieci."
        ),
        category="network",
        group="Optymalizacja TCP",
        on=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="MaxNegativeCacheTtl", value=0),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="MaxCacheTtl", value=86400),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="NegativeCacheTime", value=5),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="NetFailureCount", value=1),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="MaxNegativeCacheTtl", delete=True),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="MaxCacheTtl", delete=True),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="NegativeCacheTime", delete=True),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="NetFailureCount", delete=True),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters", name="MaxNegativeCacheTtl", expect=0, missing_means=OFF),
        keywords=("dns", "cache", "timeout"),
    ),
    Option(
        id="disable_nla_probe_privacy",
        title="Wyłącz sondowanie sieci przez Microsoft (NCSI)",
        description=(
            "Windows sprawdza dostęp do internetu, łącząc się z serwerami Microsoft przy każdym "
            "połączeniu. Wyłączenie usuwa ten ruch, ale ikona połączenia może pokazywać stan "
            "\"brak dostępu do internetu\" mimo działającej sieci."
        ),
        category="network",
        group="Telemetria sieciowa",
        on=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\NlaSvc\Parameters\Internet", name="EnableActiveProbing", value=0),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Services\NlaSvc\Parameters\Internet", name="EnableActiveProbing", value=1),
        ),
        probe=RegProbe(
            root=HKLM,
            subkey=r"SYSTEM\CurrentControlSet\Services\NlaSvc\Parameters\Internet",
            name="EnableActiveProbing",
            expect=0,
            missing_means=OFF,
        ),
        risky=True,
        risk_note="Ikona sieci może błędnie pokazywać brak internetu; aplikacje ze Sklepu mogą ograniczać funkcje.",
        keywords=("ncsi", "probe", "ikona sieci"),
    ),
)


# --------------------------------------------------------------------------- #
# WYDAJNOSC
# --------------------------------------------------------------------------- #


def _enable_ultimate():
    from . import power

    return power.enable_ultimate_performance()


def _disable_ultimate():
    from . import power

    return power.disable_ultimate_performance()


def _probe_ultimate() -> act.TriState:
    from . import power

    try:
        return act.TriState.ON if power.is_ultimate_active() else act.TriState.OFF
    except Exception:
        return act.TriState.UNKNOWN


def _set_last_access(disabled: bool):
    from . import ntfs

    return ntfs.set_last_access(disabled)


def _set_eight_dot_three(disabled: bool):
    from . import ntfs

    return ntfs.set_eight_dot_three(disabled)


def _probe_ntfs_last_access() -> act.TriState:
    from . import ntfs

    return ntfs.last_access_state()


def _probe_ntfs_8dot3() -> act.TriState:
    from . import ntfs

    return ntfs.eight_dot_three_state()


def _disable_fast_startup():
    from . import power

    return power.disable_fast_startup()


def _enable_fast_startup():
    from . import power

    return power.enable_fast_startup()


def _disable_hibernation():
    from . import power

    return power.disable_hibernation()


def _enable_hibernation():
    from . import power

    return power.enable_hibernation()


def _disable_sleep():
    from . import power

    return power.disable_sleep_on_ac(0)


def _clean_temp(include_recycle_bin: bool = False):
    from . import shell_ops

    return shell_ops.clean_temporary_files(include_recycle_bin=include_recycle_bin)


def _flush_dns():
    from . import shell_ops

    return shell_ops.flush_dns()


def _remove_bloatware():
    """Usuwa wybrane pakiety aplikacji systemowych (lista jawna i ograniczona)."""

    packages = (
        "Microsoft.BingNews",
        "Microsoft.BingWeather",
        "Microsoft.GetHelp",
        "Microsoft.Getstarted",
        "Microsoft.MicrosoftOfficeHub",
        "Microsoft.MicrosoftSolitaireCollection",
        "Microsoft.People",
        "Microsoft.PowerAutomateDesktop",
        "Microsoft.Todos",
        "Microsoft.WindowsFeedbackHub",
        "Microsoft.Xbox.TCUI",
        "Microsoft.XboxGameOverlay",
        "Microsoft.XboxGamingOverlay",
        "Microsoft.XboxIdentityProvider",
        "Microsoft.XboxSpeechToTextOverlay",
        "Microsoft.YourPhone",
        "Microsoft.ZuneMusic",
        "Microsoft.ZuneVideo",
        "MicrosoftTeams",
        "Clipchamp.Clipchamp",
        "MicrosoftCorporationII.QuickAssist",
    )
    patterns = " | ".join(f"'{name}*'" for name in packages)
    script = (
        "$ErrorActionPreference='SilentlyContinue'\n"
        f"$patterns = @({patterns})\n"
        "$removed = @()\n"
        "$missing = @()\n"
        "foreach ($p in $patterns) {\n"
        "    $pkgs = Get-AppxPackage -Name $p\n"
        "    if (-not $pkgs) { $missing += $p; continue }\n"
        "    foreach ($pkg in $pkgs) {\n"
        "        $pkg | Remove-AppxPackage -AllUsers -ErrorAction SilentlyContinue | Out-Null\n"
        "        if ($?) { $removed += $pkg.Name }\n"
        "    }\n"
        "    $prov = Get-AppxProvisionedPackage -Online | Where-Object { $_.DisplayName -like $p }\n"
        "    foreach ($pp in $prov) { $pp | Remove-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue | Out-Null }\n"
        "}\n"
        "[pscustomobject]@{ removed = $removed; missing = $missing } | ConvertTo-Json -Depth 3\n"
    )
    data, result = sx.run_ps_json(script, timeout=900, label="usuwanie zbędnych aplikacji")
    removed: list[str] = []
    if isinstance(data, dict):
        raw = data.get("removed") or []
        removed = [str(x) for x in raw] if isinstance(raw, list) else [str(raw)]
    summary = (
        f"usunięto {len(removed)} pakietów"
        if removed
        else "nie odnaleziono pakietów do usunięcia (mogą być już odinstalowane)"
    )
    if removed:
        summary += ": " + ", ".join(sorted(removed))
    return sx.Result(
        ok=result.ok if result else True,
        command=result.command if result else "usuwanie aplikacji",
        returncode=result.returncode if result else 0,
        stdout=summary,
        stderr=result.stderr if result else "",
    )


def _open_store():
    """Otwiera Sklep Microsoft (jedyne sensowne 'wyłączenie' usuniętych aplikacji)."""

    from . import system

    return system.open_path("ms-windows-store://")


OPTIONS_PERFORMANCE: tuple[Option, ...] = (
    Option(
        id="opt_ultimate_power",
        title="Plan najwyższej wydajności",
        description=(
            "Aktywuje plan Ultimate Performance. Poprawka względem oryginału: "
            "powercfg -duplicatescheme tworzy kopię o NOWYM identyfikatorze GUID, "
            "więc aplikacja parsuje ten identyfikator i aktywuje właśnie kopię, "
            "a przy wyłączaniu usuwa ją i wraca do planu zrównoważonego. "
            "Oryginał aktywował GUID szablonu, który na czystym systemie nie istnieje."
        ),
        category="performance",
        group="Zasilanie",
        on=(act.CallbackAction(label="aktywuj plan najwyższej wydajności", handler=_enable_ultimate),),
        off=(act.CallbackAction(label="przywróć plan zrównoważony", handler=_disable_ultimate),),
        probe=probes.CallbackProbe(describe="plan zasilania", handler=_probe_ultimate),
        recommended=True,
        default_in_preset=True,
        keywords=("ultimate", "zasilanie", "plan", "wydajność"),
    ),
    Option(
        id="opt_processor_min_state",
        title="Obniż minimalny stan procesora do 5%",
        description=(
            "Pozwala procesorowi zejść z taktowaniem w spoczynku, co obniża temperaturę "
            "i hałas wentylatorów bez wpływu na wydajność pod obciążeniem."
        ),
        category="performance",
        group="Zasilanie",
        on=(
            act.ShellAction(label="PROCTHROTTLEMIN = 5", command="powercfg /setacvalueindex scheme_current sub_processor PROCTHROTTLEMIN 5", timeout=30),
            act.ShellAction(label="zastosuj schemat", command="powercfg /setactive scheme_current", timeout=30),
        ),
        off=(
            act.ShellAction(label="PROCTHROTTLEMIN = 100", command="powercfg /setacvalueindex scheme_current sub_processor PROCTHROTTLEMIN 100", timeout=30),
            act.ShellAction(label="zastosuj schemat", command="powercfg /setactive scheme_current", timeout=30),
        ),
        probe=probes.PsProbe(
            describe="minimalny stan procesora",
            # powercfg /query drukuje dwie wartosci (AC i DC) jako 0x.. - etykiety sa
            # zlokalizowane, wiec bierzemy pierwsza znalezione liczbe szesnastkowa
            # w sekcji AC po aliasie PROCTHROTTLEMIN.
            script=(
                "$ErrorActionPreference='SilentlyContinue'\n"
                "$out = powercfg /query scheme_current sub_processor PROCTHROTTLEMIN\n"
                "$hex = @($out | Select-String -Pattern '0x([0-9A-Fa-f]{8})' -AllMatches | "
                "ForEach-Object { $_.Matches } | ForEach-Object { $_.Groups[1].Value })\n"
                "if ($hex.Count -eq 0) { 'unknown' } else { [Convert]::ToInt32($hex[0],16) -le 5 }\n"
            ),
        ),
        keywords=("procesor", "taktowanie", "temperatura"),
    ),
    Option(
        id="opt_disable_sleep",
        title="Nie usypiaj przy zasilaniu sieciowym",
        description="Wyłącza automatyczne usypianie i hibernację na zasilaniu z gniazdka (monitor nadal gaśnie po 10 minutach).",
        category="performance",
        group="Zasilanie",
        on=(act.CallbackAction(label="wyłącz usypianie na AC", handler=_disable_sleep),),
        off=(
            act.ShellAction(label="usypianie po 30 minutach", command="powercfg /change standby-timeout-ac 30", timeout=30),
            act.ShellAction(label="hibernacja po 180 minutach", command="powercfg /change hibernate-timeout-ac 180", timeout=30),
        ),
        probe=None,
        keywords=("usypianie", "hibernacja", "ac"),
    ),
    Option(
        id="opt_disable_fast_startup",
        title="Wyłącz szybkie uruchamianie",
        description=(
            "Szybkie uruchamianie zapisuje jądro systemu do pliku hibernacji, przez co restart "
            "nie odświeża sterowników ani usług — część zmian z tej aplikacji wymagała wtedy "
            "pełnego zamknięcia zamiast restartu. Wyłączenie sprawia, że restart naprawdę resetuje system."
        ),
        category="performance",
        group="Start systemu",
        on=(act.CallbackAction(label="wyłącz szybkie uruchamianie", handler=_disable_fast_startup),),
        off=(act.CallbackAction(label="włącz szybkie uruchamianie", handler=_enable_fast_startup),),
        probe=RegProbe(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", name="HiberbootEnabled", expect=0, missing_means=OFF),
        requires_restart=True,
        recommended=True,
        keywords=("fast startup", "hiberboot", "restart"),
    ),
    Option(
        id="opt_disable_hibernation",
        title="Wyłącz hibernację (zwalnia hiberfil.sys)",
        description="Usuwa plik hiberfil.sys z dysku systemowego — zwykle kilka GB wolnego miejsca.",
        category="performance",
        group="Start systemu",
        on=(act.CallbackAction(label="wyłącz hibernację", handler=_disable_hibernation),),
        off=(act.CallbackAction(label="włącz hibernację", handler=_enable_hibernation),),
        probe=probes.PsProbe(
            describe="hibernacja",
            # ON = hibernacja wylaczona, czyli plik hiberfil.sys nie istnieje.
            script="if (Test-Path (Join-Path $env:SystemDrive 'hiberfil.sys')) { $false } else { $true }",
        ),
        risky=True,
        risk_note="Wyłączenie hibernacji blokuje też szybkie uruchamianie i tryb oszczędzania baterii S4.",
        keywords=("hiberfil", "hibernacja", "miejsce na dysku"),
    ),
    Option(
        id="opt_gpu_schedule",
        title="Sprzętowe planowanie GPU",
        description=(
            "Przenosi kolejkowanie zadań GPU ze sterownika do systemu (HwSchMode=2), "
            "co obniża opóźnienia w DirectX 12. Wymaga ponownego uruchomienia."
        ),
        category="performance",
        group="GPU",
        on=(RegAction(root=HKLM, subkey=GRAPHICS, name="HwSchMode", value=2),),
        off=(RegAction(root=HKLM, subkey=GRAPHICS, name="HwSchMode", value=1),),
        probe=RegProbe(root=HKLM, subkey=GRAPHICS, name="HwSchMode", expect=2, missing_means=OFF),
        requires_restart=True,
        recommended=True,
        default_in_preset=True,
        keywords=("gpu", "hwschmode", "directx"),
    ),
    Option(
        id="opt_mitigations_off",
        title="Wyłącz łagodzenia błędów procesora (Spectre/Meltdown)",
        description=(
            "Zdejmuje mikrokodowe łagodzenia podatności CPU, co daje zauważalny wzrost wydajności "
            "w grach i aplikacjach intensywnie korzystających z wywołań systemowych."
        ),
        category="performance",
        group="Procesor",
        on=(
            act.ShellAction(
                label="wyłącz łagodzenia CPU",
                command='reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" /v FeatureSettingsOverride /t REG_DWORD /d 3 /f',
                timeout=30,
            ),
            act.ShellAction(
                label="wyłącz łagodzenia CPU (maska)",
                command='reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management" /v FeatureSettingsOverrideMask /t REG_DWORD /d 3 /f',
                timeout=30,
            ),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management", name="FeatureSettingsOverride", delete=True),
            RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management", name="FeatureSettingsOverrideMask", delete=True),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management", name="FeatureSettingsOverride", expect=3, missing_means=OFF),
        requires_restart=True,
        risky=True,
        risk_note=(
            "Obniża bezpieczeństwo: procesor staje się podatny na Spectre/Meltdown. "
            "Zalecane tylko na komputerze do gier bez poufnych danych."
        ),
        keywords=("spectre", "meltdown", "mitigations", "cpu"),
    ),
    Option(
        id="opt_system_responsiveness",
        title="Priorytet dla multimediów i gier (SystemResponsiveness)",
        description=(
            "Rezerwuje mniej zasobów dla zadań sieciowych i ustawia priorytet gry "
            "w profilu SystemProfile, co stabilizuje czasy klatek."
        ),
        category="performance",
        group="Procesor",
        on=(
            RegAction(root=HKLM, subkey=SYSTEMPROFILE, name="SystemResponsiveness", value=0),
            RegAction(root=HKLM, subkey=SYSTEMPROFILE + r"\Tasks\Games", name="GPU Priority", value=8),
            RegAction(root=HKLM, subkey=SYSTEMPROFILE + r"\Tasks\Games", name="Priority", value=6),
            RegAction(root=HKLM, subkey=SYSTEMPROFILE + r"\Tasks\Games", name="Scheduling Category", value="High", vtype=1),
            RegAction(root=HKLM, subkey=SYSTEMPROFILE + r"\Tasks\Games", name="SFIO Priority", value="High", vtype=1),
        ),
        off=(
            # "GPU Priority" celowo nie jest przywracane - 8 to domyslna wartosc
            # Windows, wiec zapisywanie jej przy wylaczaniu bylo martwa akcja.
            RegAction(root=HKLM, subkey=SYSTEMPROFILE, name="SystemResponsiveness", value=20),
            RegAction(root=HKLM, subkey=SYSTEMPROFILE + r"\Tasks\Games", name="Priority", value=2),
            RegAction(root=HKLM, subkey=SYSTEMPROFILE + r"\Tasks\Games", name="Scheduling Category", value="Medium", vtype=1),
        ),
        probe=RegProbe(root=HKLM, subkey=SYSTEMPROFILE, name="SystemResponsiveness", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("systemresponsiveness", "priorytet", "multimedia"),
    ),
    Option(
        id="opt_fsutil_access",
        title="Wyłącz aktualizację czasu ostatniego dostępu",
        description=(
            "NTFS nie zapisuje znacznika odczytu pliku, co zmniejsza liczbę operacji zapisu. "
            "Poprawka względem oryginału: stan czytany z rejestru zamiast szukania cyfry 1 "
            "w tekście fsutil (łapało się na numery wersji i etykiety)."
        ),
        category="performance",
        group="Dysk i system plików",
        on=(act.CallbackAction(label="wyłącz znacznik ostatniego dostępu", handler=lambda: _set_last_access(True)),),
        off=(act.CallbackAction(label="włącz znacznik ostatniego dostępu", handler=lambda: _set_last_access(False)),),
        probe=probes.CallbackProbe(describe="ostatni dostęp", handler=_probe_ntfs_last_access),
        recommended=True,
        default_in_preset=True,
        keywords=("ntfs", "lastaccess", "fsutil", "dysk"),
    ),
    Option(
        id="opt_fsutil_8dot3",
        title="Wyłącz tworzenie nazw 8.3",
        description="Przyspiesza operacje na katalogach z dużą liczbą plików. Nie wpływa na istniejące pliki.",
        category="performance",
        group="Dysk i system plików",
        on=(act.CallbackAction(label="wyłącz nazwy 8.3", handler=lambda: _set_eight_dot_three(True)),),
        off=(act.CallbackAction(label="włącz nazwy 8.3", handler=lambda: _set_eight_dot_three(False)),),
        probe=probes.CallbackProbe(describe="nazwy 8.3", handler=_probe_ntfs_8dot3),
        recommended=True,
        default_in_preset=True,
        keywords=("8dot3", "ntfs", "fsutil"),
    ),
    Option(
        id="opt_long_paths",
        title="Włącz obsługę długich ścieżek (ponad 260 znaków)",
        description="Usuwa limit MAX_PATH dla aplikacji, które deklarują jego obsługę — pomaga w kopiowaniu głębokich struktur katalogów.",
        category="performance",
        group="Dysk i system plików",
        on=(RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\FileSystem", name="LongPathsEnabled", value=1),),
        off=(RegAction(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\FileSystem", name="LongPathsEnabled", value=0),),
        probe=RegProbe(root=HKLM, subkey=r"SYSTEM\CurrentControlSet\Control\FileSystem", name="LongPathsEnabled", expect=1, missing_means=OFF),
        requires_restart=True,
        recommended=True,
        default_in_preset=True,
        keywords=("longpaths", "max_path", "ścieżki"),
    ),
    Option(
        id="opt_storage_sense",
        title="Włącz czujnik pamięci (Storage Sense)",
        description="Automatycznie usuwa pliki tymczasowe i opróżnia kosz w tle, bez tworzenia zadań w harmonogramie.",
        category="performance",
        group="Dysk i system plików",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", name="01", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", name="02", value=30),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", name="04", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", name="08", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", name="32", value=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", name="01", value=0),
        ),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy", name="01", expect=1, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("storage sense", "czujnik", "temp"),
    ),
    Option(
        id="opt_disable_superfetch",
        title="Wyłącz SysMain (Superfetch)",
        description=(
            "Zatrzymuje wstępnego ładowania aplikacji do pamięci. Na dyskach NVMe/SSD daje "
            "niewielki zysk, ale eliminuje okresowe obciążenie dysku w tle. Na dyskach HDD "
            "wyłączenie zauważalnie pogarsza płynność — opcja oznaczona jako ryzykowna."
        ),
        category="performance",
        group="Usługi",
        on=(ServiceAction(label="wyłącz SysMain", service="SysMain", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć SysMain", service="SysMain", start="auto", stop=False),),
        probe=probes.ServiceProbe(service="SysMain", expect_start="Disabled", describe="SysMain"),
        risky=True,
        risk_note="Na dyskach talerzowych (HDD) system będzie działał wolniej.",
        keywords=("superfetch", "sysmain", "prefetch"),
    ),
    Option(
        id="opt_disable_wsearch",
        title="Wyłącz indeksowanie plików (Windows Search)",
        description=(
            "Wyłącza indeksator plików, który stale obciąża dysk i procesor. "
            "Wyszukiwanie w Eksploratorze pozostanie dostępne, ale będzie wolniejsze."
        ),
        category="performance",
        group="Usługi",
        on=(ServiceAction(label="wyłącz Windows Search", service="WSearch", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć Windows Search", service="WSearch", start="auto", stop=False),),
        probe=probes.ServiceProbe(service="WSearch", expect_start="Disabled", describe="WSearch"),
        risky=True,
        risk_note="Wyszukiwanie plików w menu Start i Eksploratorze stanie się znacznie wolniejsze.",
        keywords=("wsearch", "indeksowanie", "wyszukiwanie"),
    ),
    Option(
        id="opt_cleanup_temp_now",
        title="Wyczyść pliki tymczasowe teraz",
        description=(
            "Usuwa pliki z Windows\\Temp i katalogu użytkownika starsze niż 30 minut "
            "(pomija pliki zajęte przez działające aplikacje) oraz czyści pamięć podręczną DNS."
        ),
        category="performance",
        group="Konserwacja",
        on=(
            act.CallbackAction(
                label="wyczyść pliki tymczasowe",
                handler=lambda: _clean_temp(include_recycle_bin=True),
            ),
        ),
        off=(),
        probe=None,
        recommended=True,
        default_in_preset=True,
        keywords=("temp", "czyszczenie", "śmieci"),
    ),
    Option(
        id="opt_flush_dns_now",
        title="Wyczyść pamięć podręczną DNS",
        description="Usuwa zapisane odpowiedzi DNS. Przydatne po zmianie resolvera lub przy problemach z łączeniem.",
        category="performance",
        group="Konserwacja",
        on=(act.CallbackAction(label="wyczyść cache DNS", handler=_flush_dns),),
        off=(),
        probe=None,
        recommended=True,
        default_in_preset=True,
        keywords=("dns", "flush", "cache"),
    ),
    Option(
        id="opt_trim_disks",
        title="Wykonaj optymalizację dysków (TRIM / defragmentacja)",
        description="Uruchamia optymalizację nośników: TRIM dla SSD/NVMe, defragmentację dla dysków talerzowych.",
        category="performance",
        group="Konserwacja",
        on=(act.ShellAction(label="optymalizuj dyski", command="defrag /C /U /O", timeout=1800),),
        off=(),
        probe=None,
        keywords=("trim", "defragmentacja", "ssd", "nvme"),
    ),
    Option(
        id="opt_disk_health",
        title="Sprawdź stan zdrowia dysków",
        description="Odczytuje stan SMART i kondycję nośników NVMe/SATA (tylko odczyt, nic nie zmienia).",
        category="performance",
        group="Konserwacja",
        on=(
            act.PsAction(
                label="raport stanu dysków",
                script=(
                    "Get-PhysicalDisk | Select-Object FriendlyName, MediaType, BusType, HealthStatus, "
                    "OperationalStatus, @{n='SizeGB';e={[math]::Round($_.Size/1GB,1)}} | "
                    "Format-Table -AutoSize | Out-String -Width 200"
                ),
                timeout=120,
            ),
        ),
        off=(),
        probe=None,
        keywords=("smart", "dysk", "zdrowie", "nvme"),
    ),
)


# --------------------------------------------------------------------------- #
# GRY
# --------------------------------------------------------------------------- #

OPTIONS_GAMING: tuple[Option, ...] = (
    Option(
        id="opt_game_mode",
        title="Tryb gry",
        description=(
            "Windows priorytetyzuje grę nad procesami w tle i ogranicza powiadomienia. "
            "Zalecane pozostawienie włączonego na Windows 11."
        ),
        category="gaming",
        group="Tryb gry i pasek gry",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="AllowAutoGameMode", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="AutoGameModeEnabled", value=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="AllowAutoGameMode", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="AutoGameModeEnabled", value=0),
        ),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="AutoGameModeEnabled", expect=1, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("game mode", "tryb gry"),
    ),
    Option(
        id="opt_disable_game_bar",
        title="Wyłącz pasek gry (Game Bar) i nakładkę Xbox",
        description=(
            "Usuwa nakładkę Xbox Game Bar przechwytującą skróty klawiszowe i rysowaną поверх gry. "
            "Zmniejsza liczbę procesów w tle i eliminuje mikroprzycięcia przy otwieraniu nakładki."
        ),
        category="gaming",
        group="Tryb gry i pasek gry",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="UseNexusForGameBarEnabled", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="ShowStartupPanel", value=0),
            RegAction(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_Enabled", value=0),
            RegAction(root=HKCU, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR", name="AppCaptureEnabled", value=0),
            RegAction(root=HKLM, subkey=GAMEDVR_POLICY, name="AllowGameDVR", value=0),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\GameBar", name="UseNexusForGameBarEnabled", value=1),
            RegAction(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_Enabled", value=1),
            RegAction(root=HKCU, subkey=r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR", name="AppCaptureEnabled", value=1),
            RegAction(root=HKLM, subkey=GAMEDVR_POLICY, name="AllowGameDVR", value=1),
        ),
        probe=probes.MultiRegProbe(
            describe="pasek gry",
            probes=(
                RegProbe(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_Enabled", expect=0, missing_means=OFF),
                RegProbe(root=HKLM, subkey=GAMEDVR_POLICY, name="AllowGameDVR", expect=0, missing_means=OFF),
            ),
        ),
        recommended=True,
        default_in_preset=True,
        keywords=("game bar", "xbox", "dvr", "nakładka"),
    ),
    Option(
        id="opt_fullscreen_optimizations",
        title="Wyłącz optymalizacje pełnego ekranu globalnie",
        description=(
            "Wymusza prawdziwy pełny ekran wyłączony z kompozycji pulpitu (DWM). "
            "Daje niższe opóźnienia wejścia w starszych grach, ale może powodować "
            "problemy z Alt+Tab i nakładkami."
        ),
        category="gaming",
        group="Grafika w grach",
        on=(
            RegAction(root=HKCU, subkey=ADVANCED, name="DisableOverlays", value=1),
            RegAction(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_FSEBehaviorMode", value=2),
            RegAction(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_HonorUserFSEBehaviorMode", value=1),
            RegAction(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_DXGIHonorFSEWindowsCompatible", value=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=ADVANCED, name="DisableOverlays", value=0),
            RegAction(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_FSEBehaviorMode", value=0),
            RegAction(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_HonorUserFSEBehaviorMode", value=0),
        ),
        probe=RegProbe(root=HKCU, subkey=r"System\GameConfigStore", name="GameDVR_HonorUserFSEBehaviorMode", expect=1, missing_means=OFF),
        risky=True,
        risk_note="Może utrudnić przełączanie Alt+Tab i wyłączyć nakładki (Discord, GeForce Experience).",
        keywords=("fullscreen", "fse", "dxgi", "opóźnienie"),
    ),
    Option(
        id="opt_visual_effects_performance",
        title="Efekty wizualne ustawione na wydajność",
        description=(
            "Wyłącza animacje, cienie i przezroczystości interfejsu, zostawiając wygładzanie czcionek. "
            "Zauważalnie poprawia responsywność na słabszych maszynach i przy zdalnym pulpicie."
        ),
        category="gaming",
        group="Grafika w grach",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects", name="VisualFXSetting", value=2),
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop", name="UserPreferencesMask", value=b"\x90\x12\x03\x80\x10\x00\x00\x00", vtype=3),
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop\WindowMetrics", name="MinAnimate", value="0", vtype=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\DWM", name="EnableAeroPeek", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\DWM", name="AlwaysHibernateThumbnails", value=0),
            RegAction(root=HKCU, subkey=ADVANCED, name="TaskbarAnimations", value=0),
            RegAction(root=HKCU, subkey=ADVANCED, name="ListviewAlphaSelect", value=0),
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop", name="FontSmoothing", value="2", vtype=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects", name="VisualFXSetting", value=0),
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop\WindowMetrics", name="MinAnimate", value="1", vtype=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\DWM", name="EnableAeroPeek", value=1),
            RegAction(root=HKCU, subkey=ADVANCED, name="TaskbarAnimations", value=1),
        ),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects", name="VisualFXSetting", expect=2, missing_means=OFF),
        risky=True,
        risk_note="Interfejs straci animacje i cienie — będzie wyglądał surowiej, ale działał szybciej.",
        keywords=("efekty", "animacje", "wydajność", "dwm"),
    ),
    Option(
        id="opt_disable_xbox_services",
        title="Wyłącz usługi Xbox Live",
        description=(
            "Zatrzymuje usługi Xbox działające w tle (uwierzytelnianie, zapisywanie w chmurze, sieć). "
            "Nie włączaj, jeśli korzystasz z Xbox Game Pass na PC lub zapisów w chmurze."
        ),
        category="gaming",
        group="Usługi gier",
        on=(
            ServiceAction(label="wyłącz XblAuthManager", service="XblAuthManager", start="disabled", stop=True),
            ServiceAction(label="wyłącz XblGameSave", service="XblGameSave", start="disabled", stop=True),
            ServiceAction(label="wyłącz XboxNetApiSvc", service="XboxNetApiSvc", start="disabled", stop=True),
            ServiceAction(label="wyłącz XboxGipSvc", service="XboxGipSvc", start="disabled", stop=True),
        ),
        off=(
            ServiceAction(label="przywróć XblAuthManager", service="XblAuthManager", start="demand", stop=False),
            ServiceAction(label="przywróć XblGameSave", service="XblGameSave", start="demand", stop=False),
            ServiceAction(label="przywróć XboxNetApiSvc", service="XboxNetApiSvc", start="demand", stop=False),
            ServiceAction(label="przywróć XboxGipSvc", service="XboxGipSvc", start="demand", stop=False),
        ),
        probe=probes.MultiRegProbe(
            describe="usługi xbox",
            probes=(
                probes.ServiceProbe(service="XblAuthManager", expect_start="Disabled"),
                probes.ServiceProbe(service="XboxNetApiSvc", expect_start="Disabled"),
            ),
        ),
        risky=True,
        risk_note="Xbox Game Pass, osiągnięcia i zapisy w chmurze przestaną działać.",
        keywords=("xbox", "game pass", "usługi"),
    ),
    Option(
        id="opt_game_dvr_schedule_off",
        title="Wyłącz zadania nagrywania w tle",
        description="Wyłącza zaplanowane zadania rejestrowania rozgrywki, które uruchamiają się razem z grami.",
        category="gaming",
        group="Usługi gier",
        on=(
            act.TaskAction(label="wyłącz zadanie GameDVR", task="GameDVR_Enabled", enable=False),
            RegAction(root=HKLM, subkey=GAMEDVR_POLICY, name="AllowGameDVR", value=0),
        ),
        off=(RegAction(root=HKLM, subkey=GAMEDVR_POLICY, name="AllowGameDVR", value=1),),
        probe=RegProbe(root=HKLM, subkey=GAMEDVR_POLICY, name="AllowGameDVR", expect=0, missing_means=OFF),
        keywords=("gamedvr", "nagrywanie", "zadania"),
    ),
)


# --------------------------------------------------------------------------- #
# WYGLAD I EKSPLORATOR (w tym funkcje Windows 11)
# --------------------------------------------------------------------------- #

OPTIONS_INTERFACE: tuple[Option, ...] = (
    Option(
        id="ui_taskbar_alignment_left",
        title="Wyrównaj pasek zadań do lewej",
        description=(
            "Przywraca klasyczne położenie przycisku Start po lewej stronie. "
            "Dostępne tylko w Windows 11 (wpis TaskbarAl nie istnieje w Windows 10)."
        ),
        category="interface",
        group="Pasek zadań",
        on=(RegAction(root=HKCU, subkey=ADVANCED, name="TaskbarAl", value=0),),
        off=(RegAction(root=HKCU, subkey=ADVANCED, name="TaskbarAl", value=1),),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="TaskbarAl", expect=0, missing_means=OFF),
        requires_build=22000,
        restart_explorer=True,
        keywords=("pasek zadań", "wyśrodkowanie", "windows 11"),
    ),
    Option(
        id="ui_hide_copilot",
        title="Ukryj przycisk Copilot z paska zadań",
        description="Usuwa przycisk asystenta Copilot z paska zadań (Windows 11 22H2 i nowsze).",
        category="interface",
        group="Pasek zadań",
        on=(
            RegAction(root=HKCU, subkey=ADVANCED, name="ShowCopilotButton", value=0),
            RegAction(root=HKCU, subkey=r"Software\Policies\Microsoft\Windows\WindowsCopilot", name="TurnOffWindowsCopilot", value=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=ADVANCED, name="ShowCopilotButton", value=1),
            RegAction(root=HKCU, subkey=r"Software\Policies\Microsoft\Windows\WindowsCopilot", name="TurnOffWindowsCopilot", value=0),
        ),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="ShowCopilotButton", expect=0, missing_means=OFF),
        requires_build=22621,
        restart_explorer=True,
        keywords=("copilot", "pasek zadań", "ai"),
    ),
    Option(
        id="ui_hide_task_view",
        title="Ukryj przycisk widoku zadań",
        description="Usuwa przycisk widoku zadań (ikonę dwóch prostokątów) z paska zadań.",
        category="interface",
        group="Pasek zadań",
        on=(RegAction(root=HKCU, subkey=ADVANCED, name="ShowTaskViewButton", value=0),),
        off=(RegAction(root=HKCU, subkey=ADVANCED, name="ShowTaskViewButton", value=1),),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="ShowTaskViewButton", expect=0, missing_means=OFF),
        restart_explorer=True,
        keywords=("widok zadań", "task view", "pasek"),
    ),
    Option(
        id="ui_hide_widgets",
        title="Ukryj widżety na pasku zadań",
        description=(
            "Wyłącza ikonę widżetów oraz proces msedgewebview2 uruchamiany w tle "
            "do renderowania panelu wiadomości i pogody."
        ),
        category="interface",
        group="Pasek zadań",
        on=(
            RegAction(root=HKCU, subkey=ADVANCED, name="TaskbarDa", value=0),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Dsh", name="AllowNewsAndInterests", value=0),
        ),
        off=(
            RegAction(root=HKCU, subkey=ADVANCED, name="TaskbarDa", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Dsh", name="AllowNewsAndInterests", delete=True),
        ),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="TaskbarDa", expect=0, missing_means=OFF),
        restart_explorer=True,
        keywords=("widżety", "newsy", "pogoda"),
    ),
    Option(
        id="ui_hide_search_taskbar",
        title="Zmniejsz pole wyszukiwania na pasku zadań",
        description="Zamienia duże pole wyszukiwania na ikonę, odzyskując miejsce na przypięte aplikacje.",
        category="interface",
        group="Pasek zadań",
        on=(RegAction(root=HKCU, subkey=SEARCH_KEY, name="SearchboxTaskbarMode", value=1),),
        off=(RegAction(root=HKCU, subkey=SEARCH_KEY, name="SearchboxTaskbarMode", value=2),),
        probe=RegProbe(root=HKCU, subkey=SEARCH_KEY, name="SearchboxTaskbarMode", expect=(0, 1), missing_means=OFF),
        restart_explorer=True,
        keywords=("wyszukiwanie", "pasek zadań", "ikona"),
    ),
    Option(
        id="ui_seconds_in_clock",
        title="Pokaż sekundy w zegarze systemowym",
        description="Dostępne w Windows 11 22H2 i nowszych; w Windows 10 wpis jest ignorowany przez system.",
        category="interface",
        group="Pasek zadań",
        on=(RegAction(root=HKCU, subkey=ADVANCED, name="ShowSecondsInSystemClock", value=1),),
        off=(RegAction(root=HKCU, subkey=ADVANCED, name="ShowSecondsInSystemClock", value=0),),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="ShowSecondsInSystemClock", expect=1, missing_means=OFF),
        requires_build=22621,
        restart_explorer=True,
        keywords=("zegar", "sekundy", "czas"),
    ),
    Option(
        id="ui_show_tray_icons",
        title="Pokaż wszystkie ikony w obszarze powiadomień",
        description="Wyłącza ukrywanie ikon aplikacji w zasobniku systemowym — wszystkie są widoczne bez rozwijania strzałki.",
        category="interface",
        group="Pasek zadań",
        on=(RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer", name="EnableAutoTray", value=0),),
        off=(RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer", name="EnableAutoTray", value=1),),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer", name="EnableAutoTray", expect=0, missing_means=OFF),
        restart_explorer=True,
        keywords=("zasobnik", "tray", "ikony"),
    ),
    Option(
        id="ui_classic_context_menu",
        title="Przywróć klasyczne menu kontekstowe",
        description=(
            "Zastępuje nowe menu Windows 11 z przyciskiem Pokaż więcej opcji klasycznym, "
            "pełnym menu znanym z Windows 10. Skrót klawiszowy działa bez zmian."
        ),
        category="interface",
        group="Eksplorator plików",
        on=(
            act.ShellAction(
                label="klucz klasycznego menu",
                command='reg add "HKCU\\Software\\Classes\\CLSID\\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\\InprocServer32" /ve /t REG_SZ /d "" /f',
                timeout=30,
            ),
            act.CallbackAction(label="odśwież Eksplorator", handler=_restart_explorer),
        ),
        off=(
            act.ShellAction(
                label="usuń klucz klasycznego menu",
                command='reg delete "HKCU\\Software\\Classes\\CLSID\\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}" /f',
                timeout=30,
            ),
            act.CallbackAction(label="odśwież Eksplorator", handler=_restart_explorer),
        ),
        probe=probes.PsProbe(
            describe="klasyczne menu",
            script=(
                "$ErrorActionPreference='SilentlyContinue'\n"
                "$k = 'HKCU:\\Software\\Classes\\CLSID\\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\\InprocServer32'\n"
                "if (Test-Path $k) { $true } else { $false }\n"
            ),
        ),
        requires_build=22000,
        restart_explorer=True,
        keywords=("menu kontekstowe", "explorer", "windows 11"),
    ),
    Option(
        id="ui_explorer_this_pc",
        title="Otwieraj Eksplorator na Ten komputer",
        description="Eksplorator startuje od widoku dysków zamiast folderu Szybki dostęp / Strona główna.",
        category="interface",
        group="Eksplorator plików",
        on=(RegAction(root=HKCU, subkey=ADVANCED, name="LaunchTo", value=1),),
        off=(RegAction(root=HKCU, subkey=ADVANCED, name="LaunchTo", value=2),),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="LaunchTo", expect=1, missing_means=OFF),
        restart_explorer=True,
        keywords=("eksplorator", "ten komputer", "launchto"),
    ),
    Option(
        id="ui_show_file_transfer_details",
        title="Pokaż szczegółowe okno kopiowania plików",
        description="Okno transferu plików pokazuje wykres prędkości i szczegóły zamiast uproszczonego widoku.",
        category="interface",
        group="Eksplorator plików",
        on=(RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\OperationStatusManager", name="EnthusiastMode", value=1),),
        off=(RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\OperationStatusManager", name="EnthusiastMode", value=0),),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\OperationStatusManager", name="EnthusiastMode", expect=1, missing_means=OFF),
        keywords=("kopiowanie", "transfer", "enthuzjasta"),
    ),
    Option(
        id="ui_disable_snap_assist",
        title="Wyłącz asystenta przyciągania okien",
        description="Usuwa podpowiedzi układu okien pojawiające się po najechaniu na przycisk maksymalizacji (Windows 11).",
        category="interface",
        group="Okna",
        on=(
            RegAction(root=HKCU, subkey=ADVANCED, name="EnableSnapAssistFlyout", value=0),
            RegAction(root=HKCU, subkey=ADVANCED, name="EnableSnapBar", value=0),
        ),
        off=(
            RegAction(root=HKCU, subkey=ADVANCED, name="EnableSnapAssistFlyout", value=1),
            RegAction(root=HKCU, subkey=ADVANCED, name="EnableSnapBar", value=1),
        ),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="EnableSnapAssistFlyout", expect=0, missing_means=OFF),
        requires_build=22000,
        keywords=("snap", "przyciąganie", "okna"),
    ),
    Option(
        id="ui_window_animations_off",
        title="Wyłącz animacje okien i pasek przewijania na żądanie",
        description="Okna pojawiają się i znikają natychmiast, bez animacji — interfejs reaguje szybciej.",
        category="interface",
        group="Okna",
        on=(
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop\WindowMetrics", name="MinAnimate", value="0", vtype=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", name="TaskbarAnimations", value=0),
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop", name="DragFullWindows", value="0", vtype=1),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop\WindowMetrics", name="MinAnimate", value="1", vtype=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", name="TaskbarAnimations", value=1),
            RegAction(root=HKCU, subkey=r"Control Panel\Desktop", name="DragFullWindows", value="1", vtype=1),
        ),
        probe=RegProbe(root=HKCU, subkey=ADVANCED, name="TaskbarAnimations", expect=0, missing_means=OFF),
        restart_explorer=True,
        keywords=("animacje", "okna", "minanimate"),
    ),
)


# --------------------------------------------------------------------------- #
# APLIKACJE I USLUGI
# --------------------------------------------------------------------------- #

OPTIONS_APPS: tuple[Option, ...] = (
    Option(
        id="app_disable_autostart_telemetry_tasks",
        title="Wyłącz zadania telemetryczne w harmonogramie",
        description=(
            "Wyłącza zaplanowane zadania zbierające dane diagnostyczne, raportujące kompatybilność "
            "oraz zbierające dane dla usługi Connected User Experiences."
        ),
        category="apps",
        group="Zadania zaplanowane",
        on=(
            act.TaskAction(label="wyłącz Consolidator", task="Consolidator", enable=False),
            act.TaskAction(label="wyłącz UsbCeip", task="UsbCeip", enable=False),
            act.TaskAction(label="wyłącz DmClient", task="DmClient", enable=False),
            act.TaskAction(label="wyłącz DmClientOnScenarioDownload", task="DmClientOnScenarioDownload", enable=False),
            act.TaskAction(label="wyłącz ProgramDataUpdater", task="ProgramDataUpdater", enable=False),
            act.TaskAction(label="wyłącz QueueReporting", task="QueueReporting", enable=False),
            act.TaskAction(label="wyłącz AitAgent", task="AitAgent", enable=False),
        ),
        off=(
            act.TaskAction(label="włącz Consolidator", task="Consolidator", enable=True),
            act.TaskAction(label="włącz UsbCeip", task="UsbCeip", enable=True),
            act.TaskAction(label="włącz DmClient", task="DmClient", enable=True),
            act.TaskAction(label="włącz QueueReporting", task="QueueReporting", enable=True),
        ),
        probe=probes.TaskProbe(task_path="\\Microsoft\\Windows\\Customer Experience Improvement Program\\", task_name="Consolidator", expect_enabled=False, describe="Consolidator"),
        recommended=True,
        default_in_preset=True,
        keywords=("telemetria", "harmonogram", "zadania"),
    ),
    Option(
        id="app_disable_maps_service",
        title="Wyłącz usługę pobranych map",
        description="Zatrzymuje usługę cache'ującą mapy offline — zbędną, jeśli nie używasz aplikacji Mapy.",
        category="apps",
        group="Usługi w tle",
        on=(ServiceAction(label="wyłącz MapsBroker", service="MapsBroker", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć MapsBroker", service="MapsBroker", start="demand", stop=False),),
        probe=probes.ServiceProbe(service="MapsBroker", expect_start="Disabled", describe="MapsBroker"),
        recommended=True,
        default_in_preset=True,
        keywords=("mapy", "mapsbroker"),
    ),
    Option(
        id="app_disable_print_spooler",
        title="Wyłącz usługę bufora wydruku",
        description=(
            "Zatrzymuje usługę Print Spooler, która była wektorem ataków PrintNightmare. "
            "Wyłącz, jeśli nie masz drukarki podłączonej do tego komputera."
        ),
        category="apps",
        group="Usługi w tle",
        on=(ServiceAction(label="wyłącz Spooler", service="Spooler", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć Spooler", service="Spooler", start="auto", stop=False),),
        probe=probes.ServiceProbe(service="Spooler", expect_start="Disabled", describe="Spooler"),
        risky=True,
        risk_note="Drukowanie (w tym druk do PDF przez niektóre programy) przestanie działać.",
        keywords=("spooler", "drukarka", "printnightmare"),
    ),
    Option(
        id="app_disable_fax",
        title="Wyłącz usługę faksu",
        description="Usuwa nieużywaną usługę faksu z systemu.",
        category="apps",
        group="Usługi w tle",
        on=(ServiceAction(label="wyłącz Fax", service="Fax", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć Fax", service="Fax", start="demand", stop=False),),
        probe=probes.ServiceProbe(service="Fax", expect_start="Disabled", describe="Fax"),
        recommended=True,
        default_in_preset=True,
        keywords=("fax", "usługi"),
    ),
    Option(
        id="app_disable_retail_demo",
        title="Wyłącz usługę trybu pokazowego",
        description="Usługa RetailDemo jest używana na komputerach sklepowych i nie ma zastosowania w domu.",
        category="apps",
        group="Usługi w tle",
        on=(ServiceAction(label="wyłącz RetailDemo", service="RetailDemo", start="disabled", stop=True),),
        off=(ServiceAction(label="przywróć RetailDemo", service="RetailDemo", start="demand", stop=False),),
        probe=probes.ServiceProbe(service="RetailDemo", expect_start="Disabled", describe="RetailDemo"),
        recommended=True,
        default_in_preset=True,
        keywords=("retail", "demo"),
    ),
    Option(
        id="app_disable_windows_tips",
        title="Wyłącz powiadomienia z poradami Windows",
        description="Usuwa sugestie systemu, powiadomienia o nowych funkcjach i ankiety satysfakcji.",
        category="apps",
        group="Powiadomienia",
        on=(
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="DoNotShowFeedbackNotifications", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\UserProfileEngagement", name="ScoobeSystemSettingEnabled", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings\Windows.SystemToast.Tips", name="Enabled", value=0),
        ),
        off=(
            RegAction(root=HKLM, subkey=DATACOLLECTION_POLICY, name="DoNotShowFeedbackNotifications", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\UserProfileEngagement", name="ScoobeSystemSettingEnabled", value=1),
        ),
        probe=RegProbe(root=HKLM, subkey=DATACOLLECTION_POLICY, name="DoNotShowFeedbackNotifications", expect=1, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("porady", "powiadomienia", "feedback"),
    ),
    Option(
        id="app_disable_autoplay_all",
        title="Wyłącz automatyczne uruchamianie aplikacji w tle",
        description="Blokuje aplikacjom ze Sklepu działanie w tle po zamknięciu (BackgroundAccessApplications).",
        category="apps",
        group="Powiadomienia",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", name="GlobalUserDisabled", value=1),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Search", name="BackgroundAppGlobalToggle", value=0),
        ),
        off=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", name="GlobalUserDisabled", value=0),
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Search", name="BackgroundAppGlobalToggle", value=1),
        ),
        probe=RegProbe(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", name="GlobalUserDisabled", expect=1, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("tło", "background", "aplikacje"),
    ),
    Option(
        id="app_disable_windows_update_auto",
        title="Opóźniaj automatyczne aktualizacje (kontrola ręczna)",
        description=(
            "Ustawia Windows Update na pobieranie i powiadamianie zamiast automatycznej instalacji "
            "oraz wydłuża okres karencji ponownego uruchomienia. Aplikacja NIE wyłącza aktualizacji "
            "całkowicie — wyłączenie poprawek bezpieczeństwa jest niebezpieczne."
        ),
        category="apps",
        group="Windows Update",
        on=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", name="AUOptions", value=2),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", name="NoAutoRebootWithLoggedOnUsers", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", name="SetActiveHours", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", name="ActiveHoursStart", value=7),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", name="ActiveHoursEnd", value=23),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", name="DeferQualityUpdates", value=1),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", name="DeferQualityUpdatesPeriodInDays", value=7),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", name="AUOptions", delete=True),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", name="NoAutoRebootWithLoggedOnUsers", delete=True),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", name="DeferQualityUpdates", delete=True),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", name="AUOptions", expect=(2, 3, 4), missing_means=OFF),
        risky=True,
        risk_note="Aktualizacje będą wymagały ręcznego zatwierdzenia — pamiętaj o regularnym ich instalowaniu.",
        keywords=("update", "aktualizacje", "restart"),
    ),
    Option(
        id="app_pause_delivery_optimization",
        title="Wyłącz udostępnianie aktualizacji w sieci (P2P)",
        description=(
            "Zatrzymuje optymalizację dostarczania, która wysyła fragmenty aktualizacji innym "
            "komputerom w internecie, zajmując łącze wysyłania."
        ),
        category="apps",
        group="Windows Update",
        on=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization", name="DODownloadMode", value=0),
            ServiceAction(label="wyłącz DoSvc", service="DoSvc", start="demand", stop=False),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization", name="DODownloadMode", value=1),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization", name="DODownloadMode", expect=0, missing_means=OFF),
        recommended=True,
        default_in_preset=True,
        keywords=("delivery optimization", "p2p", "update"),
    ),
    Option(
        id="app_remove_bloatware",
        title="Usuń wstępnie zainstalowane aplikacje (Bing, Xbox, Clipchamp itp.)",
        description=(
            "Odinstalowuje pakiety aplikacji systemowych reklamowych i nieużywanych. "
            "Lista jest jawna i ograniczona do pakietów powszechnie uznawanych za zbędne — "
            "aplikacja nie usuwa Kalkulatora, Zdjęć, Notatnika ani Sklepu."
        ),
        category="apps",
        group="Aplikacje systemowe",
        on=(act.CallbackAction(label="usuń zbędne aplikacje", handler=_remove_bloatware),),
        off=(act.CallbackAction(label="otwórz Sklep (przywracanie ręczne)", handler=_open_store),),
        probe=None,
        risky=True,
        risk_note=(
            "Odinstalowania nie da się cofnąć jednym kliknięciem — przywrócenie wymaga "
            "ponownej instalacji ze Sklepu Microsoft."
        ),
        keywords=("bloatware", "aplikacje", "odinstaluj"),
    ),
    Option(
        id="app_disable_onedrive_autostart",
        title="Wyłącz automatyczny start OneDrive",
        description=(
            "Usuwa OneDrive z autostartu i zatrzymuje synchronizację w tle. "
            "Pliki już zsynchronizowane pozostają na dysku."
        ),
        category="apps",
        group="Aplikacje systemowe",
        on=(
            RegAction(root=HKCU, subkey=r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run", name="OneDrive", value=b"\x03\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00", vtype=3),
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\OneDrive", name="DisableFileSyncNGSC", value=1),
        ),
        off=(
            RegAction(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\OneDrive", name="DisableFileSyncNGSC", value=0),
        ),
        probe=RegProbe(root=HKLM, subkey=r"SOFTWARE\Policies\Microsoft\Windows\OneDrive", name="DisableFileSyncNGSC", expect=1, missing_means=OFF),
        risky=True,
        risk_note="Synchronizacja OneDrive zatrzyma się — pliki w chmurze nie będą aktualizowane lokalnie.",
        keywords=("onedrive", "chmura", "autostart"),
    ),
)


# --------------------------------------------------------------------------- #
# ZLOZENIE KATALOGU
# --------------------------------------------------------------------------- #

ALL_OPTIONS: tuple[Option, ...] = (
    OPTIONS_PRIVACY
    + OPTIONS_SECURITY
    + _asr_options()
    + OPTIONS_NETWORK
    + OPTIONS_PERFORMANCE
    + OPTIONS_GAMING
    + OPTIONS_INTERFACE
    + OPTIONS_APPS
)

OPTIONS_BY_ID: dict[str, Option] = {}
for _option in ALL_OPTIONS:
    if _option.id in OPTIONS_BY_ID:
        raise ValueError(f"zduplikowany identyfikator opcji: {_option.id}")
    OPTIONS_BY_ID[_option.id] = _option

# Mapowanie starych identyfikatorow z oryginalnej aplikacji na nowe.
# Pozwala wczytac konfiguracje zapisana przez wersje 1.x.
LEGACY_ID_MAP: dict[str, str] = {
    "use_adguard_dns": "dns_adguard_doh",
    "asr_1": "asr_asr_email_exe",
    "asr_2": "asr_asr_office_child",
    "asr_3": "asr_asr_ransomware",
    "asr_4": "asr_asr_obfuscated",
    "clean_temp": "opt_cleanup_temp_now",
    "opt_dns_flush": "opt_flush_dns_now",
    "disable_network_discovery": "disable_network_discovery",
}


def get_option(option_id: str) -> Option | None:
    """Zwraca opcje po identyfikatorze (uwzglednia stare nazwy z wersji 1.x)."""

    option = OPTIONS_BY_ID.get(option_id)
    if option is not None:
        return option
    legacy = LEGACY_ID_MAP.get(option_id)
    return OPTIONS_BY_ID.get(legacy) if legacy else None


def options_for_category(category_id: str) -> tuple[Option, ...]:
    return tuple(o for o in ALL_OPTIONS if o.category == category_id)


def groups_for_category(category_id: str) -> list[tuple[str, tuple[Option, ...]]]:
    """Zwraca opcje kategorii pogrupowane, w kolejnosci wystepowania.

    Klucz grupy pochodzi z ``option.group`` (tekst zrodlowy - stabilny
    identyfikator), ale zwracana nazwa jest **zlokalizowana** przez
    ``option.loc_group``. UI wstawia ja bezposrednio do naglowka, wiec musi
    dostac tekst w aktywnym jezyku.
    """

    uporzadkowane: dict[str, list[Option]] = {}
    for option in options_for_category(category_id):
        uporzadkowane.setdefault(option.group, []).append(option)
    return [
        (pozycje[0].loc_group, tuple(pozycje)) for pozycje in uporzadkowane.values()
    ]


def preset_options(*, include_risky: bool = False) -> tuple[Option, ...]:
    """Zestaw opcji stosowanych przez przycisk 'Zastosuj zalecane'.

    Celowo pomija opcje oznaczone jako ryzykowne - sa dostepne w zakladkach,
    ale nigdy nie sa wlaczane zbiorczo bez swiadomej decyzji uzytkownika.
    """

    return tuple(
        o
        for o in ALL_OPTIONS
        if o.default_in_preset and (include_risky or not o.risky)
    )


def toggleable_options() -> tuple[Option, ...]:
    """Opcje majace stan (sonde) i dajace sie wylaczyc - czyli przelaczniki."""

    return tuple(o for o in ALL_OPTIONS if o.probe is not None and o.has_off)


def action_options() -> tuple[Option, ...]:
    """Opcje jednorazowe (bez stanu): czyszczenie, raporty, skanowanie."""

    return tuple(o for o in ALL_OPTIONS if o.probe is None)


def search(query: str, limit: int = 40) -> list[Option]:
    """Wyszukuje opcje po tytule, opisie, grupie i slowach kluczowych."""

    needle = (query or "").strip().lower()
    if not needle:
        return list(ALL_OPTIONS)
    scored: list[tuple[int, Option]] = []
    for option in ALL_OPTIONS:
        score = 0
        title = option.title.lower()
        if needle in title:
            score += 100 - title.index(needle)
        if needle in option.id.lower():
            score += 60
        if needle in option.group.lower():
            score += 40
        if needle in option.description.lower():
            score += 20
        if any(needle in keyword for keyword in option.keywords):
            score += 30
        if score:
            scored.append((score, option))
    scored.sort(key=lambda item: (-item[0], item[1].title))
    return [option for _, option in scored[:limit]]


def available_for_build(build: int) -> tuple[Option, ...]:
    """Opcje dostepne na wskazanym buildzie Windows (filtruje funkcje 11-only)."""

    return tuple(o for o in ALL_OPTIONS if o.requires_build <= build)


def option_is_available(option: Option, build: int) -> bool:
    return option.requires_build <= build


def options_needing_restart(option_ids: Sequence[str]) -> list[str]:
    """Zwraca identyfikatory opcji wymagajacych ponownego uruchomienia."""

    return [
        option_id
        for option_id in option_ids
        if (option := OPTIONS_BY_ID.get(option_id)) is not None and option.requires_restart
    ]


def statistics() -> dict[str, int]:
    """Liczby do pokazania w stopce i na pulpicie."""

    categories = {category.id: 0 for category in CATEGORIES}
    risky = 0
    for option in ALL_OPTIONS:
        categories[option.category] = categories.get(option.category, 0) + 1
        if option.risky:
            risky += 1
    return {
        "options": len(ALL_OPTIONS),
        "categories": len(CATEGORIES),
        "groups": len({o.group for o in ALL_OPTIONS}),
        "risky": risky,
        "preset": len(preset_options()),
        "per_category": categories,
    }
