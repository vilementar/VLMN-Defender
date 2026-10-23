"""Inwentaryzacja kart sieciowych i ich konfiguracji DNS.

Dlaczego to jest osobny modul: oryginal aplikowal DNS ``foreach`` po
``Get-NetAdapter | Where Status -eq 'Up'``, czyli takze po kartach
wirtualnych (Hyper-V Default Switch, WSL, Bluetooth PAN, Teredo), a potem
wykonywal ``netsh interface ip delete dns "*" all``, ktory kasowal DNS na
**wszystkich** interfejsach lacznie z wirtualnymi. To glowna przyczyna
"czasem nie ma internetu".

Tu: karty wirtualne i polaczenia bez bramy sa wykluczane, a stan DNS jest
odczytywany per interfejs z zapisem do kopii, ktora pozwala przywrocic
dokladnie to, co bylo.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from . import exec as sx

# Fragmenty nazw/opisow, ktore jednoznacznie wskazuja adapter wirtualny lub
# niebedacy polaczeniem z internetem.
VIRTUAL_HINTS = (
    "loopback",
    "hyper-v",
    "vswitch",
    "vethernet",
    "wsl",
    "virtualbox",
    "vmware",
    "teredo",
    "isatap",
    "6to4",
    "ip-helper",
    "iphttps",
    "kernel debug",
    "bluetooth",
    "tun",
    "tap-",
    "wireguard",
    "pseudo-interface",
    "wan miniport",
    "microsoft wi-fi direct",
)


@dataclass
class Adapter:
    """Karta sieciowa wraz z jej biezaca konfiguracja DNS."""

    index: int
    alias: str
    description: str = ""
    status: str = ""
    physical: bool = True
    ipv4_dns: list[str] = field(default_factory=list)
    ipv6_dns: list[str] = field(default_factory=list)
    ipv4_dhcp: bool = False
    ipv6_dhcp: bool = False
    ipv4_gateway: str = ""
    ipv6_addresses: list[str] = field(default_factory=list)
    doh_template: dict[str, str] = field(default_factory=dict)
    primary: bool = False

    @property
    def has_ipv4(self) -> bool:
        return bool(self.ipv4_gateway) or bool(self.ipv4_dns)

    @property
    def has_ipv6(self) -> bool:
        return bool(self.ipv6_addresses)

    def snapshot(self) -> dict:
        """Stan wystarczajacy do wiernego przywrocenia konfiguracji."""

        return {
            "index": self.index,
            "alias": self.alias,
            "description": self.description,
            "ipv4_dns": list(self.ipv4_dns),
            "ipv6_dns": list(self.ipv6_dns),
            "ipv4_dhcp": self.ipv4_dhcp,
            "ipv6_dhcp": self.ipv6_dhcp,
            "doh_template": dict(self.doh_template),
        }


_ADAPTER_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'

$result = [ordered]@{ adapters = @() }

$virtualHints = @('loopback','hyper-v','vswitch','vethernet','wsl','virtualbox','vmware','teredo',
  'isatap','6to4','ip-helper','iphttps','kernel debug','bluetooth','pseudo-interface','wan miniport')

$adapters = Get-NetAdapter -IncludeHidden | Where-Object {
    $_.Status -in @('Up','Disconnected') -or $_.Status -eq 'Up'
}

# Karta, przez którą faktycznie wychodzi ruch (najniższa metryka trasy
# domyślnej). DNS na kartach zapasowych potrafi przejąć zapytania i psuć
# połączenie, dlatego domyślnie zmieniamy tylko tę jedną.
$primary4 = (Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
    Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1).InterfaceIndex
$primary6 = (Get-NetRoute -DestinationPrefix '::/0' -ErrorAction SilentlyContinue |
    Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1).InterfaceIndex

foreach ($a in $adapters) {
    $hay = ("$($a.Name) $($a.InterfaceDescription)").ToLowerInvariant()
    $isVirtual = $false
    foreach ($h in $virtualHints) { if ($hay -like "*$h*") { $isVirtual = $true; break } }
    if ($a.Virtual) { $isVirtual = $true }

    $v4 = Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4
    $v6 = Get-DnsClientServerAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv6

    $ipv4Dhcp = $false; $ipv6Dhcp = $false
    $iface4 = Get-NetIPInterface -InterfaceIndex $a.ifIndex -AddressFamily IPv4
    $iface6 = Get-NetIPInterface -InterfaceIndex $a.ifIndex -AddressFamily IPv6
    if ($iface4 -and $iface4.Dhcp -eq 'Enabled') { $ipv4Dhcp = $true }
    if ($iface6 -and $iface6.Dhcp -eq 'Enabled') { $ipv6Dhcp = $true }

    $gw4 = (Get-NetRoute -InterfaceIndex $a.ifIndex -DestinationPrefix '0.0.0.0/0' | Select-Object -First 1).NextHop
    $addrs6 = @()
    $cfg6 = Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv6
    foreach ($ip in $cfg6) {
        if ($ip.PrefixOrigin -ne 'WellKnown' -and $ip.AddressState -ne 'Tentative') { $addrs6 += $ip.IPAddress }
    }

    $doh = @{}
    $dohList = Get-DnsClientDohServerAddress -InterfaceIndex $a.ifIndex
    foreach ($d in $dohList) { if ($d.ServerAddress -and $d.DohTemplate) { $doh[$d.ServerAddress] = $d.DohTemplate } }

    $result.adapters += [pscustomobject]@{
        index       = [int]$a.ifIndex
        alias       = $a.Name
        description = $a.InterfaceDescription
        status      = $a.Status
        physical    = (-not $isVirtual)
        virtual     = $isVirtual
        ipv4_dns    = @($v4.ServerAddresses)
        ipv6_dns    = @($v6.ServerAddresses)
        ipv4_dhcp   = $ipv4Dhcp
        ipv6_dhcp   = $ipv6Dhcp
        ipv4_gateway= if ($gw4) { $gw4 } else { '' }
        ipv6_addresses = $addrs6
        doh_template = $doh
        primary     = ($a.ifIndex -eq $primary4 -or $a.ifIndex -eq $primary6)
    }
}

$result | ConvertTo-Json -Depth 6
'''


_CACHE: "tuple[list[Adapter], sx.Result | None] | None" = None
_CACHE_AT = 0.0
CACHE_TTL = 45.0


def invalidate_cache() -> None:
    """Wymusza ponowna inwentaryzacje kart sieciowych."""

    global _CACHE, _CACHE_AT
    _CACHE = None
    _CACHE_AT = 0.0


def list_adapters(*, include_inactive: bool = False, refresh: bool = False) -> tuple[list[Adapter], sx.Result | None]:
    """Zwraca liste kart sieciowych wraz z konfiguracja DNS.

    Wynik jest buforowany na ``CACHE_TTL`` sekund, bo odczyt przez CIM trwa
    kilka sekund, a sonde stanu DNS wywoluje kilka opcji jednoczesnie.
    Parametr ``refresh=True`` wymusza odczyt (uzywany po zmianie konfiguracji).
    """

    global _CACHE, _CACHE_AT
    now = time.monotonic()
    if not include_inactive and not refresh and _CACHE is not None and (now - _CACHE_AT) < CACHE_TTL:
        return _CACHE

    data, result = sx.run_ps_json(_ADAPTER_SCRIPT, timeout=90, label="inwentaryzacja sieci")
    if not isinstance(data, dict):
        return [], result

    raw = data.get("adapters") or []
    if isinstance(raw, dict):  # ConvertTo-Json zwija pojedynczy element do obiektu
        raw = [raw]

    adapters: list[Adapter] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "")
        if not include_inactive and status.lower() != "up":
            continue
        adapters.append(
            Adapter(
                index=int(item.get("index") or 0),
                alias=str(item.get("alias") or ""),
                description=str(item.get("description") or ""),
                status=status,
                physical=bool(item.get("physical")),
                ipv4_dns=_as_list(item.get("ipv4_dns")),
                ipv6_dns=_as_list(item.get("ipv6_dns")),
                ipv4_dhcp=bool(item.get("ipv4_dhcp")),
                ipv6_dhcp=bool(item.get("ipv6_dhcp")),
                ipv4_gateway=str(item.get("ipv4_gateway") or ""),
                ipv6_addresses=_as_list(item.get("ipv6_addresses")),
                doh_template=_as_map(item.get("doh_template")),
                primary=bool(item.get("primary")),
            )
        )
    if not include_inactive:
        _CACHE, _CACHE_AT = (adapters, result), now
    return adapters, result


def _as_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if v]
    text = str(value).strip()
    return [text] if text else []


def _as_map(value: object) -> dict[str, str]:
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items() if k and v}
    return {}


def internet_adapters(adapters: list[Adapter]) -> list[Adapter]:
    """Filtruje karty, na ktorych zmiana DNS ma sens.

    Kryteria: fizyczna, aktywna, ma brame domyslna IPv4 lub globalny adres
    IPv6. Dzieki temu Hyper-V/WSL/Bluetooth pozostaja nietkniete.
    """

    picked: list[Adapter] = []
    for adapter in adapters:
        if not adapter.physical:
            continue
        if adapter.status.lower() != "up":
            continue
        if not adapter.ipv4_gateway and not adapter.has_ipv6:
            continue
        picked.append(adapter)
    return picked


def primary_adapters(adapters: list[Adapter]) -> list[Adapter]:
    """Karty, przez które wychodzi ruch domyślny.

    Gdy system nie potrafi wskazać trasy domyślnej (np. nietypowa
    konfiguracja), zwracamy pierwszą kartę internetową — lepiej zmienić
    jedną niż wszystkie.
    """

    picked = [a for a in adapters if a.primary]
    if picked:
        return picked
    return adapters[:1]


def resolve_test(server: str, domain: str = "example.com", timeout_s: int = 6) -> tuple[bool, str]:
    """Sprawdza, czy dany serwer DNS odpowiada.

    To jest zabezpieczenie przed glownym bledem oryginału: DNS byl
    ustawiany bez sprawdzenia, czy serwer w ogole dziala w danej sieci
    (np. blokowany przez ISP/router). Gdy test nie przechodzi, zmiana
    nie jest stosowana.
    """

    script = (
        f"$ProgressPreference='SilentlyContinue';"
        f"$r = Resolve-DnsName -Name '{domain}' -Type A -Server '{server}' "
        f"-DnsOnly -NoHostsFile -ErrorAction Stop -QuickTimeout "
        f"| Where-Object {{ $_.IPAddress }} | Select-Object -First 1;"
        f"if ($r) {{ 'OK ' + $r.IPAddress }} else {{ 'EMPTY' }}"
    )
    result = sx.run_ps(script, timeout=timeout_s + 12, label=f"test DNS {server}")
    out = (result.stdout or "").strip()
    if not result.ok and not out:
        return False, result.message
    if out.startswith("OK"):
        return True, out
    return False, out or "brak odpowiedzi"


def resolve_test_system(domain: str = "example.com", timeout_s: int = 6) -> tuple[bool, str]:
    """Sprawdza rozwiązywanie nazw **przez skonfigurowany system DNS**.

    ``resolve_test`` pyta konkretny serwer, więc odpowiada „OK" nawet wtedy,
    gdy karty mają zepsutą konfigurację DNS. Po zmianie trzeba sprawdzić
    ścieżkę, której faktycznie używa system — inaczej rollback nigdy się nie
    uruchamia, a użytkownik zostaje bez internetu.
    """

    script = (
        f"$ProgressPreference='SilentlyContinue';"
        f"$r = Resolve-DnsName -Name '{domain}' -Type A -ErrorAction Stop -QuickTimeout "
        f"| Where-Object {{ $_.IPAddress }} | Select-Object -First 1;"
        f"if ($r) {{ 'OK ' + $r.IPAddress }} else {{ 'EMPTY' }}"
    )
    result = sx.run_ps(script, timeout=timeout_s + 12, label="test systemowego DNS")
    out = (result.stdout or "").strip()
    if not result.ok and not out:
        return False, result.message
    if out.startswith("OK"):
        return True, out
    return False, out or "brak odpowiedzi"
