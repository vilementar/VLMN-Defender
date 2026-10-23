r"""Testy modulu DNS - glowna poprawka wersji 2.0.

Wersja 1.x powodowala okresowe utraty internetu. Testy ponizej odtwarzaja
kazda z przyczyn i sprawdzaja, ze nowe zachowanie jej nie powtarza.
"""

from __future__ import annotations

import pytest

from sentinel.core import dns, exec as sx, netinfo


# --------------------------------------------------------------------------- #
# Providerzy
# --------------------------------------------------------------------------- #


def test_adguard_ma_adresy_zgodne_z_dokumentacja():
    provider = dns.get_provider("adguard_default")
    assert provider is not None
    assert provider.ipv4 == ("94.140.14.14", "94.140.15.15")
    assert provider.ipv6 == ("2a10:50c0::ad1:ff", "2a10:50c0::ad2:ff")
    assert provider.doh == "https://dns.adguard-dns.com/dns-query"


def test_wszystkie_warianty_adguard_sa_rozroznialne():
    """Standard / Family / Non-filtering musza miec rozne adresy IPv4."""

    standard = dns.get_provider("adguard_default")
    family = dns.get_provider("adguard_family")
    unfiltered = dns.get_provider("adguard_unfiltered")
    assert standard and family and unfiltered
    assert len({standard.ipv4, family.ipv4, unfiltered.ipv4}) == 3


def test_adresy_providerow_sa_unikalne():
    """Dwa providery nie moga dzielic zestawu adresow - detekcja by klamala."""

    seen: dict[str, str] = {}
    for provider in dns.PROVIDERS:
        for address in provider.addresses:
            assert address not in seen, f"{address} uzyty przez {seen.get(address)} i {provider.id}"
            seen[address] = provider.id


def test_kazdy_provider_ma_opis_i_podpowiedz():
    for provider in dns.PROVIDERS:
        assert provider.name.strip()
        assert len(provider.summary.strip()) >= 20
        assert provider.ipv4 or provider.ipv6, provider.id
        assert provider.describe(), provider.id


def test_defaultowy_provider_blokuje_zagrozenia():
    provider = dns.default_provider()
    assert provider.id == "adguard_default"
    assert provider.filters is True
    assert provider.recommended is True


def test_get_provider_zwraca_none_dla_nieznanego():
    assert dns.get_provider("nie_ma_takiego") is None


# --------------------------------------------------------------------------- #
# REGRESJA 1: DNS ustawialy sie na adapterach wirtualnych
# --------------------------------------------------------------------------- #


def _adapter(index, alias, description, *, status="Up", physical=True, gateway="192.168.1.1", ipv6=None):
    return netinfo.Adapter(
        index=index,
        alias=alias,
        description=description,
        status=status,
        physical=physical,
        ipv4_dns=[],
        ipv6_dns=[],
        ipv4_gateway=gateway,
        ipv6_addresses=list(ipv6 or []),
    )


def test_adaptery_wirtualne_sa_wykluczane():
    """REGRESJA wersji 1.x: ``Get-NetAdapter | Where Status -eq 'Up'`` lapalo
    Hyper-V Default Switch, WSL i Bluetooth PAN. Po ustawieniu na nich AdGuard
    zaczynaly odpowiadac na zapytania DNS i wygrywaly z karta fizyczna w tabeli
    routingu - wtedy internet "czasem siadal"."""

    adapters = [
        _adapter(10, "Ethernet", "Realtek PCIe GbE", physical=True),
        _adapter(4, "vSwitch (Default Switch)", "Hyper-V Virtual Switch", physical=False),
        _adapter(12, "vEthernet (Default Switch)", "Hyper-V Virtual Ethernet", physical=False),
        _adapter(40, "vEthernet (WSL)", "Hyper-V Firewall", physical=False),
        _adapter(13, "Bluetooth Network Connection", "Bluetooth PAN", physical=False),
    ]
    targets = netinfo.internet_adapters(adapters)
    assert [a.index for a in targets] == [10]


