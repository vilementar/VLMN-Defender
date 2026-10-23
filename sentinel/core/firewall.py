"""Windows Defender Firewall - stan i zmiany odporne na jezyk systemu.

Oryginal sprawdzal ``disable_network_discovery`` przez szukanie
``'UnicastResponseToMulticast'`` w wyjsciu ``netsh advfirewall show
currentprofile``. Na polskim Windows netsh drukuje lokalne etykiety, wiec
test nigdy nie znajdowal szukanego napisu i toggle pokazywal zly stan.
Sam ``netsh ... unicastresponsetomulticast disable`` w dodatku **nie** wylacza
wykrywania sieci - tylko zabrania odpowiedzi na rozglaszanie, wiec urzadzenia
w LAN i tak byly widoczne.

Tu: stan czytamy z CIM (``MSFT_NetFirewallProfile``) i z reguly zapory
identyfikowanej przez niezalezny od jezyka identyfikator zasobu
(``@FirewallAPI.dll,-NNNNN``), a zmiana wykonywana jest przez
``Set-NetFirewallRule`` na calych grupach.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .. import i18n
from . import actions as act
from . import exec as sx

# Identyfikatory zasobow grup zapory - niezmienne miedzy wersjami jezykowymi.
GROUP_NETWORK_DISCOVERY = "@FirewallAPI.dll,-32752"
GROUP_FILE_PRINTER_SHARING = "@FirewallAPI.dll,-28502"
GROUP_REMOTE_DESKTOP = "@FirewallAPI.dll,-28752"
GROUP_REMOTE_ASSISTANCE = "@FirewallAPI.dll,-33002"
GROUP_MEDIA_STREAMING = "@FirewallAPI.dll,-31252"
GROUP_NEARBY_SHARING = "@FirewallAPI.dll,-36251"

PROFILES = ("Domain", "Private", "Public")


@dataclass
class ProfileState:
    """Stan jednego profilu zapory."""

    name: str
    enabled: bool = True
    default_inbound_blocked: bool = True
    notify_on_listen: bool = True
    allow_unicast: bool | None = None
    logging: bool = False


@dataclass
class FirewallState:
    """Zbiorczy stan zapory i wybranych grup regul."""

    available: bool = True
    error: str = ""
    profiles: dict[str, ProfileState] = field(default_factory=dict)
    network_discovery_rules_enabled: int = 0
    file_sharing_rules_enabled: int = 0
    remote_desktop_rules_enabled: int = 0
    remote_assistance_rules_enabled: int = 0
    total_rules: int = 0

    @property
    def all_profiles_on(self) -> bool:
        return bool(self.profiles) and all(p.enabled for p in self.profiles.values())

    @property
    def any_profile_off(self) -> bool:
        return any(not p.enabled for p in self.profiles.values())

    def discovery_state(self) -> act.TriState:
        """Wykrywanie sieci wylaczone = brak wlaczonych regul grupy Network Discovery."""

        if not self.available:
            return act.TriState.UNKNOWN
        if not self.profiles:
            return act.TriState.UNKNOWN
        return act.TriState.ON if self.network_discovery_rules_enabled == 0 else act.TriState.OFF

    def sharing_state(self) -> act.TriState:
        if not self.available:
            return act.TriState.UNKNOWN
        return act.TriState.ON if self.file_sharing_rules_enabled == 0 else act.TriState.OFF

    def rdp_rules_state(self) -> act.TriState:
        """ON = port 3389 zamkniety na poziomie zapory (reguly wylaczone)."""

        if not self.available:
            return act.TriState.UNKNOWN
        return act.TriState.ON if self.remote_desktop_rules_enabled == 0 else act.TriState.OFF


_STATE_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
$profiles = @()
foreach ($p in Get-NetFirewallProfile) {
    $profiles += [pscustomobject]@{
        name          = "$($p.Name)"
        enabled       = [bool]$p.Enabled
        default_in    = "$($p.DefaultInboundAction)"
        notify        = [bool]$p.NotifyOnListen
        allow_uni     = if ($null -eq $p.AllowUnicastResponseToMulticastBroadcast) { $null } else { [bool]$p.AllowUnicastResponseToMulticastBroadcast }
        logging       = [bool]$p.LogAllowed -or [bool]$p.LogBlocked
    }
}

$groups = @{
    discovery = '@FirewallAPI.dll,-32752'
    sharing   = '@FirewallAPI.dll,-28502'
    rdp       = '@FirewallAPI.dll,-28752'
    assist    = '@FirewallAPI.dll,-33002'
}
$counts = [ordered]@{}
# Get-NetFirewallRule zwraca setki obiektow CIM i jest bardzo wolne,
# wiec liste czytamy RAZ i filtrujemy w pamieci (wczesniej 5 wywolan).
$allRules = @(Get-NetFirewallRule)
foreach ($k in $groups.Keys) {
    $id = $groups[$k]
    $counts[$k] = @($allRules | Where-Object { $_.Group -eq $id -and $_.Enabled -eq $true }).Count
}

[pscustomobject]@{
    profiles = $profiles
    discovery = $counts.discovery
    sharing   = $counts.sharing
    rdp       = $counts.rdp
    assist    = $counts.assist
    total     = $allRules.Count
} | ConvertTo-Json -Depth 5
'''


_STATE_CACHE: "FirewallState | None" = None
_STATE_AT = 0.0
CACHE_TTL = 90.0


def invalidate_cache() -> None:
    """Wymusza ponowny odczyt stanu zapory (wywolywane po kazdej zmianie reguł)."""

    global _STATE_CACHE, _STATE_AT
    _STATE_CACHE = None
    _STATE_AT = 0.0


def state() -> FirewallState:
    """Odczytuje stan zapory, buforujac wynik na ``CACHE_TTL`` sekund.

    Bufor jest konieczny: odczyt kilkuset reguł zapory przez CIM trwa
    kilkadziesiąt sekund, a sondę stanu wywołuje naraz kilka opcji.
    """

    global _STATE_CACHE, _STATE_AT
    now = time.monotonic()
    if _STATE_CACHE is not None and (now - _STATE_AT) < CACHE_TTL:
        return _STATE_CACHE

    data, result = sx.run_ps_json(_STATE_SCRIPT, timeout=180, label="stan zapory")
    if not isinstance(data, dict):
        failure = FirewallState(
            available=False,
            error=result.message if result else "brak odpowiedzi zapory",
        )
        _STATE_CACHE, _STATE_AT = failure, now
        return failure

    profiles: dict[str, ProfileState] = {}
    raw_profiles = data.get("profiles") or []
    if isinstance(raw_profiles, dict):
        raw_profiles = [raw_profiles]
    for item in raw_profiles:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        if not name:
            continue
        default_in = str(item.get("default_in") or "")
        profiles[name] = ProfileState(
            name=name,
            enabled=bool(item.get("enabled")),
            default_inbound_blocked=default_in.lower() == "block",
            notify_on_listen=bool(item.get("notify")),
            allow_unicast=item.get("allow_uni"),
            logging=bool(item.get("logging")),
        )

    parsed = FirewallState(
        available=True,
        profiles=profiles,
        network_discovery_rules_enabled=_as_int(data.get("discovery")),
        file_sharing_rules_enabled=_as_int(data.get("sharing")),
        remote_desktop_rules_enabled=_as_int(data.get("rdp")),
        remote_assistance_rules_enabled=_as_int(data.get("assist")),
        total_rules=_as_int(data.get("total")),
    )
    _STATE_CACHE, _STATE_AT = parsed, now
    return parsed


def _as_int(value: object) -> int:
    try:
        return int(value) if value is not None else 0
    except (TypeError, ValueError):
        return 0


def set_group_enabled(group_id: str, enabled: bool, *, profiles: Sequence[str] | None = None) -> sx.Result:
    """Wlacza/wylacza cala grupe regul zapory (np. Network Discovery)."""

    # ``Set-NetFirewallRule -Enabled`` przyjmuje wartość enumeracji
    # ``True``/``False`` zapisaną jako **tekst**. Przekazanie ``$true``
    # kończyło się błędem konwersji i żadna reguła nie była zmieniana.
    state_text = "'True'" if enabled else "'False'"
    profile_filter = ""
    if profiles:
        quoted = ", ".join(f"'{p}'" for p in profiles)
        profile_filter = f" -and @({quoted}) -contains $_.Profile.ToString()"
    script = (
        "$ErrorActionPreference='Stop'\n"
        f"$rules = Get-NetFirewallRule | Where-Object {{ $_.Group -eq '{group_id}'{profile_filter} }}\n"
        "if (-not $rules) { 'NO_RULES'; exit 0 }\n"
        f"$rules | Set-NetFirewallRule -Enabled {state_text} | Out-Null\n"
        "'DONE'"
    )
    result = sx.run_ps(script, timeout=180, label=f"zapora: grupa {group_id} -> {enabled}")
    invalidate_cache()
    if "NO_RULES" in (result.stdout or ""):
        # Grupa może nie istnieć w danej edycji Windows — to nie błąd.
        return sx.Result(
            False,
            result.command,
            skipped=True,
            reason=i18n.t("ta grupa reguł zapory nie istnieje w tym systemie"),
        )
    return result


def set_profile_enabled(profile: str, enabled: bool) -> sx.Result:
    """Wlacza/wylacza caly profil zapory. Wylaczenie zapory to zawsze zly pomysl,
    dlatego funkcja odmawia wylaczenia i zwraca wyjasnienie."""

    if not enabled:
        return sx.Result(
            False,
            f"zapora profil {profile}",
            error=i18n.t("wyłączenie zapory systemowej nie jest wspierane — obniża bezpieczeństwo bez zysku wydajności"),
        )
    script = (
        "$ErrorActionPreference='Stop'\n"
        f"Set-NetFirewallProfile -Profile '{profile}' -Enabled True -DefaultInboundAction Block -NotifyOnListen True | Out-Null\n"
        "'DONE'"
    )
    result = sx.run_ps(script, timeout=90, label=f"zapora: włącz profil {profile}")
    invalidate_cache()
    return result


def set_all_profiles_enabled(enabled: bool) -> sx.Result:
    if not enabled:
        return sx.Result(
            False,
            "zapora",
            error=i18n.t("wyłączenie zapory systemowej nie jest wspierane"),
        )
    script = (
        "$ErrorActionPreference='Stop'\n"
        "Set-NetFirewallProfile -All -Enabled 'True' | Out-Null\n"
        "'DONE'"
    )
    result = sx.run_ps(script, timeout=90, label="zapora: włącz wszystkie profile")
    invalidate_cache()
    return result


def open_firewall_panel() -> sx.Result:
    from . import system

    return system.open_path("wf.msc")
