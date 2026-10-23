"""Konfiguracja DNS: dostawcy, szyfrowanie (DoH/DoT), walidacja i wycofywanie.

Co bylo nie tak w oryginale i dlaczego internet "czasem siadal":

1. DNS ustawialy sie na **wszystkich** kartach ``Status -eq 'Up'`` - takze na
   Hyper-V Default Switch, WSL, Bluetooth PAN i Teredo. Po zmianie adaptery
   wirtualne zaczynaly odpowiadac na zapytania DNS i wygrywaly z fizyczna
   karta w tabeli routingu.
2. Wylaczenie robilo ``netsh interface ip delete dns "*" all`` - dziki wildcard
   kasowal konfiguracje DNS na kazdym interfejsie, a nie przywracal DHCP.
   Karta zostawala bez DNS do czasu recznej naprawy/rebootu.
3. AdGuard byl ustawiany jako czysty UDP/53 bez sprawdzenia, czy serwer
   w ogole odpowiada w danej sieci. Gdy ISP albo router blokowal port 53 do
   obcych resolverow, komputer tracil DNS natychmiast i bez ratunku.
4. Brak IPv6, brak DoH/DoT, brak flusha cache po zmianie.
5. Stan odczytywany przez ``'94.140.14.14' in netsh_output`` - na polskim
   Windows ``netsh`` zwraca inny tekst, wiec detekcja klamala.

Ten modul: stosuje DNS tylko na kartach z brama domyslna, zapisuje migawke
przed zmiana, testuje resolver **przed** zatwierdzeniem, a po zmianie
weryfikuje rezultat i sam sie wycofuje, gdy DNS przestal dzialac.
"""

from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from .. import i18n
from . import exec as sx
from . import netinfo


class Encryption(str, enum.Enum):
    """Tryb transportu zapytan DNS."""

    PLAIN = "plain"
    DOH = "doh"
    DOT = "dot"

    @property
    def label(self) -> str:
        """Etykieta transportu (tlumaczona - widoczna w liscie wyboru)."""

        return i18n.t(
            {
                "plain": "Zwykły DNS (UDP/TCP 53)",
                "doh": "DNS-over-HTTPS (szyfrowany)",
                "dot": "DNS-over-TLS (szyfrowany)",
            }[self.value]
        )


@dataclass(frozen=True)
class DnsProvider:
    """Publiczny resolver DNS wraz z adresami i szablonami szyfrowania."""

    id: str
    name: str
    summary: str
    ipv4: tuple[str, ...] = ()
    ipv6: tuple[str, ...] = ()
    doh: str = ""
    dot: str = ""
    filters: bool = False
    family: bool = False
    recommended: bool = False

    @property
    def supports_doh(self) -> bool:
        return bool(self.doh)

    @property
    def supports_dot(self) -> bool:
        return bool(self.dot)

    @property
    def addresses(self) -> tuple[str, ...]:
        return self.ipv4 + self.ipv6

    def describe(self) -> str:
        bits = [i18n.t(self.name)]
        if self.ipv4:
            bits.append("IPv4: " + ", ".join(self.ipv4))
        if self.ipv6:
            bits.append("IPv6: " + ", ".join(self.ipv6))
        if self.doh:
            bits.append(f"DoH: {self.doh}")
        return " | ".join(bits)