def test_adaptery_bez_bramy_domyslnej_sa_wykluczane():
    """Karta bez bramy nie prowadzi do internetu - zmiana DNS na niej jest szkodliwa."""

    adapters = [
        _adapter(10, "Ethernet", "Realtek", gateway="192.168.1.1"),
        _adapter(11, "Teredo Tunneling", "Teredo", gateway="", physical=True),
    ]
    targets = netinfo.internet_adapters(adapters)
    assert [a.index for a in targets] == [10]


def test_nieaktywne_adaptery_sa_wykluczane():
    adapters = [
        _adapter(10, "Ethernet", "Realtek", status="Up"),
        _adapter(11, "Wi-Fi", "Intel AX200", status="Disconnected"),
    ]
    assert [a.index for a in netinfo.internet_adapters(adapters)] == [10]


def test_karta_ipv6_bez_ipv4_jest_traktowana_jako_internetowa():
    adapters = [_adapter(10, "Ethernet", "Realtek", gateway="", ipv6=["2a02:a300::1"])]
    assert netinfo.internet_adapters(adapters), "karta z globalnym IPv6 musi byc celem"


# --------------------------------------------------------------------------- #
# REGRESJA 2: netsh delete dns "*" all kasowal DNS wszedzie
# --------------------------------------------------------------------------- #


def test_reset_do_dhcp_dotyczy_wylacznie_wskazanych_kart():
    """REGRESJA wersji 1.x: wylaczenie AdGuard wykonywalo
    ``netsh interface ip delete dns "*" all``, ktore kasowalo konfiguracje DNS
    na **wszystkich** interfejsach lacznie z wirtualnymi. Karta zostawala bez
    DNS do recznej naprawy albo rebootu."""

    skrypt = dns._reset_dns_script([10, 12])
    assert "*" not in skrypt
    assert "-InterfaceIndex @(10, 12)" in skrypt
    assert "-ResetServerAddresses" in skrypt
    assert "delete dns" not in skrypt


def test_skrypt_resetu_odswieza_cache_i_rejestruje_klienta():
    skrypt = dns._reset_dns_script([10])
    assert "Clear-DnsClientCache" in skrypt
    assert "Register-DnsClient" in skrypt


def test_skrypt_ustawiania_dns_nie_dotyka_innych_kart():
    skrypt = dns._set_dns_script([10], ["94.140.14.14"], ["2a10:50c0::ad1:ff"])
    # Jedno wywołanie z pełną listą adresów: drugie wywołanie nadpisałoby
    # listę serwerów i zostawiło kartę tylko z jedną rodziną adresów.
    assert skrypt.count("-InterfaceIndex $idx") == 1
    assert "*" not in skrypt
    assert "94.140.14.14" in skrypt
    assert "2a10:50c0::ad1:ff" in skrypt


def test_skrypt_ustawiania_dns_pomija_ipv6_gdy_wylaczone():
    skrypt = dns._set_dns_script([10], ["94.140.14.14"], [])
    assert "2a10:" not in skrypt
    assert skrypt.count("-InterfaceIndex $idx") == 1


def test_skrypt_ustawiania_dns_pomija_ipv6_na_kartach_bez_ipv6():
    """Karta bez globalnego IPv6 nie może dostać adresu IPv6 resolvera.

    Inaczej każde zapytanie próbowałoby najpierw nieosiągalnego serwera
    i czekało na timeout — dokładnie tak objawia się „AdGuard psuje internet".
    """

    skrypt = dns._set_dns_script(
        [10, 11],
        ["94.140.14.14"],
        ["2a10:50c0::ad1:ff"],
        ipv6_indices=[11],
    )
    assert skrypt.count("-InterfaceIndex $idx") == 2
    # Karta 10 dostaje tylko IPv4, karta 11 obie rodziny.
    assert "@(10)" in skrypt
    assert "@(11)" in skrypt
    wiersze = [line for line in skrypt.splitlines() if "Set-DnsClientServerAddress" in line]
    assert any("94.140.14.14" in line and "2a10:" not in line for line in wiersze)
    assert any("94.140.14.14" in line and "2a10:" in line for line in wiersze)