# Adresy zgodne z dokumentacja AdGuard DNS (stan na 2026-10).
PROVIDERS: tuple[DnsProvider, ...] = (
    DnsProvider(
        id="adguard_default",
        name="AdGuard DNS — Standard",
        summary=(
            "Blokuje reklamy, trackery, phishing i domeny malware. "
            "Bezpieczny domyślny wybór dla większości użytkowników."
        ),
        ipv4=("94.140.14.14", "94.140.15.15"),
        ipv6=("2a10:50c0::ad1:ff", "2a10:50c0::ad2:ff"),
        doh="https://dns.adguard-dns.com/dns-query",
        dot="dns.adguard-dns.com",
        filters=True,
        recommended=True,
    ),
    DnsProvider(
        id="adguard_family",
        name="AdGuard DNS — Family Protection",
        summary=(
            "Wszystko co Standard, dodatkowo blokuje treści dla dorosłych "
            "i wymusza Safe Search w wyszukiwarkach."
        ),
        ipv4=("94.140.14.15", "94.140.15.16"),
        ipv6=("2a10:50c0::bad1:ff", "2a10:50c0::bad2:ff"),
        doh="https://family.adguard-dns.com/dns-query",
        dot="family.adguard-dns.com",
        filters=True,
        family=True,
    ),
    DnsProvider(
        id="adguard_unfiltered",
        name="AdGuard DNS — Non-filtering",
        summary="Szyfrowany resolver AdGuard bez żadnego filtrowania treści.",
        ipv4=("94.140.14.140", "94.140.14.141"),
        ipv6=("2a10:50c0::1:ff", "2a10:50c0::2:ff"),
        doh="https://unfiltered.adguard-dns.com/dns-query",
        dot="unfiltered.adguard-dns.com",
    ),
    DnsProvider(
        id="cloudflare",
        name="Cloudflare — 1.1.1.1",
        summary="Najszybszy publiczny resolver, brak filtrowania, polityka nieprowadzenia logów.",
        ipv4=("1.1.1.1", "1.0.0.1"),
        ipv6=("2606:4700:4700::1111", "2606:4700:4700::1001"),
        doh="https://cloudflare-dns.com/dns-query",
        dot="cloudflare-dns.com",
    ),
    DnsProvider(
        id="cloudflare_security",
        name="Cloudflare — blokada malware",
        summary="Filtruje domeny znane ze złośliwym oprogramowaniem, bez blokady reklam.",
        ipv4=("1.1.1.2", "1.0.0.2"),
        ipv6=("2606:4700:4700::1112", "2606:4700:4700::1002"),
        doh="https://security.cloudflare-dns.com/dns-query",
        dot="security.cloudflare-dns.com",
        filters=True,
    ),
    DnsProvider(
        id="cloudflare_family",
        name="Cloudflare — malware + treści dorosłe",
        summary="Filtr złośliwych domen i treści dla dorosłych.",
        ipv4=("1.1.1.3", "1.0.0.3"),
        ipv6=("2606:4700:4700::1113", "2606:4700:4700::1003"),
        doh="https://family.cloudflare-dns.com/dns-query",
        dot="family.cloudflare-dns.com",
        filters=True,
        family=True,
    ),
    DnsProvider(
        id="quad9",
        name="Quad9 — blokada zagrożeń",
        summary="Filtruje phishing i malware na bazie list zagrożeń, bez blokady reklam.",
        ipv4=("9.9.9.9", "149.112.112.112"),
        ipv6=("2620:fe::fe", "2620:fe::9"),
        doh="https://dns.quad9.net/dns-query",
        dot="dns.quad9.net",
        filters=True,
    ),
    DnsProvider(
        id="google",
        name="Google Public DNS",
        summary="Bardzo szybki i niezawodny, bez filtrowania treści.",
        ipv4=("8.8.8.8", "8.8.4.4"),
        ipv6=("2001:4860:4860::8888", "2001:4860:4860::8844"),
        doh="https://dns.google/dns-query",
        dot="dns.google",
    ),
)

PROVIDER_BY_ID: dict[str, DnsProvider] = {p.id: p for p in PROVIDERS}

# Provider, do ktorego wracamy w razie awarii (zamiast zostawiac komputer bez DNS).
FALLBACK_PROVIDERS = ("cloudflare", "google", "quad9")


def get_provider(provider_id: str) -> DnsProvider | None:
    return PROVIDER_BY_ID.get(provider_id)


def default_provider() -> DnsProvider:
    return next(p for p in PROVIDERS if p.recommended)


@dataclass
class DnsRequest:
    """Zadanie zmiany konfiguracji DNS."""

    provider_id: str = "adguard_default"
    encryption: Encryption = Encryption.DOH
    use_ipv6: bool = True
    validate: bool = True
    interfaces: tuple[int, ...] = ()
    #: Zmieniaj tylko kartę z trasą domyślną. DNS ustawiony na kartach
    #: zapasowych (drugi Ethernet, Wi-Fi obok kabla, VPN) potrafi przejąć
    #: zapytania i „gubić" internet — dlatego domyślnie tego nie robimy.
    primary_only: bool = True


@dataclass
class DnsOutcome:
    """Wynik operacji na DNS - zawsze z czytelnym opisem dla loga UI."""

    ok: bool
    provider_id: str
    applied_interfaces: list[int] = field(default_factory=list)
    rolled_back: bool = False
    messages: list[str] = field(default_factory=list)
    encryption: Encryption = Encryption.PLAIN

    def add(self, text: str) -> None:
        if text:
            self.messages.append(text.strip())


def _ps_list(values: Iterable[str]) -> str:
    items = ", ".join(f"'{v}'" for v in values)
    return f"@({items})"


def _ps_index_list(indices: Iterable[int]) -> str:
    items = ", ".join(str(int(i)) for i in indices)
    return f"@({items})"


_STATE_CACHE: dict | None = None
_STATE_AT = 0.0
CACHE_TTL = 60.0


def invalidate_cache() -> None:
    """Wymusza ponowny odczyt stanu DNS (po kazdej zmianie konfiguracji)."""

    global _STATE_CACHE, _STATE_AT
    netinfo.invalidate_cache()
    _STATE_CACHE = None
    _STATE_AT = 0.0


def detect_active_provider() -> str | None:
    """Zwraca ``provider_id`` aktualnie ustawiony na kartach internetowych.

    Rozpoznawanie opiera sie na **primary resolverze**, czyli pierwszym adresie
    na karcie - to jego Windows pyta w pierwszej kolejnosci, wiec on decyduje
    o filtrowaniu ruchu. Wczesna wersja wymagala obecnosci *wszystkich* adresow
    danego providera (``issubset``), przez co konfiguracja czesciowa albo
    mieszana (np. ``8.8.8.8`` + ``9.9.9.9``) nie byla rozpoznawana wcale.

    Adresy providerow sa rozlaczne (sprawdza to test), wiec dopasowanie po
    pojedynczym adresie jest jednoznaczne.
    """

    adapters, _ = netinfo.list_adapters()
    targets = netinfo.internet_adapters(adapters)
    if not targets:
        return None

    # Primary resolvery kart internetowych, w kolejnosci priorytetu.
    primaries: list[str] = []
    seen: set[str] = set()
    for adapter in targets:
        for address in adapter.ipv4_dns:
            seen.add(address)
        if adapter.ipv4_dns and adapter.ipv4_dns[0] not in primaries:
            primaries.append(adapter.ipv4_dns[0])

    for address in primaries:
        provider = _provider_of_address(address)
        if provider is not None:
            return provider.id

    # Zaden primary nie pasuje - sprawdz pozostale adresy (konfiguracja czesciowa).
    for address in seen:
        provider = _provider_of_address(address)
        if provider is not None:
            return provider.id
    return None


def _provider_of_address(address: str) -> DnsProvider | None:
    """Zwraca providera wlasciciela adresu (IPv4 lub IPv6) albo ``None``."""

    for provider in PROVIDERS:
        if address in provider.ipv4 or address in provider.ipv6:
            return provider
    return None


def current_state() -> dict:
    """Zwarty stan DNS do wyswietlenia w UI (bez zgadywania po tekstach netsh).

    Wynik jest buforowany na ``CACHE_TTL`` sekund: inwentaryzacja kart
    sieciowych trwa kilka sekund, a sonde stanu DNS wywoluje piec opcji naraz.
    """

    global _STATE_CACHE, _STATE_AT
    now = time.monotonic()
    if _STATE_CACHE is not None and (now - _STATE_AT) < CACHE_TTL:
        return _STATE_CACHE

    adapters, result = netinfo.list_adapters()
    targets = netinfo.internet_adapters(adapters)
    provider_id = detect_active_provider()
    provider = get_provider(provider_id) if provider_id else None
    doh_active = _doh_globally_enabled()

    per_interface = [
        {
            "index": a.index,
            "alias": a.alias,
            "description": a.description,
            "status": a.status,
            "physical": a.physical,
            "ipv4_dns": list(a.ipv4_dns),
            "ipv6_dns": list(a.ipv6_dns),
            "ipv4_dhcp": a.ipv4_dhcp,
            "doh": dict(a.doh_template),
            "target": a in targets,
        }
        for a in adapters
    ]

    state = {
        "ok": result is None or result.ok,
        "provider_id": provider_id,
        "provider_name": i18n.t(provider.name) if provider else i18n.t("Automatyczny (DHCP / router)"),
        "encryption_active": doh_active,
        "internet_interfaces": [a.index for a in targets],
        "interfaces": per_interface,
        "message": result.message if result else "",
    }
    _STATE_CACHE, _STATE_AT = state, now
    return state