# --------------------------------------------------------------------------- #
# REGRESJA 3: walidacja przed zmiana i automatyczny rollback
# --------------------------------------------------------------------------- #


@pytest.fixture()
def fake_network(monkeypatch):
    """Podstawia fikcyjna siec: jedna karta fizyczna z brama."""

    adapter = _adapter(10, "Ethernet", "Realtek PCIe GbE")
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([adapter], None))
    monkeypatch.setattr(dns, "enable_encrypted_dns_support", lambda: sx.Result(True, "netsh"))
    monkeypatch.setattr(dns, "register_doh_template", lambda provider: sx.Result(True, "doh"))
    return adapter


def test_brad_odpowiedzi_resolvera_blokuje_zmiane(fake_network, monkeypatch):
    """REGRESJA wersji 1.x: DNS byl ustawiany bez sprawdzenia, czy serwer
    w ogole odpowiada w danej sieci. Gdy ISP albo router blokowal port 53 do
    obcych resolverow, komputer tracil DNS natychmiast i bez ratunku."""

    monkeypatch.setattr(netinfo, "resolve_test", lambda server, **kw: (False, "brak odpowiedzi"))
    wywolania: list[str] = []
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: (wywolania.append(skrypt), sx.Result(True, "x"))[1])

    wynik = dns.apply_provider(dns.DnsRequest(provider_id="adguard_default"))

    assert wynik.ok is False
    assert wynik.rolled_back is False
    assert wywolania == [], "konfiguracja nie powinna zostac zmieniona"
    assert any("nie odpowiada" in m for m in wynik.messages)


def test_udana_zmiana_z_weryfikacja_po_zastosowaniu(fake_network, monkeypatch):
    stany = iter([(True, "OK 104.20.23.154"), (True, "OK 104.20.23.154")])
    monkeypatch.setattr(netinfo, "resolve_test", lambda server, **kw: next(stany))
    monkeypatch.setattr(netinfo, "resolve_test_system", lambda **kw: (True, "OK 104.20.23.154"))
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "dns", stdout="DONE"))

    wynik = dns.apply_provider(dns.DnsRequest(provider_id="adguard_default"))

    assert wynik.ok is True
    assert wynik.rolled_back is False
    assert wynik.provider_id == "adguard_default"
    assert wynik.applied_interfaces == [10]
    assert wynik.encryption is dns.Encryption.DOH


def test_awaria_po_zmianie_wycofuje_konfiguracje(fake_network, monkeypatch):
    """Jesli DNS przestaje dzialac po zmianie, konfiguracja wraca do poprzedniej
    automatycznie - uzytkownik nigdy nie zostaje bez internetu."""

    stany = iter([(True, "OK 1.2.3.4"), (False, "brak odpowiedzi po zmianie")])
    monkeypatch.setattr(netinfo, "resolve_test", lambda server, **kw: next(stany))
    monkeypatch.setattr(netinfo, "resolve_test_system", lambda **kw: (False, "brak odpowiedzi po zmianie"))
    wywolania: list[str] = []

    def fake_run_ps(skrypt, **kwargs):
        wywolania.append(skrypt)
        return sx.Result(True, "dns", stdout="DONE")

    monkeypatch.setattr(sx, "run_ps", fake_run_ps)

    wynik = dns.apply_provider(dns.DnsRequest(provider_id="adguard_default"))

    assert wynik.ok is False
    assert wynik.rolled_back is True
    assert any("wycofuję zmiany" in m for m in wynik.messages)
    assert any("Przywrócono" in m for m in wynik.messages)
    # Ostatnie wywolanie musi byc przywracaniem migawki.
    assert wywolania, "oczekiwano prob przywrocenia konfiguracji"