def _doh_globally_enabled() -> bool:
    result = sx.run(["netsh", "dns", "show", "global"], timeout=20, label="stan globalny DNS")
    text = result.stdout.lower()
    if not text:
        return False
    for line in text.splitlines():
        if "doh settings" in line or "ustawienia doh" in line:
            return "enabled" in line or "auto" in line or "włączone" in line
    return False


def enable_encrypted_dns_support() -> sx.Result:
    """Wlacza obsluge DoH/DoT w kliencie DNS Windows (rejestr + netsh)."""

    from . import registry

    # Właściwy klucz polityki to ``...\Windows NT\DNSClient`` (nie ``DNS``).
    # Poprzednia ścieżka była ignorowana przez system, więc ustawienie
    # „EnableAutoDoh" nigdy nie działało, a użytkownik widział tylko brak
    # szyfrowania mimo komunikatu o sukcesie.
    policy = r"SOFTWARE\Policies\Microsoft\Windows NT\DNSClient"
    registry.write(registry.HKLM, policy, "EnableAutoDoh", 2, registry.REG_DWORD)
    registry.write(registry.HKLM, policy, "EnableAutoDot", 2, registry.REG_DWORD)
    netsh = sx.run(["netsh", "dns", "set", "global", "doh=yes", "dot=yes"], timeout=20, label="netsh dns set global")
    return netsh


def register_doh_template(provider: DnsProvider) -> sx.Result:
    """Rejestruje szablon DoH/DoT dla adresow providera.

    Windows 11 ma wbudowana liste ``DohWellKnownServers``, ale nie ma w niej
    AdGuard - bez tego kroku auto-upgrade do DoH nie dziala i zapytania ida
    czystym UDP. ``AllowFallbackToUdp`` zostaje wlaczony swiadomie: gdyby
    DoH bylo blokowane, system wraca do UDP zamiast zostawic brak DNS.
    """

    if not provider.supports_doh and not provider.supports_dot:
        return sx.SKIPPED

    # Windows 10 nie ma cmdletów ``*-DnsClientDohServerAddress``. Sprawdzamy
    # to **w tym samym skrypcie**, żeby nie tracić dodatkowego uruchomienia
    # PowerShell i żeby brak wsparcia nie kończył się błędem całej zmiany:
    # DNS po UDP nadal działa, więc operacja jest wtedy pominięciem, nie
    # porażką.
    lines: list[str] = [
        "$ErrorActionPreference='SilentlyContinue'",
        "if (-not (Get-Command Add-DnsClientDohServerAddress -ErrorAction SilentlyContinue)) {"
        " 'NO_DOH_SUPPORT'; return }",
    ]
    for address in provider.addresses:
        if provider.supports_doh:
            template = provider.doh.replace("'", "''")
            lines.append(
                f"$null = Add-DnsClientDohServerAddress -ServerAddress '{address}' "
                f"-DohTemplate '{template}' -AutoUpgrade $true -AllowFallbackToUdp $true"
            )
            lines.append(
                f"$null = Set-DnsClientDohServerAddress -ServerAddress '{address}' "
                f"-DohTemplate '{template}' -AutoUpgrade $true -AllowFallbackToUdp $true"
            )
    script = "\n".join(lines) + "\n'DONE'"
    result = sx.run_ps(script, timeout=90, label=f"rejestracja DoH {provider.id}")
    if "NO_DOH_SUPPORT" in (result.stdout or ""):
        return sx.Result(
            False,
            "DoH",
            skipped=True,
            reason=i18n.t(
                "ta wersja Windows nie obsługuje cmdletów DoH — pozostaje zwykły DNS"
            ),
        )
    return result


def unregister_doh_template(provider: DnsProvider) -> sx.Result:
    if not provider.addresses:
        return sx.SKIPPED
    lines = ["$ErrorActionPreference='SilentlyContinue'"]
    for address in provider.addresses:
        lines.append(f"$null = Remove-DnsClientDohServerAddress -ServerAddress '{address}'")
    return sx.run_ps("\n".join(lines) + "\n'DONE'", timeout=60, label=f"usuwanie DoH {provider.id}")


def _set_dns_script(
    indices: Sequence[int],
    ipv4: Sequence[str],
    ipv6: Sequence[str],
    *,
    ipv6_indices: Sequence[int] | None = None,
) -> str:
    """Buduje skrypt ustawiający DNS na wskazanych kartach.

    ``Set-DnsClientServerAddress`` ustawia **całą** listę serwerów karty,
    więc każda karta dostaje jedno wywołanie z pełnym zestawem adresów.
    Adresy IPv6 trafiają wyłącznie na karty, które mają globalny adres IPv6
    (``ipv6_indices``) — inaczej system wysyłałby zapytania do nieosiągalnego
    resolvera i każde połączenie czekałoby na timeout. To był typowy objaw
    „AdGuard psuje internet".
    """

    parts = ["$ErrorActionPreference='Stop'"]
    all_indices = [int(i) for i in indices]
    v6_indices = {int(i) for i in (ipv6_indices if ipv6_indices is not None else indices)}

    groups: dict[tuple[str, ...], list[int]] = {}
    for index in all_indices:
        addresses = tuple(ipv4) + (tuple(ipv6) if ipv6 and index in v6_indices else ())
        if not addresses:
            continue
        groups.setdefault(addresses, []).append(index)

    for addresses, group in groups.items():
        parts.append(f"$idx = {_ps_index_list(group)}")
        parts.append(
            f"Set-DnsClientServerAddress -InterfaceIndex $idx "
            f"-ServerAddresses {_ps_list(addresses)} -Validate"
        )
    parts.append("Clear-DnsClientCache")
    parts.append("Register-DnsClient")
    parts.append("'DONE'")
    return "\n".join(parts)


def _reset_dns_script(indices: Sequence[int]) -> str:
    idx = _ps_index_list(indices)
    return (
        "$ErrorActionPreference='Stop'\n"
        f"Set-DnsClientServerAddress -InterfaceIndex {idx} -ResetServerAddresses\n"
        "Clear-DnsClientCache\n"
        "Register-DnsClient\n"
        "'DONE'"
    )


def _restore_snapshot_script(snapshot: Sequence[dict]) -> str:
    """Przywraca DNS dokladnie do stanu z migawki (per interfejs).

    Podobnie jak przy ustawianiu, obie rodziny adresów muszą trafić do
    **jednego** wywołania — inaczej druga rodzina kasuje pierwszą i migawka
    odtwarza tylko połowę konfiguracji.
    """

    parts = ["$ErrorActionPreference='SilentlyContinue'"]
    for entry in snapshot:
        index = int(entry.get("index") or 0)
        if not index:
            continue
        ipv4 = list(entry.get("ipv4_dns") or [])
        ipv6 = list(entry.get("ipv6_dns") or [])
        dhcp4 = bool(entry.get("ipv4_dhcp"))
        if not ipv4 and not ipv6:
            if dhcp4:
                parts.append(f"Set-DnsClientServerAddress -InterfaceIndex {index} -ResetServerAddresses")
            continue
        # Jedno wywołanie dla obu rodzin: ``Set-DnsClientServerAddress``
        # **zastępuje** całą listę, więc dwa osobne wywołania zostawiałyby
        # tylko ostatnią rodzinę adresów (regresja „brak internetu po
        # przywróceniu").
        adresy = ipv4 + ipv6
        parts.append(
            f"Set-DnsClientServerAddress -InterfaceIndex {index} "
            f"-ServerAddresses {_ps_list(adresy)}"
        )
    parts.append("Clear-DnsClientCache")
    parts.append("Register-DnsClient")
    parts.append("'DONE'")
    return "\n".join(parts)


def build_snapshot(adapters: Sequence[netinfo.Adapter]) -> list[dict]:
    return [a.snapshot() for a in adapters]


def restore_from_snapshot(snapshot: Sequence[dict]) -> sx.Result:
    if not snapshot:
        return sx.Result(False, "restore", error="brak migawki do przywrócenia")
    return sx.run_ps(_restore_snapshot_script(snapshot), timeout=90, label="przywracanie DNS z migawki")


def reset_to_dhcp(indices: Sequence[int]) -> sx.Result:
    """Przywraca DNS do ustawien automatycznych (DHCP) na wskazanych kartach."""

    if not indices:
        return sx.Result(False, "reset", error="brak interfejsów")
    return sx.run_ps(_reset_dns_script(indices), timeout=60, label="przywracanie DNS do DHCP")