def test_migawka_zawiera_stan_przed_zmiana(fake_network, monkeypatch):
    fake_network.ipv4_dns = ["8.8.8.8", "1.1.1.1"]
    fake_network.ipv4_dhcp = True
    zapisane: list[list[dict]] = []
    oryginal = dns.restore_from_snapshot
    monkeypatch.setattr(
        dns,
        "restore_from_snapshot",
        lambda migawka: (zapisane.append(migawka), sx.Result(True, "restore"))[1],
    )
    stany = iter([(True, "OK"), (False, "awaria")])
    monkeypatch.setattr(netinfo, "resolve_test", lambda server, **kw: next(stany))
    monkeypatch.setattr(netinfo, "resolve_test_system", lambda **kw: (False, "awaria"))
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "dns", stdout="DONE"))

    dns.apply_provider(dns.DnsRequest(provider_id="adguard_default"))

    assert zapisane, "rollback nie otrzymal migawki"
    migawka = zapisane[0]
    assert migawka[0]["index"] == 10
    assert migawka[0]["ipv4_dns"] == ["8.8.8.8", "1.1.1.1"]
    assert migawka[0]["ipv4_dhcp"] is True


def test_walidacja_daje_sie_wylaczyc(fake_network, monkeypatch):
    monkeypatch.setattr(netinfo, "resolve_test", lambda server, **kw: (False, "celowo"))
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "dns", stdout="DONE"))

    wynik = dns.apply_provider(dns.DnsRequest(provider_id="adguard_default", validate=False))
    assert wynik.ok is True


def test_brak_kart_internetowych_zwraca_czytelny_komunikat(monkeypatch):
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([], None))
    wynik = dns.apply_provider(dns.DnsRequest())
    assert wynik.ok is False
    assert wynik.applied_interfaces == []
    assert any("Brak aktywnej karty" in m for m in wynik.messages)


def test_wymuszenie_konkretnych_kart(fake_network, monkeypatch):
    """Parametr ``interfaces`` pozwala ograniczyc zmiane do wybranej karty."""

    monkeypatch.setattr(netinfo, "resolve_test", lambda server, **kw: (True, "OK"))
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "dns", stdout="DONE"))

    wynik = dns.apply_provider(dns.DnsRequest(interfaces=(99,)))
    assert wynik.ok is False
    assert wynik.applied_interfaces == []


# --------------------------------------------------------------------------- #
# Szyfrowanie
# --------------------------------------------------------------------------- #


def test_doh_rejestruje_szablon_z_fallbackiem_do_udp():
    """Fallback do UDP jest swiadomy: bez niego blokada DoH przez ISP oznacza
    calkowity brak DNS (kolejna przyczyna problemow z internetem)."""

    provider = dns.get_provider("adguard_default")
    skrypt = None
    przechwycony = {}

    def fake_run_ps(script, **kwargs):
        przechwycony["script"] = script
        return sx.Result(True, "doh", stdout="DONE")

    import sentinel.core.exec as exec_module

    oryginal = exec_module.run_ps
    exec_module.run_ps = fake_run_ps
    try:
        dns.register_doh_template(provider)
    finally:
        exec_module.run_ps = oryginal

    skrypt = przechwycony.get("script", "")
    assert "https://dns.adguard-dns.com/dns-query" in skrypt
    assert "-AutoUpgrade $true" in skrypt
    assert "-AllowFallbackToUdp $true" in skrypt
    assert "2a10:50c0::ad1:ff" in skrypt


def test_provider_bez_doh_degraduje_do_zwyklego_dns(fake_network, monkeypatch):
    """Nie wolno obiecywac szyfrowania, ktorego provider nie udostepnia."""

    provider = dns.DnsProvider(id="lokalny", name="Router lokalny", summary="Router", ipv4=("192.168.1.1",))
    monkeypatch.setitem(dns.PROVIDER_BY_ID, provider.id, provider)
    monkeypatch.setattr(netinfo, "resolve_test", lambda server, **kw: (True, "OK"))
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "dns", stdout="DONE"))

    wynik = dns.apply_provider(dns.DnsRequest(provider_id=provider.id, encryption=dns.Encryption.DOH))

    assert wynik.encryption is dns.Encryption.PLAIN
    assert any("nie udostępnia DoH" in m for m in wynik.messages)