def apply_provider(request: DnsRequest) -> DnsOutcome:
    """Stosuje providera DNS z walidacja i automatycznym wycofaniem.

    Kolejność jest celowa i stanowi główną naprawę:
    1. migawka bieżącego stanu (zapisywana tez na dysku),
    2. ograniczenie do kart fizycznych z bramą domyślną,
    3. test resolvera **przed** jakąkolwiek zmianą,
    4. rejestracja szablonu DoH/DoT i ustawienie adresów,
    5. weryfikacja po zmianie; przy braku odpowiedzi - natychmiastowy rollback
       i próba providera zapasowego, żeby nie zostawić komputera bez DNS.
    """

    provider = get_provider(request.provider_id) or default_provider()
    outcome = DnsOutcome(ok=False, provider_id=provider.id, encryption=request.encryption)

    adapters, list_result = netinfo.list_adapters(refresh=True)
    if list_result and not list_result.ok and not adapters:
        outcome.add(i18n.t("Nie udało się odczytać kart sieciowych: {message}", message=list_result.message))
        return outcome

    targets = netinfo.internet_adapters(adapters)
    if request.interfaces:
        wanted = set(request.interfaces)
        targets = [a for a in targets if a.index in wanted]
    elif request.primary_only:
        targets = netinfo.primary_adapters(targets)
    if not targets:
        outcome.add(
            i18n.t(
                "Brak aktywnej karty sieciowej z bramą domyślną. "
                "Adaptery wirtualne (Hyper-V, WSL, Bluetooth) są celowo pomijane."
            )
        )
        return outcome

    snapshot = build_snapshot(targets)
    outcome.applied_interfaces = [a.index for a in targets]
    aliases = ", ".join(a.alias for a in targets)
    outcome.add(i18n.t("Karty objęte zmianą: {aliases}", aliases=aliases))

    ipv4 = list(provider.ipv4)
    ipv6 = list(provider.ipv6) if request.use_ipv6 else []
    if not ipv4 and not ipv6:
        outcome.add(i18n.t("Wybrany provider nie ma adresów IP."))
        return outcome

    # Krok 3: sprawdzenie, czy resolver w ogole odpowiada z tej sieci.
    if request.validate:
        probe_server = (ipv4 or ipv6)[0]
        reachable, detail = netinfo.resolve_test(probe_server)
        if not reachable:
            outcome.add(
                i18n.t(
                    "Serwer {server} nie odpowiada ({detail}). "
                    "Zmiana nie została zastosowana — konfiguracja pozostała bez zmian.",
                    server=probe_server,
                    detail=detail,
                )
            )
            return outcome
        outcome.add(i18n.t("Serwer {server} odpowiada ({detail}).", server=probe_server, detail=detail))

        # Osobny test IPv6: karta może mieć globalny adres IPv6, ale sieć
        # może blokować ruch do obcego resolvera. Ustawienie takiego adresu
        # powoduje timeout przy każdym połączeniu (Windows preferuje IPv6),
        # więc lepiej zrezygnować z IPv6 niż psuć całe rozwiązywanie nazw.
        if ipv6 and any(a.has_ipv6 for a in targets):
            v6_reachable, v6_detail = netinfo.resolve_test(ipv6[0])
            if v6_reachable:
                outcome.add(i18n.t("Serwer {server} odpowiada ({detail}).", server=ipv6[0], detail=v6_detail))
            else:
                outcome.add(
                    i18n.t(
                        "Serwer IPv6 {server} nie odpowiada ({detail}) — adresy IPv6 zostaną pominięte, "
                        "konfiguracja IPv4 działa dalej.",
                        server=ipv6[0],
                        detail=v6_detail,
                    )
                )
                ipv6 = []

    # Krok 4a: szyfrowanie.
    encryption = request.encryption
    if encryption is not Encryption.PLAIN:
        if encryption is Encryption.DOH and not provider.supports_doh:
            outcome.add(i18n.t("{provider} nie udostępnia DoH — użyto zwykłego DNS.", provider=i18n.t(provider.name)))
            encryption = Encryption.PLAIN
        if encryption is Encryption.DOT and not provider.supports_dot:
            outcome.add(i18n.t("{provider} nie udostępnia DoT — użyto zwykłego DNS.", provider=i18n.t(provider.name)))
            encryption = Encryption.PLAIN
    outcome.encryption = encryption

    if encryption is not Encryption.PLAIN:
        support = enable_encrypted_dns_support()
        if not support.ok:
            outcome.add(i18n.t("Nie udało się włączyć obsługi szyfrowanego DNS: {message}", message=support.message))
        template = register_doh_template(provider)
        if template.ok or template.skipped:
            outcome.add(
                i18n.t("Zarejestrowano szablon {enc} dla {provider}.", enc=encryption.label.upper(), provider=i18n.t(provider.name))
            )
        else:
            outcome.add(i18n.t("Rejestracja szablonu szyfrowania zwróciła błąd: {message}", message=template.message))

    # Krok 4b: ustawienie adresow.
    ipv6_targets = [a.index for a in targets if a.has_ipv6]
    script = _set_dns_script([a.index for a in targets], ipv4, ipv6, ipv6_indices=ipv6_targets)
    applied = sx.run_ps(script, timeout=90, label=f"ustawianie DNS {provider.id}")
    invalidate_cache()
    if not applied.ok:
        outcome.add(i18n.t("Ustawienie DNS nie powiodło się: {message}", message=applied.message))
        rollback = restore_from_snapshot(snapshot)
        if rollback.ok:
            outcome.rolled_back = True
            outcome.add(i18n.t("Przywrócono poprzednią konfigurację DNS."))
        return outcome

    outcome.add(f"Ustawiono {provider.describe()}")

    # Krok 5: weryfikacja po zmianie i ewentualny rollback.
    if request.validate:
        # Test **systemowy** (bez wskazywania serwera), bo tylko on wykrywa
        # kartę bez działającej konfiguracji DNS. ``resolve_test`` pyta
        # konkretny resolver i odpowiada OK nawet przy zepsutych kartach.
        ok, detail = netinfo.resolve_test_system()
        if ok:
            outcome.ok = True
            outcome.add(i18n.t("Weryfikacja po zmianie: OK ({detail}).", detail=detail))
            return outcome

        outcome.add(i18n.t("Weryfikacja po zmianie nie powiodła się ({detail}) — wycofuję zmiany.", detail=detail))
        rollback = restore_from_snapshot(snapshot)
        if rollback.ok:
            outcome.rolled_back = True
            outcome.add(i18n.t("Przywrócono poprzednią konfigurację DNS — połączenie powinno działać."))
            return outcome

        # Gdy migawka też zawiodła, nie zostawiamy komputera bez DNS:
        # ustawiamy sprawdzony resolver zapasowy (bez szyfrowania, żeby nie
        # zależeć od blokowanego DoH).
        outcome.add(i18n.t("Przywracanie migawki nie powiodło się — próbuję resolvera zapasowego."))
        fallback = _apply_fallback_provider(targets, ipv4_only=True)
        if fallback.ok:
            outcome.add(
                i18n.t("Ustawiono resolver zapasowy {provider}.", provider=fallback.stdout or "Cloudflare")
            )
        else:
            outcome.add(i18n.t("Resolver zapasowy również nie odpowiada: {message}", message=fallback.message))
        return outcome

    outcome.ok = True
    return outcome


def _apply_fallback_provider(targets: Sequence[netinfo.Adapter], *, ipv4_only: bool = True) -> sx.Result:
    """Ustawia pierwszy działający resolver zapasowy (bez szyfrowania).

    Ostatnia linia obrony po nieudanym rollbacku: lepiej mieć działający
    publiczny DNS niż żaden. Kolejność jest stała i celowo zaczyna się od
    Cloudflare (największa dostępność, brak filtrowania treści).
    """

    for provider_id in FALLBACK_PROVIDERS:
        provider = get_provider(provider_id)
        if provider is None or not provider.ipv4:
            continue
        reachable, _detail = netinfo.resolve_test(provider.ipv4[0])
        if not reachable:
            continue
        script = _set_dns_script(
            [a.index for a in targets],
            list(provider.ipv4),
            [] if ipv4_only else list(provider.ipv6),
            ipv6_indices=[a.index for a in targets if a.has_ipv6],
        )
        result = sx.run_ps(script, timeout=90, label=f"resolver zapasowy {provider.id}")
        invalidate_cache()
        if result.ok:
            return sx.Result(True, f"fallback {provider.id}", stdout=i18n.t(provider.name))
    return sx.Result(False, "fallback", error=i18n.t("żaden resolver zapasowy nie odpowiedział"))