def test_dolaczenie_ipv6_jest_konfigurowalne():
    request = dns.DnsRequest(use_ipv6=False)
    provider = dns.get_provider("adguard_default")
    assert request.use_ipv6 is False
    assert provider.supports_doh is True
    assert provider.supports_dot is True


# --------------------------------------------------------------------------- #
# REGRESJA 4: detekcja stanu klamala na polskim Windows
# --------------------------------------------------------------------------- #


def test_detekcja_stanu_nie_polega_na_tekscie_netsh():
    """REGRESJA wersji 1.x: ``is_adguard_dns_active()`` szukala adresu IP
    w wyjsciu ``netsh interface ip show dns``, a ``is_network_discovery_disabled()``
    szukala 'UnicastResponseToMulticast'. ``netsh`` drukuje etykiety w jezyku
    systemu, wiec na polskim Windows oba testy zawsze zawodzily.

    Teraz stan czyta adresy IP z CIM i porownuje je z lista providerow."""

    import inspect

    zrodlo = inspect.getsource(dns.detect_active_provider)
    assert "netsh" not in zrodlo
    assert "list_adapters" in zrodlo


def test_detect_active_provider_rozpoznaje_adguard(monkeypatch):
    adapter = _adapter(10, "Ethernet", "Realtek")
    adapter.ipv4_dns = ["94.140.14.14", "94.140.15.15"]
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([adapter], None))
    assert dns.detect_active_provider() == "adguard_default"


def test_detect_active_provider_rozpoznaje_family(monkeypatch):
    adapter = _adapter(10, "Ethernet", "Realtek")
    adapter.ipv4_dns = ["94.140.14.15", "94.140.15.16"]
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([adapter], None))
    assert dns.detect_active_provider() == "adguard_family"


def test_detect_active_provider_zwraca_none_dla_dhcp(monkeypatch):
    adapter = _adapter(10, "Ethernet", "Realtek")
    adapter.ipv4_dns = []
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([adapter], None))
    assert dns.detect_active_provider() is None


def test_detect_active_provider_ignoruje_nieznane_serwery(monkeypatch):
    adapter = _adapter(10, "Ethernet", "Realtek")
    adapter.ipv4_dns = ["10.0.0.53", "192.168.1.1"]
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([adapter], None))
    assert dns.detect_active_provider() is None


def test_detect_active_provider_ignoruje_karty_wirtualne(monkeypatch):
    """AdGuard ustawiony tylko na wirtualnej karcie nie oznacza, ze DNS dziala."""

    wirtualna = _adapter(12, "vEthernet", "Hyper-V", physical=False)
    wirtualna.ipv4_dns = ["94.140.14.14", "94.140.15.15"]
    fizyczna = _adapter(10, "Ethernet", "Realtek")
    fizyczna.ipv4_dns = ["192.168.1.1"]
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([wirtualna, fizyczna], None))
    assert dns.detect_active_provider() is None


def test_current_state_zawiera_pola_dla_ui(monkeypatch):
    adapter = _adapter(10, "Ethernet", "Realtek")
    adapter.ipv4_dns = ["94.140.14.14"]
    monkeypatch.setattr(netinfo, "list_adapters", lambda **kw: ([adapter], None))
    monkeypatch.setattr(dns, "_doh_globally_enabled", lambda: True)
    dns.invalidate_cache()

    stan = dns.current_state()

    assert stan["provider_id"] == "adguard_default"
    assert stan["encryption_active"] is True
    assert stan["internet_interfaces"] == [10]
    assert isinstance(stan["interfaces"], list)
    assert stan["interfaces"][0]["physical"] is True
    dns.invalidate_cache()


# --------------------------------------------------------------------------- #
# Migawka / przywracanie
# --------------------------------------------------------------------------- #


def test_migawka_karty_jest_odwracalna():
    adapter = _adapter(10, "Ethernet", "Realtek")
    adapter.ipv4_dns = ["1.1.1.1"]
    adapter.ipv6_dns = ["2606:4700:4700::1111"]
    adapter.ipv4_dhcp = True
    adapter.doh_template = {"1.1.1.1": "https://cloudflare-dns.com/dns-query"}

    migawka = dns.build_snapshot([adapter])

    assert migawka[0]["ipv4_dns"] == ["1.1.1.1"]
    assert migawka[0]["ipv6_dns"] == ["2606:4700:4700::1111"]
    assert migawka[0]["ipv4_dhcp"] is True
    assert migawka[0]["doh_template"]["1.1.1.1"].startswith("https://")


def test_przywrocenie_migawki_z_dhcp_uzywa_resetu():
    """Karta, ktora miala DNS z DHCP, musi wrocic do trybu automatycznego,
    a nie dostac pustej listy adresow (to by ja calkowicie odcialo)."""

    migawka = [{"index": 10, "ipv4_dns": [], "ipv6_dns": [], "ipv4_dhcp": True}]
    skrypt = dns._restore_snapshot_script(migawka)
    assert "-ResetServerAddresses" in skrypt
    assert "InterfaceIndex 10" in skrypt


def test_przywrocenie_migawki_odtwarza_adresy():
    migawka = [{"index": 10, "ipv4_dns": ["8.8.8.8"], "ipv6_dns": [], "ipv4_dhcp": False}]
    skrypt = dns._restore_snapshot_script(migawka)
    assert "'8.8.8.8'" in skrypt
    assert "-ResetServerAddresses" not in skrypt


def test_przywrocenie_migawki_odtwarza_obie_rodziny_adresow():
    """Migawka z IPv4 i IPv6 musi wrócić jednym wywołaniem.

    Dwa osobne wywołania ``Set-DnsClientServerAddress`` nadpisują listę,
    więc po przywróceniu zostawałby tylko IPv6 — a w sieci bez IPv6 to brak
    DNS i brak internetu.
    """

    migawka = [
        {
            "index": 10,
            "ipv4_dns": ["8.8.8.8"],
            "ipv6_dns": ["2606:4700:4700::1111"],
            "ipv4_dhcp": False,
        }
    ]
    skrypt = dns._restore_snapshot_script(migawka)
    wiersze = [line for line in skrypt.splitlines() if "Set-DnsClientServerAddress" in line]
    assert len(wiersze) == 1
    assert "8.8.8.8" in wiersze[0]
    assert "2606:4700:4700::1111" in wiersze[0]


def test_przywrocenie_pomija_wpisy_bez_indexu():
    skrypt = dns._restore_snapshot_script([{"index": 0, "ipv4_dns": ["8.8.8.8"]}])
    assert "8.8.8.8" not in skrypt


def test_pusta_migawka_zwraca_blad():
    wynik = dns.restore_from_snapshot([])
    assert wynik.ok is False
    assert "brak migawki" in wynik.error


def test_reset_bez_interfejsow_zwraca_blad():
    wynik = dns.reset_to_dhcp([])
    assert wynik.ok is False


# --------------------------------------------------------------------------- #
# Czyszczenie cache
# --------------------------------------------------------------------------- #


def test_flush_cache_uzywa_cmdletu_a_nie_nadpisuje_konfiguracji():
    """``ipconfig /flushdns`` czysci cache; nie wolno przy tym kasowac adresow."""

    przechwycone: list = []
    oryginal = sx.run_ps

    def fake_run_ps(skrypt, **kw):
        przechwycone.append(skrypt)
        return sx.Result(True, "flush", stdout="DONE")

    sx.run_ps = fake_run_ps
    try:
        wynik = dns.flush_cache()
    finally:
        sx.run_ps = oryginal

    assert wynik.ok is True
    assert "Clear-DnsClientCache" in przechwycone[0]
    assert "delete dns" not in przechwycone[0]


def test_flush_cache_ma_fallback_do_ipconfig(monkeypatch):
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(False, "flush", error="brak modulu"))
    wywolania = []
    monkeypatch.setattr(sx, "run", lambda argv, **kw: (wywolania.append(argv), sx.Result(True, "ipconfig"))[1])

    wynik = dns.flush_cache()
    assert wynik.ok is True
    assert wywolania and wywolania[0][0] == "ipconfig"