def use_automatic_dns(indices: Sequence[int] | None = None) -> DnsOutcome:
    """Przywraca DNS z DHCP na kartach internetowych (odpowiednik 'wyłącz')."""

    outcome = DnsOutcome(ok=False, provider_id="auto", encryption=Encryption.PLAIN)
    adapters, _ = netinfo.list_adapters(refresh=True)
    targets = netinfo.internet_adapters(adapters)
    if indices:
        wanted = set(indices)
        targets = [a for a in targets if a.index in wanted]
    if not targets:
        outcome.add(i18n.t("Brak kart sieciowych do przywrócenia."))
        return outcome

    snapshot = build_snapshot(targets)
    invalidate_cache()
    result = reset_to_dhcp([a.index for a in targets])
    invalidate_cache()
    if not result.ok:
        outcome.add(i18n.t("Przywracanie DHCP nie powiodło się: {message}", message=result.message))
        rollback = restore_from_snapshot(snapshot)
        if rollback.ok:
            outcome.rolled_back = True
            outcome.add("Przywrócono poprzednią konfigurację DNS.")
        return outcome

    ok, detail = netinfo.resolve_test(_auto_probe_server(adapters))
    outcome.ok = ok or detail == ""
    outcome.applied_interfaces = [a.index for a in targets]
    outcome.add(i18n.t("Przywrócono automatyczne DNS (DHCP / router)."))
    if not outcome.ok:
        outcome.add(i18n.t("Uwaga: test rozwiązywania nazw po zmianie: {detail}", detail=detail))
    return outcome


def _auto_probe_server(adapters: Sequence[netinfo.Adapter]) -> str:
    for adapter in adapters:
        for address in adapter.ipv4_dns:
            return address
    return "1.1.1.1"


def flush_cache() -> sx.Result:
    """Czyści lokalną pamięć podręczną DNS (bez kasowania konfiguracji kart)."""

    script = "$ErrorActionPreference='Stop'\nClear-DnsClientCache\n'DONE'"
    ps_result = sx.run_ps(script, timeout=30, label="czyszczenie cache DNS")
    if ps_result.ok:
        return ps_result
    return sx.run(["ipconfig", "/flushdns"], timeout=30, label="ipconfig /flushdns")


def repair_connection(*, primary_only: bool = True) -> DnsOutcome:
    """Naprawia DNS po nieudanej zmianie („AdGuard zepsuł internet").

    Kolejność jest celowo zachowawcza:

    1. zdejmij statyczne adresy z kart internetowych (DHCP/router),
    2. wyczyść pamięć podręczną i zarejestruj klienta DNS,
    3. sprawdź, czy system rozwiązuje nazwy,
    4. jeśli nie — ustaw sprawdzony publiczny resolver IPv4.

    Dzięki temu naprawa nie wymaga restartu ani ręcznego grzebania
    w ustawieniach karty sieciowej.
    """

    outcome = DnsOutcome(ok=False, provider_id="repair", encryption=Encryption.PLAIN)
    adapters, _ = netinfo.list_adapters(refresh=True)
    internet = netinfo.internet_adapters(adapters)
    targets = netinfo.primary_adapters(internet) if primary_only else internet
    if not targets:
        outcome.add(i18n.t("Brak kart sieciowych do naprawy."))
        return outcome

    outcome.applied_interfaces = [a.index for a in targets]
    aliases = ", ".join(a.alias for a in targets)
    outcome.add(i18n.t("Karty objęte naprawą: {aliases}", aliases=aliases))

    reset = reset_to_dhcp([a.index for a in targets])
    invalidate_cache()
    if not reset.ok:
        outcome.add(i18n.t("Nie udało się przywrócić DHCP: {message}", message=reset.message))
    else:
        outcome.add(i18n.t("Przywrócono automatyczne DNS (DHCP / router)."))

    flush = flush_cache()
    if not flush.ok:
        outcome.add(i18n.t("Czyszczenie pamięci DNS zwróciło błąd: {message}", message=flush.message))

    ok, detail = netinfo.resolve_test_system()
    if ok:
        outcome.ok = True
        outcome.add(i18n.t("Test rozwiązywania nazw: OK ({detail}).", detail=detail))
        return outcome

    outcome.add(i18n.t("Po przywróceniu DHCP nazwy nadal nie są rozwiązywane ({detail}).", detail=detail))
    fallback = _apply_fallback_provider(targets, ipv4_only=True)
    if fallback.ok:
        outcome.ok = True
        outcome.add(
            i18n.t("Ustawiono resolver zapasowy {provider}.", provider=fallback.stdout)
        )
    else:
        outcome.add(i18n.t("Resolver zapasowy również nie odpowiada: {message}", message=fallback.message))
    return outcome
